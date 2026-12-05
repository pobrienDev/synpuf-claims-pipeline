"""Orchestration tests. FakeRunner stands in for the SAS session, so nothing connects."""

import argparse
import json
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from pipeline import cli, run
from pipeline.config import load_config
from pipeline.manifest import Manifest, new_run_id
from pipeline.sas_session import SasConnectionError

FIXTURES = Path(__file__).parent / "fixtures"
RUN_ID = "RUN1"
CLEAN_LOG = "NOTE: The data set WORK.A has 1 observations and 1 variables.\n"
BAD_LOG = "NOTE: Variable z is uninitialized.\n"
SAS_STEPS = ("upload", "stage", "mart", "qa", "reconcile", "report")


@pytest.fixture
def project(tmp_path):
    """A throwaway project: config, SAS programs and the fixture CSVs as raw data."""
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "pipeline.yaml").write_text(
        "dataset:\n  sample: 1\n  years: [2008, 2009]\n  data_dir: data\n  files:\n"
        "    - {name: bene_2008, url: 'https://x.test/a.zip', member: bene_2008.csv}\n"
        "    - {name: bene_2009, url: 'https://x.test/b.zip', member: bene_2009.csv}\n"
        "    - {name: inpatient, url: 'https://x.test/c.zip', member: inpatient.csv}\n"
        "sas:\n  cfgname: oda\n  home: /home/u00000000/synpuf\n"
        "report:\n  default_year: 2009\n"
        "qa:\n  min_rows: {stage.bene_year: 5, stage.ip_claims: 3}\n"
        "  max_null_pct: {DESYNPUF_ID: 0, CLM_FROM_DT: 0.1}\n"
        "  max_negative_pct: 1\n  max_yoy_change_pct: 10\n"
        "reconcile:\n  tolerance: {K1: 0, K2: 0, K3: 0.01, K4: 0.0001, K5: 0.01}\n"
    )
    (tmp_path / "config" / "pipeline.local.yaml").write_text("sas:\n  home: /srv/test/synpuf\n")
    macros = tmp_path / "sas" / "macros"
    macros.mkdir(parents=True)
    (macros / "to_date.sas").write_text("%macro to_date(var); %mend to_date;\n")
    for name in ("00_setup", "10_stage", "20_mart", "30_qa", "40_report"):
        (tmp_path / "sas" / f"{name}.sas").write_text(f"/* program {name} */\n")
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    for name in ("bene_2008.csv", "bene_2009.csv", "inpatient.csv"):
        (raw / name).write_bytes((FIXTURES / name).read_bytes())
    return tmp_path


class FakeRunner:
    """Records what the pipeline asks of SAS and answers from prepared values."""

    def __init__(self, project: Path):
        cfg = load_config(project / "config" / "pipeline.yaml")
        self.vars: dict[str, str] = {"kpi_compare_rc": "0"}
        self.submitted: list[str] = []
        self.logs_by_marker: dict[str, str] = {}
        self.uploads: list[str] = []
        self.sent: dict[str, pd.DataFrame] = {}
        self.downloads: list[str] = []
        self.report_bytes = b"report"
        self.closed = False
        self.remote_sizes = {
            f"/srv/test/synpuf/raw_csv/{p.name}": p.stat().st_size
            for p in run.raw_files(cfg, project).values()
        }
        for kind in run.REPORT_TYPES:
            self.remote_sizes[f"/srv/test/synpuf/reports/synpuf_report_2009_all.{kind}"] = 6
        self.tables = {
            ("qa", "results"): pd.DataFrame(
                {
                    "table": ["STAGE.BENE_YEAR ", "MART.KPI_SAS"],
                    "check": ["ROW_COUNT", "UNIQUE_KEY"],
                    "status": ["PASS", "PASS"],
                    "detail": ["11 rows", "0 duplicate keys"],
                    "run_id": [RUN_ID, RUN_ID],
                }
            ),
            ("mart", "kpi_sas"): run.pandas_kpis(cfg, project, [2008, 2009]),
            ("work", "pipeline_counts"): pd.DataFrame(
                {"libname": ["STAGE "], "memname": ["BENE_YEAR"], "nobs": [11.0]}
            ),
        }

    def set_vars(self, **values):
        self.vars.update({k: str(v) for k, v in values.items()})

    def get_var(self, name):
        return self.vars[name]

    def submit(self, code):
        self.submitted.append(code)
        return next((log for m, log in self.logs_by_marker.items() if m in code), CLEAN_LOG)

    def table(self, name, lib):
        return self.tables[(lib, name)]

    def send_table(self, frame, name, lib="work"):
        self.sent[name] = frame

    def remote_size(self, remote):
        return self.remote_sizes.get(remote)

    def upload(self, local, remote):
        self.uploads.append(remote)
        self.remote_sizes[remote] = Path(local).stat().st_size

    def download(self, remote, local):
        self.downloads.append(remote)
        Path(local).parent.mkdir(parents=True, exist_ok=True)
        Path(local).write_bytes(self.report_bytes)

    def close(self):
        self.closed = True


