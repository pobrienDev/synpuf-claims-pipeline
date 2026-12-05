"""Run the pipeline steps against SAS: upload, stage, mart, QA, reconciliation, reports.

Every piece of SAS code that is submitted has its log saved under runs/<run_id>/ and
scanned by the log gate before the next step starts. A blocking failure stops the run
(plan ADR-10); the manifest is written either way.
"""

from __future__ import annotations

import re
import zipfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from pipeline import ingest as ingest_step
from pipeline import log_gate, reconcile
from pipeline.exitcodes import (
    EXIT_CONNECTION,
    EXIT_ERROR,
    EXIT_LOG_GATE,
    EXIT_OK,
    EXIT_QA,
    EXIT_RECONCILE,
)
from pipeline.manifest import Manifest, new_run_id
from pipeline.sas_session import SasConnectionError, SasError, SasRunner

PLACEHOLDER_HOME = "/home/u00000000"
REMOTE_DIRS = ("raw_csv", "raw", "stage", "mart", "qa", "reports")
PROGRAMS = {
    "stage": "10_stage.sas",
    "mart": "20_mart.sas",
    "qa": "30_qa.sas",
    "report": "40_report.sas",
}
RUN_STEPS = ("ingest", "upload", "stage", "mart", "qa", "reconcile", "report")
REPORT_TYPES = ("xlsx", "pdf")
LIBRARIES = ("RAW", "STAGE", "MART", "QA")

# PROC COMPARE result bits that mean the data differ: an observation or variable present
# on one side only, unequal values, or a failed comparison. Bits for differing labels,
# formats and lengths are ignored.
COMPARE_DIFFERENCE_BITS = 64 | 128 | 1024 | 2048 | 4096 | 8192 | 16384 | 32768

_ROW_COUNT_SQL = """
proc sql;
    create table work.pipeline_counts as
    select libname, memname, nobs
    from dictionary.tables
    where libname in ({libs}) and memtype = 'DATA'
    order by libname, memname;
quit;
"""


class StepFailed(Exception):
    """A step failed in a way that has its own exit code."""

    def __init__(self, exit_code: int, message: str) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def sas_home(cfg: Mapping[str, Any]) -> str:
    home = str(cfg.get("sas", {}).get("home", "")).rstrip("/")
    if not home or home.startswith(PLACEHOLDER_HOME):
        raise StepFailed(
            EXIT_ERROR,
            "sas.home is not set: put your real ODA folder in config/pipeline.local.yaml",
        )
    return home


def sas_vars(cfg: Mapping[str, Any], run_id: str, year: int | None) -> dict[str, object]:
    """Macro variables pushed into SAS before any program runs (plan ADR-06)."""
    qa = cfg["qa"]
    return {
        "home": sas_home(cfg),
        "sample": cfg["dataset"].get("sample", 1),
        "run_id": run_id,
        "report_year": year or cfg.get("report", {}).get("default_year", ""),
        "qa_min_rows_bene": qa["min_rows"]["stage.bene_year"],
        "qa_min_rows_ip": qa["min_rows"]["stage.ip_claims"],
        "qa_max_null_from_dt": qa["max_null_pct"]["CLM_FROM_DT"],
        "qa_max_negative_pct": qa["max_negative_pct"],
        "qa_max_yoy_change": qa["max_yoy_change_pct"],
    }


def report_year(cfg: Mapping[str, Any], year: int | None) -> int:
    """The reporting year: --year if given, else report.default_year. Must be a data year."""
    chosen = year or cfg.get("report", {}).get("default_year")
    years = list(cfg["dataset"]["years"])
    if chosen not in years:
        raise StepFailed(EXIT_ERROR, f"report year {chosen} is not one of {years}")
    return int(chosen)


def report_states(cfg: Mapping[str, Any]) -> list[str]:
    """report.states as SAS sees them: 'all' or a two-digit SP_STATE_CODE."""
    states = []
    for value in cfg.get("report", {}).get("states") or ["all"]:
        text = str(value).strip().lower()
        if text != "all":
            text = text.zfill(2)
            if not re.fullmatch(r"\d{2}", text):
                raise StepFailed(
                    EXIT_ERROR, f"report.states: '{value}' is not 'all' or a two-digit state code"
                )
        states.append(text)
    return states


