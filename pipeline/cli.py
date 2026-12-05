"""Command-line entry point: python -m pipeline <command> [--year YYYY] [--dry-run].

Skeleton only. The commands are wired up in plan Phase 5.
"""

from __future__ import annotations

import argparse
import sys

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_QA = 2
EXIT_LOG_GATE = 3
EXIT_RECONCILE = 4
EXIT_CONNECTION = 5

COMMANDS = {
    "run": "run every step in order",
    "ingest": "download CMS files, write the checksum manifest, upload to ODA",
    "stage": "RAW -> STAGE",
    "mart": "STAGE -> MART",
    "qa": "run QA checks on STAGE and MART tables",
    "reconcile": "recompute KPIs in pandas and compare with SAS",
    "report": "write the Excel and PDF reports",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pipeline", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name, summary in COMMANDS.items():
        cmd = sub.add_parser(name, help=summary)
        cmd.add_argument("--year", type=int, help="reporting year (default: config value)")
        cmd.add_argument("--dry-run", action="store_true", help="show the steps without running")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    print(f"'{args.command}' is not implemented yet (plan Phase 5).", file=sys.stderr)
    return EXIT_ERROR