def execute(project, runner, steps=SAS_STEPS, **kwargs):
    cfg = load_config(project / "config" / "pipeline.yaml")
    lines: list[str] = []
    code = run.execute(
        steps,
        cfg,
        project,
        command="run",
        connect=lambda cfgname: runner,
        run_id=RUN_ID,
        out=lines.append,
        **kwargs,
    )
    manifest = json.loads((project / "runs" / RUN_ID / "manifest.json").read_text())
    return code, manifest, "\n".join(lines)


def step_names(manifest):
    return [s["name"] for s in manifest["steps"]]


# ---- the happy path -----------------------------------------------------------


def test_full_run_passes_and_records_every_step(project):
    runner = FakeRunner(project)
    code, manifest, out = execute(project, runner)
    assert code == cli.EXIT_OK
    assert step_names(manifest) == ["connect", "setup", *SAS_STEPS, "row_counts"]
    assert {s["status"] for s in manifest["steps"]} == {"ok"}
    assert manifest["status"] == "ok" and manifest["exit_code"] == 0
    assert "run passed" in out
    assert runner.closed


def test_config_is_pushed_into_sas_before_any_code_runs(project):
    runner = FakeRunner(project)
    execute(project, runner, year=2008)
    assert runner.vars["home"] == "/srv/test/synpuf"
    assert runner.vars["run_id"] == RUN_ID
    assert runner.vars["report_year"] == "2008"
    assert runner.vars["qa_min_rows_bene"] == "5"
    assert runner.vars["qa_max_null_from_dt"] == "0.1"
    assert runner.vars["qa_max_negative_pct"] == "1"
    assert runner.vars["qa_max_yoy_change"] == "10"


def test_setup_creates_folders_defines_macros_then_runs_setup_program(project):
    runner = FakeRunner(project)
    execute(project, runner)
    setup = runner.submitted[0]
    assert 'libname _mk "&home/raw_csv";' in setup
    assert setup.index("%macro to_date") < setup.index("/* program 00_setup */")
    assert "options notes source" in setup


def test_programs_run_in_order_and_logs_are_saved(project):
    runner = FakeRunner(project)
    execute(project, runner)
    programs = [c for c in runner.submitted if c.startswith("/* program")]
    assert [p.split()[2] for p in programs] == ["10_stage", "20_mart", "30_qa", "40_report"]
    saved = {p.name for p in (project / "runs" / RUN_ID).iterdir()}
    logs = {"setup.log", "stage.log", "mart.log", "qa.log", "kpi_compare.log", "report.log"}
    assert logs <= saved
    assert {"qa_results.csv", "reconciliation.csv", "manifest.json"} <= saved


def test_manifest_holds_row_counts_qa_and_reconciliation(project):
    _, manifest, _ = execute(project, FakeRunner(project))
    steps = {s["name"]: s for s in manifest["steps"]}
    assert steps["row_counts"]["tables"] == {"STAGE.BENE_YEAR": 11}
    assert steps["qa"]["checks"] == 2 and steps["qa"]["failed"] == []
    assert steps["reconcile"]["values"] == 16 and steps["reconcile"]["failed"] == 0
    assert steps["reconcile"]["proc_compare"] == {"sysinfo": 0, "criterion": 0.0001, "equal": True}
    assert steps["stage"]["log_gate"]["stage"] == {"BLOCK": {}, "WARN": {}, "ALLOW": {}}