def contains_account(path: Path, home: str) -> bool:
    """True when a report file carries the server account name from a /home/<account> path."""
    match = re.match(r"/home/([^/]+)", home)
    if not match:
        return False
    account = match.group(1).encode()
    if path.suffix == ".xlsx":
        with zipfile.ZipFile(path) as book:
            return any(account in book.read(name) for name in book.namelist())
    return account in path.read_bytes()


def raw_files(cfg: Mapping[str, Any], root: Path) -> dict[str, Path]:
    """Local path of each extracted CSV, by config name."""
    raw = root / cfg["dataset"].get("data_dir", "data") / "raw"
    return {f.name: raw / Path(f.member).name for f in ingest_step.source_files(cfg)}


def pandas_kpis(cfg: Mapping[str, Any], root: Path, years: Sequence[int]) -> pd.DataFrame:
    """K1-K5 computed in pandas from the local raw CSVs."""
    files = raw_files(cfg, root)
    missing = [n for n in ["inpatient", *(f"bene_{y}" for y in years)] if n not in files]
    if missing:
        raise reconcile.ReconcileError(f"config has no dataset.files entry for {missing}")
    return reconcile.compute_kpis(
        reconcile.read_beneficiaries({y: files[f"bene_{y}"] for y in years}),
        reconcile.read_inpatient(files["inpatient"]),
        list(years),
    )


