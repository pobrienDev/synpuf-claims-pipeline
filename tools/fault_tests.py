"""Fault injection: plant one bug at a time in the SAS code and see which check stops the run.

    python tools/fault_tests.py              # every fault, then a clean run
    python tools/fault_tests.py NAME ...     # chosen faults, then a clean run
    python tools/fault_tests.py --list

Each fault is a one-line change to a copy of the sas/ folder; the repository files are never
edited. The pipeline (stage, mart, qa, reconcile) is run against SAS with that copy, and the
exit code is compared with the one expected. The faulty runs overwrite the STAGE and MART
tables on the server, so a clean run always follows to put them back.

Needs a working SAS connection, so this is run by hand and not in CI. Results are written
up in docs/fault_tests.md. Plan section 7 (fault injection).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import run  # noqa: E402
from pipeline.config import load_config  # noqa: E402
from pipeline.exitcodes import EXIT_LOG_GATE, EXIT_OK, EXIT_QA, EXIT_RECONCILE  # noqa: E402

STEPS = ("stage", "mart", "qa", "reconcile")
CAUGHT_BY = {EXIT_QA: "QA", EXIT_LOG_GATE: "log gate", EXIT_RECONCILE: "reconciliation"}


@dataclass(frozen=True)
class Fault:
    name: str
    what: str
    file: str  # under sas/
    old: str
    new: str
    expect: int


FAULTS = (
    Fault(
        "duplicate_claims",
        "Two-segment claims are no longer collapsed, so STAGE.IP_CLAIMS has duplicate CLM_IDs",
        "macros/stage_inpatient.sas",
        "    if first.CLM_ID;\n",
        "",
        EXIT_QA,
    ),
    Fault(
        "misspelled_variable",
        "A chronic-condition flag is misspelled (SP_DIABETS) in the chronic count",
        "macros/mart_bene_year.sas",
        "SP_DIABETES, SP_ISCHMCHT",
        "SP_DIABETS, SP_ISCHMCHT",
        EXIT_LOG_GATE,
    ),
    Fault(
        "many_to_many_merge",
        "Claim totals are kept per segment, so the merge has repeated CLM_IDs on both sides",
        "macros/stage_inpatient.sas",
        "    group by CLM_ID\n",
        "    group by CLM_ID, SEGMENT\n",
        EXIT_LOG_GATE,
    ),
    Fault(
        "readmit_31_days",
        "The readmission window is 1 to 31 days instead of 1 to 30",
        "macros/mart_readmit_30.sas",
        "between 1 and 30",
        "between 1 and 31",
        EXIT_RECONCILE,
    ),
)


def apply_fault(fault: Fault, sas_dir: Path) -> None:
    """Make the fault's one change in sas_dir. The text to replace must occur exactly once."""
    path = sas_dir / fault.file
    text = path.read_text(encoding="utf-8")
    if text.count(fault.old) != 1:
        raise ValueError(f"{fault.name}: expected one match in {fault.file}, found "
                         f"{text.count(fault.old)}; update tools/fault_tests.py")
    path.write_text(text.replace(fault.old, fault.new), encoding="utf-8")


def faulty_project(fault: Fault | None, root: Path, workdir: Path) -> Path:
    """A project folder that shares config and data with root but has its own sas/ copy."""
    project = workdir / (fault.name if fault else "clean")
    project.mkdir()
    (project / "config").symlink_to(root / "config", target_is_directory=True)
    (project / "data").symlink_to(root / "data", target_is_directory=True)
    shutil.copytree(root / "sas", project / "sas")
    if fault:
        apply_fault(fault, project / "sas")
    return project


def run_one(
    fault: Fault | None, root: Path, workdir: Path, connect: Callable[[str], Any] | None = None
) -> tuple[int, str]:
    """Run the pipeline with one fault planted (or none). Returns (exit code, last message)."""
    project = faulty_project(fault, root, workdir)
    cfg = load_config(project / "config" / "pipeline.yaml")
    lines: list[str] = []
    kwargs = {"connect": connect} if connect else {}
    code = run.execute(STEPS, cfg, project, command="fault_test", out=lines.append, **kwargs)
    reason = next((line for line in reversed(lines) if line.startswith("run ")), "")
    return code, f"{reason}{failure_detail(project)}"


def failure_detail(project: Path) -> str:
    """Which QA checks or how many KPI values failed, read from the run's manifest."""
    manifests = sorted((project / "runs").glob("*/manifest.json"))
    if not manifests:
        return ""
    failed = [s for s in json.loads(manifests[-1].read_text())["steps"] if s["status"] == "failed"]
    if not failed or "failed" not in failed[0]:
        return ""
    detail = failed[0]["failed"]
    if not isinstance(detail, list):
        return ""
    return " [" + "; ".join(f"{d['table']} {d['check']}: {d['detail']}" for d in detail) + "]"


def main(argv: Sequence[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*", metavar="NAME", help="faults to plant (default: all)")
    parser.add_argument("--list", action="store_true", help="list the faults and stop")
    args = parser.parse_args(argv)
    by_name = {f.name: f for f in FAULTS}
    if args.list:
        for fault in FAULTS:
            print(f"{fault.name:<22} {fault.what}")
        return 0
    unknown = [n for n in args.names if n not in by_name]
    if unknown:
        parser.error(f"unknown fault(s): {', '.join(unknown)}")
    chosen = [by_name[n] for n in args.names] or list(FAULTS)

    all_caught = True
    with tempfile.TemporaryDirectory() as tmp:
        for fault in chosen:
            code, reason = run_one(fault, root, Path(tmp))
            caught = code == fault.expect
            all_caught = all_caught and caught
            verdict = "caught" if caught else "NOT CAUGHT AS EXPECTED"
            print(f"{fault.name:<22} exit {code} ({CAUGHT_BY.get(code, 'not caught')}) "
                  f"{verdict}: {reason}")
        code, reason = run_one(None, root, Path(tmp))
        print(f"{'clean run':<22} exit {code}: {reason}")
    return 0 if all_caught and code == EXIT_OK else 1


if __name__ == "__main__":
    raise SystemExit(main())