def test_a_single_step_command_runs_only_that_step(project):
    runner = FakeRunner(project)
    code, manifest, _ = execute(project, runner, steps=("mart",))
    assert code == cli.EXIT_OK
    assert step_names(manifest) == ["connect", "setup", "mart", "row_counts"]
    assert not any("10_stage" in c for c in runner.submitted)


# ---- upload ---------------------------------------------------------------------


def test_upload_skips_files_already_on_the_server(project):
    runner = FakeRunner(project)
    _, manifest, _ = execute(project, runner, steps=("upload",))
    assert runner.uploads == []
    assert {f["action"] for f in manifest["steps"][2]["files"]} == {"already there"}


def test_upload_sends_missing_or_changed_files(project):
    runner = FakeRunner(project)
    del runner.remote_sizes["/srv/test/synpuf/raw_csv/inpatient.csv"]
    runner.remote_sizes["/srv/test/synpuf/raw_csv/bene_2008.csv"] = 1
    code, manifest, out = execute(project, runner, steps=("upload",))
    assert code == cli.EXIT_OK
    assert sorted(Path(u).name for u in runner.uploads) == ["bene_2008.csv", "inpatient.csv"]
    assert "uploading inpatient.csv" in out


def test_upload_needs_the_local_file(project):
    runner = FakeRunner(project)
    (project / "data" / "raw" / "inpatient.csv").unlink()
    code, _, out = execute(project, runner, steps=("upload",))
    assert code == cli.EXIT_ERROR
    assert "inpatient.csv not found; run `ingest` first" in out
    assert runner.closed


# ---- failures: each has its own exit code, and the manifest is always written ---------


def test_log_gate_failure_stops_the_run_with_code_3(project):
    runner = FakeRunner(project)
    runner.logs_by_marker["10_stage"] = BAD_LOG
    code, manifest, out = execute(project, runner)
    assert code == cli.EXIT_LOG_GATE == 3
    assert step_names(manifest)[-1] == "stage"
    assert manifest["steps"][-1]["status"] == "failed"
    assert manifest["status"] == "failed" and manifest["error"] == "log gate blocked stage"
    assert "uninitialized" in out
    assert not any("20_mart" in c for c in runner.submitted)
    assert runner.closed


def test_failed_qa_check_stops_the_run_with_code_2(project):
    runner = FakeRunner(project)
    runner.tables[("qa", "results")].loc[1, "status"] = "FAIL"
    code, manifest, out = execute(project, runner)
    assert code == cli.EXIT_QA == 2
    assert step_names(manifest)[-1] == "qa"
    assert manifest["steps"][-1]["failed"] == [
        {"table": "MART.KPI_SAS", "check": "UNIQUE_KEY", "detail": "0 duplicate keys"}
    ]
    assert "1 of 2 QA checks failed" in out


def test_qa_results_from_another_run_are_not_trusted(project):
    runner = FakeRunner(project)
    runner.tables[("qa", "results")]["run_id"] = "OLD"
    code, _, out = execute(project, runner)
    assert code == cli.EXIT_QA
    assert "not written by this run" in out


def test_kpi_mismatch_stops_the_run_with_code_4(project):
    runner = FakeRunner(project)
    kpis = runner.tables[("mart", "kpi_sas")].copy()
    kpis.loc[kpis["kpi"] == "K4", "value"] += 0.01
    runner.tables[("mart", "kpi_sas")] = kpis
    code, manifest, out = execute(project, runner)
    assert code == cli.EXIT_RECONCILE == 4
    assert manifest["steps"][-1]["failed"] == 2
    assert "2 of 16 KPI values differ" in out


