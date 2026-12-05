from pathlib import Path

import pytest
import yaml

from pipeline.cli import COMMANDS, build_parser

CONFIG = Path(__file__).resolve().parents[1] / "config" / "pipeline.yaml"


@pytest.fixture(scope="module")
def cfg() -> dict:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def test_config_has_every_section(cfg):
    assert set(cfg) == {"dataset", "sas", "report", "qa", "reconcile"}


def test_every_kpi_has_a_tolerance(cfg):
    assert set(cfg["reconcile"]["tolerance"]) == {"K1", "K2", "K3", "K4", "K5"}


def test_committed_config_uses_placeholder_oda_home(cfg):
    assert cfg["sas"]["home"].startswith("/home/u00000000/")


@pytest.mark.parametrize("command", COMMANDS)
def test_cli_accepts_each_command(command):
    args = build_parser().parse_args([command, "--year", "2009", "--dry-run"])
    assert (args.command, args.year, args.dry_run) == (command, 2009, True)
