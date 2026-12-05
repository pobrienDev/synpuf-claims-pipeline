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


def test_sas_defaults_for_by_hand_runs_match_the_config():
    """sas/local_defaults.sas repeats config values for SAS Studio; the copies must not drift."""
    import re

    from pipeline import run
    from pipeline.config import ROOT, load_config

    cfg = load_config(ROOT / "config" / "pipeline.yaml")
    cfg["sas"]["home"] = "/srv/any/synpuf"
    pushed = {k: str(v) for k, v in run.sas_vars(cfg, "manual", None).items()}
    text = (ROOT / "sas" / "local_defaults.sas").read_text()
    defaults = dict(re.findall(r"^%default\((\w+), (.+)\)$", text, re.MULTILINE))
    pushed["report_state"] = run.report_states(cfg)[0]
    assert set(defaults) == set(pushed)
    copied = {k: v for k, v in defaults.items() if k != "home"}
    assert copied == {k: pushed[k] for k in copied}