def test_proc_compare_difference_is_recorded(project):
    runner = FakeRunner(project)
    runner.vars["kpi_compare_rc"] = "4096"
    code, manifest, _ = execute(project, runner)
    assert code == cli.EXIT_OK  # the per-KPI tolerances are judged in Python
    compare = {s["name"]: s for s in manifest["steps"]}["reconcile"]["proc_compare"]
    assert compare["sysinfo"] == 4096 and compare["equal"] is False
    assert len(runner.sent["kpi_py"]) == 16


def test_connection_failure_gives_code_5_and_still_writes_the_manifest(project):
    def connect(cfgname):
        raise SasConnectionError("could not connect")

    cfg = load_config(project / "config" / "pipeline.yaml")
    code = run.execute(
        ("stage",), cfg, project, command="stage", connect=connect, run_id=RUN_ID,
        out=lambda line: None,
    )
    manifest = json.loads((project / "runs" / RUN_ID / "manifest.json").read_text())
    assert code == cli.EXIT_CONNECTION == 5
    assert manifest["steps"] == [{"name": "connect", "status": "failed", "seconds": 0.0}]
    assert manifest["error"] == "could not connect"


def test_placeholder_home_is_rejected_before_connecting(project):
    (project / "config" / "pipeline.local.yaml").unlink()
    connected = []
    cfg = load_config(project / "config" / "pipeline.yaml")
    code = run.execute(
        ("stage",), cfg, project, command="stage", connect=connected.append, run_id=RUN_ID,
        out=lambda line: None,
    )
    assert code == cli.EXIT_ERROR
    assert connected == []
    manifest = json.loads((project / "runs" / RUN_ID / "manifest.json").read_text())
    assert "pipeline.local.yaml" in manifest["error"]


def test_ingest_step_runs_locally_before_connecting(project, monkeypatch):
    calls = []

    def fake_ingest(cfg, root, record):
        calls.append("ingest")
        record["files"] = []

    monkeypatch.setattr(run, "_local_ingest", fake_ingest)
    code, manifest, _ = execute(project, FakeRunner(project), steps=("ingest", "stage"))
    assert code == cli.EXIT_OK
    assert step_names(manifest)[:2] == ["ingest", "connect"]
    assert calls == ["ingest"]


# ---- CLI ------------------------------------------------------------------------


def test_cli_dry_run_lists_the_steps_without_connecting(project, capsys):
    args = argparse.Namespace(command="run", dry_run=True, year=None)
    assert cli._sas(args, root=project) == cli.EXIT_OK
    assert capsys.readouterr().out.strip() == (
        "would run: ingest, upload, stage, mart, qa, reconcile, report"
    )
    assert not (project / "runs").exists()


def test_cli_stage_command_runs_the_stage_step(project, capsys):
    runner = FakeRunner(project)
    args = argparse.Namespace(command="stage", dry_run=False, year=None)
    assert cli._sas(args, root=project, connect=lambda cfgname: runner) == cli.EXIT_OK
    assert any("10_stage" in c for c in runner.submitted)
    assert "run passed" in capsys.readouterr().out


# ---- reports --------------------------------------------------------------------


def test_report_step_downloads_both_files_and_records_them(project):
    runner = FakeRunner(project)
    code, manifest, out = execute(project, runner)
    assert code == cli.EXIT_OK
    names = ["synpuf_report_2009_all.xlsx", "synpuf_report_2009_all.pdf"]
    assert [Path(r).name for r in runner.downloads] == names
    assert all((project / "reports" / n).read_bytes() == b"report" for n in names)
    record = {s["name"]: s for s in manifest["steps"]}["report"]
    assert record["files"] == [{"name": n, "bytes": 6} for n in names]
    assert runner.vars["report_state"] == "all"
    assert list(runner.sent["kpi_recon"].columns)[-1] == "status"
    assert "wrote reports/synpuf_report_2009_all.pdf" in out


def test_report_uses_the_year_given_on_the_command_line(project):
    runner = FakeRunner(project)
    for kind in run.REPORT_TYPES:
        runner.remote_sizes[f"/srv/test/synpuf/reports/synpuf_report_2008_all.{kind}"] = 6
    code, _, _ = execute(project, runner, steps=("report",), year=2008)
    assert code == cli.EXIT_OK
    assert runner.vars["report_year"] == "2008"
    assert (project / "reports" / "synpuf_report_2008_all.xlsx").exists()


