"""Command-line entry point: python -m pipeline <command> [--year YYYY] [--dry-run].

`run` does everything except the reports. `report` is built in plan Phase 7.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pipeline import ingest as ingest_step
from pipeline import log_gate, reconcile
from pipeline import run as run_step
from pipeline.config import ROOT, load_config
from pipeline.exitcodes import (  # noqa: F401  (re-exported: callers use cli.EXIT_*)
    EXIT_CONNECTION,
    EXIT_ERROR,
    EXIT_LOG_GATE,
    EXIT_OK,
    EXIT_QA,
    EXIT_RECONCILE,
)

COMMANDS = {
    "run": "run every step in order: ingest, upload, stage, mart, qa, reconcile",
    "ingest": "download CMS files, verify checksums, extract the CSVs",
    "stage": "CSV -> RAW -> STAGE on the SAS server",
    "mart": "STAGE -> MART on the SAS server",
    "qa": "run QA checks on STAGE and MART tables",
    "reconcile": "recompute KPIs in pandas; compare with a CSV export of the SAS KPIs",
    "report": "write the Excel and PDF reports",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pipeline", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name, summary in COMMANDS.items():
        cmd = sub.add_parser(name, help=summary)
        cmd.add_argument("--year", type=int, help="reporting year (default: config value)")
        cmd.add_argument("--dry-run", action="store_true", help="show the steps without running")
        if name == "ingest":
            cmd.add_argument(
                "--pin",
                action="store_true",
                help="download fresh and record the checksums in config/checksums.json",
            )
            cmd.add_argument(
                "--force", action="store_true", help="download again even if a valid zip exists"
            )
        if name == "reconcile":
            cmd.add_argument(
                "--sas-kpis",
                type=Path,
                metavar="FILE",
                help="CSV export of the SAS KPI table (kpi, year, bucket, value) to compare with",
            )
    gate = sub.add_parser("gate", help="scan saved SAS log files with the log gate")
    gate.add_argument("logs", nargs="+", type=Path, metavar="LOG", help="SAS log file to scan")
    return parser


def _ingest(args: argparse.Namespace, root: Path = ROOT) -> int:
    try:
        cfg = load_config(root / "config" / "pipeline.yaml")
        files = ingest_step.source_files(cfg)
        if args.dry_run:
            for spec in files:
                print(f"would fetch {spec.name}: {spec.url}")
            return EXIT_OK
        pins_path = root / "config" / "checksums.json"
        data_dir = root / cfg["dataset"].get("data_dir", "data")
        manifest, pins = ingest_step.ingest(
            files,
            data_dir,
            ingest_step.load_pins(pins_path),
            pin=args.pin,
            force=args.force,
            fetch=ingest_step.download,
        )
    except ingest_step.IngestError as exc:
        print(f"ingest failed: {exc}", file=sys.stderr)
        return EXIT_ERROR
    if args.pin:
        ingest_step.save_pins(pins_path, pins)
        print(f"checksums recorded in {pins_path.relative_to(root)}; review and commit that file")
    for record in manifest["files"]:
        source = "downloaded" if record["downloaded"] else "reused"
        print(f"{record['name']:<12} {record['rows']:>10,} rows  {source}  {record['csv']}")
    print(f"manifest written to {(data_dir / 'manifest.json').relative_to(root)}")
    return EXIT_OK


def _gate(args: argparse.Namespace, root: Path = ROOT) -> int:
    try:
        allowlist = log_gate.load_allowlist(root / "config" / "log_allowlist.txt")
    except log_gate.LogGateError as exc:
        print(f"log gate: {exc}", file=sys.stderr)
        return EXIT_ERROR
    passed = True
    for path in args.logs:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"log gate: cannot read {path}: {exc.strerror}", file=sys.stderr)
            return EXIT_ERROR
        try:
            result = log_gate.scan_log(text, allowlist)
        except log_gate.LogGateError as exc:
            print(f"log gate: {path.name}: {exc}", file=sys.stderr)
            return EXIT_ERROR
        print(log_gate.format_report(result, source=path.name))
        passed = passed and result.passed
    return EXIT_OK if passed else EXIT_LOG_GATE


def _reconcile(args: argparse.Namespace, root: Path = ROOT) -> int:
    try:
        cfg = load_config(root / "config" / "pipeline.yaml")
        years = [args.year] if args.year else list(cfg["dataset"]["years"])
        if args.dry_run:
            print(f"would compute K1-K5 for {years} from the raw CSVs")
            return EXIT_OK
        kpis = run_step.pandas_kpis(cfg, root, years)
        if args.sas_kpis is None:
            print(reconcile.format_table(kpis))
            print("No SAS values given (--sas-kpis FILE), so nothing was compared.")
            return EXIT_OK
        sas = reconcile.read_kpi_csv(args.sas_kpis)
        table = reconcile.compare(
            sas[sas["year"].isin(years)], kpis, cfg["reconcile"]["tolerance"]
        )
    except (reconcile.ReconcileError, ingest_step.IngestError) as exc:
        print(f"reconcile failed: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(reconcile.format_table(table))
    failed = int((table["status"] == "FAIL").sum())
    if failed:
        print(f"reconciliation FAILED: {failed} of {len(table)} values differ")
        return EXIT_RECONCILE
    print(f"reconciliation passed: all {len(table)} values match")
    return EXIT_OK


SAS_COMMANDS = {
    "run": run_step.RUN_STEPS,
    "stage": ("stage",),
    "mart": ("mart",),
    "qa": ("qa",),
}


def _sas(args: argparse.Namespace, root: Path = ROOT, **kwargs) -> int:
    """Commands that submit SAS programs: run, stage, mart, qa."""
    steps = SAS_COMMANDS[args.command]
    if args.dry_run:
        print(f"would run: {', '.join(steps)}")
        return EXIT_OK
    cfg = load_config(root / "config" / "pipeline.yaml")
    return run_step.execute(steps, cfg, root, command=args.command, year=args.year, **kwargs)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "ingest":
        return _ingest(args)
    if args.command == "gate":
        return _gate(args)
    if args.command == "reconcile":
        return _reconcile(args)
    if args.command in SAS_COMMANDS:
        return _sas(args)
    print(f"'{args.command}' is not implemented yet (plan Phase 7).", file=sys.stderr)
    return EXIT_ERROR