class Pipeline:
    """The steps that need a SAS session."""

    def __init__(
        self,
        cfg: Mapping[str, Any],
        root: Path,
        runner: Any,
        run_id: str,
        run_dir: Path,
        allowlist: Sequence[Any],
        out: Callable[[str], None] = print,
    ) -> None:
        self.cfg = cfg
        self.root = root
        self.runner = runner
        self.run_id = run_id
        self.run_dir = run_dir
        self.allowlist = allowlist
        self.out = out

    # ---- helpers ------------------------------------------------------------

    def submit(self, name: str, code: str, record: dict[str, Any]) -> str:
        """Submit SAS code, save its log and stop the run if the log gate blocks it."""
        log = self.runner.submit(code)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        (self.run_dir / f"{name}.log").write_text(log, encoding="utf-8")
        result = log_gate.scan_log(log, self.allowlist)
        record.setdefault("log_gate", {})[name] = result.counts()
        if not result.passed:
            self.out(log_gate.format_report(result, source=f"{name}.log"))
            raise StepFailed(EXIT_LOG_GATE, f"log gate blocked {name}")
        return log

    def program(self, filename: str) -> str:
        return (self.root / "sas" / filename).read_text(encoding="utf-8")

    # ---- steps --------------------------------------------------------------

    def setup(self, record: dict[str, Any], year: int | None) -> None:
        """Push config into SAS, create folders, define macros, assign libraries.

        The macro files are submitted as code rather than uploaded to an autocall
        library: an upload to ODA takes about five seconds per file (docs/adr/05).
        """
        self.runner.set_vars(**sas_vars(self.cfg, self.run_id, year))
        folders = "\n".join(f'libname _mk "&home/{d}";' for d in REMOTE_DIRS)
        macros = sorted((self.root / "sas" / "macros").glob("*.sas"))
        record["macros"] = len(macros)
        self.submit(
            "setup",
            "options notes source dlcreatedir;\n"
            f'libname _mk "&home";\n{folders}\nlibname _mk clear;\noptions nodlcreatedir;\n'
            + "\n".join(path.read_text(encoding="utf-8") for path in macros)
            + "\n"
            + self.program("00_setup.sas"),
            record,
        )

    def upload_data(self, record: dict[str, Any]) -> None:
        """Copy the CSVs to raw_csv on the server, skipping files already there."""
        home = sas_home(self.cfg)
        files = []
        for name, local in raw_files(self.cfg, self.root).items():
            if not local.exists():
                raise StepFailed(EXIT_ERROR, f"{local.name} not found; run `ingest` first")
            size = local.stat().st_size
            remote = f"{home}/raw_csv/{local.name}"
            if self.runner.remote_size(remote) == size:
                action = "already there"
            else:
                self.out(f"  uploading {local.name} ({size / 1e6:,.0f} MB) ...")
                self.runner.upload(local, remote)
                if self.runner.remote_size(remote) != size:
                    raise StepFailed(EXIT_ERROR, f"{local.name}: size differs after upload")
                action = "uploaded"
            files.append({"name": name, "bytes": size, "action": action})
        record["files"] = files

    def sas_program(self, step: str, record: dict[str, Any]) -> None:
        self.submit(step, self.program(PROGRAMS[step]), record)

    def qa(self, record: dict[str, Any]) -> None:
        """Run the QA checks; any result that is not PASS fails the run with code 2."""
        self.sas_program("qa", record)
        results = self.runner.table("results", "qa")
        results = results.apply(lambda col: col.str.strip() if col.dtype == object else col)
        results.to_csv(self.run_dir / "qa_results.csv", index=False)
        if results.empty or set(results["run_id"]) != {self.run_id}:
            raise StepFailed(EXIT_QA, "QA.RESULTS is empty or was not written by this run")
        failed = results[results["status"] != "PASS"]
        record["checks"] = len(results)
        record["failed"] = failed[["table", "check", "detail"]].to_dict("records")
        if len(failed):
            self.out(failed[["table", "check", "status", "detail"]].to_string(index=False))
            raise StepFailed(EXIT_QA, f"{len(failed)} of {len(results)} QA checks failed")

    def reconcile(self, record: dict[str, Any]) -> None:
        """Compare MART.KPI_SAS with pandas, in Python and with PROC COMPARE."""
        years = list(self.cfg["dataset"]["years"])
        tolerance = self.cfg["reconcile"]["tolerance"]
        kpis = pandas_kpis(self.cfg, self.root, years)
        table = reconcile.compare(self.runner.table("kpi_sas", "mart"), kpis, tolerance)
        table.to_csv(self.run_dir / "reconciliation.csv", index=False)

        self.runner.send_table(kpis, "kpi_py")
        self.runner.send_table(table, "kpi_recon")  # shown in the report
        criterion = min((v for v in tolerance.values() if v > 0), default=0)
        self.submit("kpi_compare", f"%kpi_compare(criterion={criterion})\n", record)
        code = int(float(self.runner.get_var("kpi_compare_rc") or 0))
        record["proc_compare"] = {
            "sysinfo": code,
            "criterion": criterion,
            "equal": code & COMPARE_DIFFERENCE_BITS == 0,
        }

        failed = int((table["status"] == "FAIL").sum())
        record["values"] = len(table)
        record["failed"] = failed
        if failed:
            self.out(reconcile.format_table(table[table["status"] == "FAIL"]))
            raise StepFailed(EXIT_RECONCILE, f"{failed} of {len(table)} KPI values differ")

    def report(self, record: dict[str, Any], year: int | None) -> None:
        """Write the Excel and PDF reports on the server and copy them to reports/."""
        chosen = report_year(self.cfg, year)
        states = report_states(self.cfg)
        home = sas_home(self.cfg)
        files = []
        for state in states:
            self.runner.set_vars(report_year=chosen, report_state=state)
            name = "report" if len(states) == 1 else f"report_{state}"
            self.submit(name, self.program(PROGRAMS["report"]), record)
            for kind in REPORT_TYPES:
                filename = f"synpuf_report_{chosen}_{state}.{kind}"
                remote = f"{home}/reports/{filename}"
                if not self.runner.remote_size(remote):
                    raise StepFailed(EXIT_ERROR, f"{filename} is missing or empty on the server")
                local = self.root / "reports" / filename
                self.runner.download(remote, local)
                if not local.exists() or local.stat().st_size == 0:
                    raise StepFailed(EXIT_ERROR, f"{filename} is missing or empty after download")
                if contains_account(local, home):
                    local.unlink()
                    raise StepFailed(
                        EXIT_ERROR, f"{filename} contains the server account name; file removed"
                    )
                files.append({"name": filename, "bytes": local.stat().st_size})
                self.out(f"  wrote reports/{filename}")
        record["files"] = files

    def row_counts(self, record: dict[str, Any]) -> None:
        libs = ", ".join(f"'{lib}'" for lib in LIBRARIES)
        self.submit("row_counts", _ROW_COUNT_SQL.format(libs=libs), record)
        counts = self.runner.table("pipeline_counts", "work")
        record["tables"] = {
            f"{str(r.libname).strip()}.{str(r.memname).strip()}": int(r.nobs)
            for r in counts.itertuples()
        }