def test_report_runs_once_per_state(project):
    config = project / "config" / "pipeline.yaml"
    config.write_text(config.read_text().replace("2009\n", "2009\n  states: [5, '36']\n"))
    runner = FakeRunner(project)
    for state in ("05", "36"):
        for kind in run.REPORT_TYPES:
            runner.remote_sizes[f"/srv/test/synpuf/reports/synpuf_report_2009_{state}.{kind}"] = 6
    code, manifest, _ = execute(project, runner, steps=("report",))
    assert code == cli.EXIT_OK
    assert len(runner.downloads) == 4
    assert {"report_05.log", "report_36.log"} <= {
        p.name for p in (project / "runs" / RUN_ID).iterdir()
    }


def test_missing_report_file_fails_the_run(project):
    runner = FakeRunner(project)
    del runner.remote_sizes["/srv/test/synpuf/reports/synpuf_report_2009_all.pdf"]
    code, manifest, out = execute(project, runner)
    assert code == cli.EXIT_ERROR
    assert "synpuf_report_2009_all.pdf is missing or empty on the server" in out
    assert manifest["steps"][-1]["name"] == "report"


def test_empty_download_fails_the_run(project):
    runner = FakeRunner(project)
    runner.report_bytes = b""
    code, _, out = execute(project, runner)
    assert code == cli.EXIT_ERROR
    assert "missing or empty after download" in out


def test_bad_report_year_or_state_is_rejected_before_connecting(project):
    connected = []
    cfg = load_config(project / "config" / "pipeline.yaml")
    kwargs = dict(command="report", connect=connected.append, run_id=RUN_ID, out=lambda _: None)
    assert run.execute(("report",), cfg, project, year=1999, **kwargs) == cli.EXIT_ERROR
    cfg["report"]["states"] = ["Ohio"]
    assert run.execute(("report",), cfg, project, **kwargs) == cli.EXIT_ERROR
    assert connected == []


def test_report_carrying_the_server_account_name_is_removed(tmp_path):
    pdf = tmp_path / "r.pdf"
    pdf.write_bytes(b"%PDF /Author (u00000000)")
    assert run.contains_account(pdf, "/home/u00000000/synpuf")
    assert not run.contains_account(pdf, "/home/someone/synpuf")
    assert not run.contains_account(pdf, "/srv/test/synpuf")
    book = tmp_path / "r.xlsx"
    with zipfile.ZipFile(book, "w") as z:
        z.writestr("docProps/core.xml", "<dc:creator>u00000000</dc:creator>")
    assert run.contains_account(book, "/home/u00000000/synpuf")


def test_cli_report_command_reconciles_then_reports(project, capsys):
    runner = FakeRunner(project)
    args = argparse.Namespace(command="report", dry_run=False, year=None)
    assert cli._sas(args, root=project, connect=lambda cfgname: runner) == cli.EXIT_OK
    assert "reconcile" in capsys.readouterr().out
    assert len(runner.downloads) == 2


# ---- manifest ---------------------------------------------------------------------


def test_manifest_step_records_failure_and_time(tmp_path):
    manifest = Manifest("R", "run")
    with manifest.step("good") as record:
        record["rows"] = 3
    with pytest.raises(ValueError), manifest.step("bad"):
        raise ValueError("boom")
    manifest.finish(3, "log gate blocked bad")
    data = json.loads(manifest.write(tmp_path / "runs" / "R").read_text())
    assert [(s["name"], s["status"]) for s in data["steps"]] == [("good", "ok"), ("bad", "failed")]
    assert data["steps"][0]["rows"] == 3 and "seconds" in data["steps"][1]
    assert data["status"] == "failed" and data["exit_code"] == 3


def test_run_id_is_a_utc_timestamp():
    assert len(new_run_id()) == len("20261205T204253Z")
    assert new_run_id().endswith("Z")
