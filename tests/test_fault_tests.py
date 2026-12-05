"""The fault-injection tool, checked without SAS: every planted bug must still apply."""

import shutil
from pathlib import Path

import pytest

from tools import fault_tests

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("fault", fault_tests.FAULTS, ids=lambda f: f.name)
def test_each_fault_changes_exactly_one_place_in_the_real_code(fault, tmp_path):
    shutil.copytree(ROOT / "sas", tmp_path / "sas")
    before = (tmp_path / "sas" / fault.file).read_text()
    fault_tests.apply_fault(fault, tmp_path / "sas")
    after = (tmp_path / "sas" / fault.file).read_text()
    assert after != before
    assert (ROOT / "sas" / fault.file).read_text() == before  # the repository is untouched


def test_a_fault_that_no_longer_matches_is_an_error(tmp_path):
    (tmp_path / "macros").mkdir()
    (tmp_path / "macros" / "mart_readmit_30.sas").write_text("between 1 and 28")
    fault = next(f for f in fault_tests.FAULTS if f.name == "readmit_31_days")
    with pytest.raises(ValueError, match="expected one match"):
        fault_tests.apply_fault(fault, tmp_path)


def test_every_layer_is_expected_to_catch_something():
    assert {fault_tests.CAUGHT_BY[f.expect] for f in fault_tests.FAULTS} == {
        "QA",
        "log gate",
        "reconciliation",
    }


def test_faulty_project_shares_config_and_data_but_copies_sas(tmp_path):
    root = tmp_path / "root"
    for folder in ("config", "data", "sas/macros"):
        (root / folder).mkdir(parents=True)
    (root / "sas" / "macros" / "mart_readmit_30.sas").write_text("x between 1 and 30")
    work = tmp_path / "work"
    work.mkdir()
    fault = next(f for f in fault_tests.FAULTS if f.name == "readmit_31_days")
    project = fault_tests.faulty_project(fault, root, work)
    assert (project / "config").resolve() == (root / "config").resolve()
    assert "1 and 31" in (project / "sas" / "macros" / "mart_readmit_30.sas").read_text()
    assert "1 and 30" in (root / "sas" / "macros" / "mart_readmit_30.sas").read_text()


def test_main_reports_caught_and_missed_faults(monkeypatch, capsys):
    codes = {"duplicate_claims": 2, "readmit_31_days": 0, None: 0}
    monkeypatch.setattr(
        fault_tests,
        "run_one",
        lambda fault, root, workdir: (codes[fault.name if fault else None], "run x"),
    )
    assert fault_tests.main(["duplicate_claims"]) == 0
    assert "exit 2 (QA) caught" in capsys.readouterr().out
    assert fault_tests.main(["readmit_31_days"]) == 1
    assert "NOT CAUGHT AS EXPECTED" in capsys.readouterr().out


def test_list_and_unknown_names(capsys):
    assert fault_tests.main(["--list"]) == 0
    assert "many_to_many_merge" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        fault_tests.main(["no_such_fault"])