def _local_ingest(cfg: Mapping[str, Any], root: Path, record: dict[str, Any]) -> None:
    """Download (or reuse) and verify the CMS files. No SAS connection needed."""
    manifest, _ = ingest_step.ingest(
        ingest_step.source_files(cfg),
        root / cfg["dataset"].get("data_dir", "data"),
        ingest_step.load_pins(root / "config" / "checksums.json"),
        pin=False,
        force=False,
        fetch=ingest_step.download,
    )
    record["files"] = [
        {"name": f["name"], "rows": f["rows"], "downloaded": f["downloaded"]}
        for f in manifest["files"]
    ]


def execute(
    steps: Sequence[str],
    cfg: Mapping[str, Any],
    root: Path,
    *,
    command: str,
    year: int | None = None,
    connect: Callable[[str], Any] = SasRunner,
    run_id: str | None = None,
    out: Callable[[str], None] = print,
) -> int:
    """Run the given steps in order and return the process exit code."""
    run_id = run_id or new_run_id()
    run_dir = root / "runs" / run_id
    manifest = Manifest(run_id, command)
    runner = None
    exit_code = EXIT_OK
    error: str | None = None

    def run_step(name: str, body: Callable[[dict[str, Any]], None]) -> None:
        with manifest.step(name) as record:
            body(record)
        out(f"{name:<12} ok  {manifest.data['steps'][-1]['seconds']:>7.1f}s")

    try:
        sas_steps = [s for s in steps if s != "ingest"]
        if sas_steps:
            sas_home(cfg)  # fail before connecting if the config is not usable
        if "report" in steps:
            report_year(cfg, year)
            report_states(cfg)
        allowlist = log_gate.load_allowlist(root / "config" / "log_allowlist.txt")
        if "ingest" in steps:
            run_step("ingest", lambda record: _local_ingest(cfg, root, record))
        if sas_steps:
            with manifest.step("connect"):
                runner = connect(cfg["sas"]["cfgname"])
            pipeline = Pipeline(cfg, root, runner, run_id, run_dir, allowlist, out)
            run_step("setup", lambda record: pipeline.setup(record, year))
            actions: dict[str, Callable[[dict[str, Any]], None]] = {
                "upload": pipeline.upload_data,
                "stage": lambda record: pipeline.sas_program("stage", record),
                "mart": lambda record: pipeline.sas_program("mart", record),
                "qa": pipeline.qa,
                "reconcile": pipeline.reconcile,
                "report": lambda record: pipeline.report(record, year),
            }
            for step in sas_steps:
                run_step(step, actions[step])
            run_step("row_counts", pipeline.row_counts)
    except StepFailed as exc:
        exit_code, error = exc.exit_code, str(exc)
    except SasConnectionError as exc:
        exit_code, error = EXIT_CONNECTION, str(exc)
    except (
        SasError,
        ingest_step.IngestError,
        reconcile.ReconcileError,
        log_gate.LogGateError,
        OSError,
    ) as exc:
        exit_code, error = EXIT_ERROR, str(exc)
    finally:
        manifest.finish(exit_code, error)
        path = manifest.write(run_dir)
        if runner is not None:
            try:
                runner.close()
            except Exception:  # a failed disconnect must not hide the run's own result
                pass

    if error:
        out(f"run FAILED (exit code {exit_code}): {error}")
    else:
        out("run passed")
    out(f"manifest: {path.relative_to(root)}")
    return exit_code
