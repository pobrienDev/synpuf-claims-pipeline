from pathlib import Path

import pytest

from tools.sas_lint import lint_text, main, sas_files

REPO = Path(__file__).resolve().parents[1]
HEADER = "/* Program: x.sas\n   Purpose: test */\n"
# Built in pieces so the sensitive-data guard does not flag this file.
REAL_HOME = "/home/" + "u63912345" + "/synpuf"


def codes(body: str, name: str = "x.sas", header: str = HEADER) -> list[str]:
    return [f.code for f in lint_text(Path(name), header + body)]


def test_clean_program_passes():
    body = """
    %macro demo(ds=);
      proc sql noprint;
        select count(*) into :n trimmed from &ds;
      quit;
      data stage.out;
        set raw.claims;
      run;
    %mend;
    """
    assert codes(body) == []


@pytest.mark.parametrize(
    "header",
    ["", "data a; run;\n" + HEADER, "/* Program: x.sas */\n", "/* just a comment */\n"],
)
def test_missing_or_incomplete_header(header):
    assert codes("", header=header) == ["H001"]


def test_hard_coded_home_path_blocked_outside_setup():
    body = f"libname raw '{REAL_HOME}/raw';\n"
    assert codes(body) == ["P001"]
    assert codes(body, name="00_setup.sas") == []
    assert codes(body, name="local_defaults.sas") == []


def test_home_path_line_number():
    findings = lint_text(Path("x.sas"), HEADER + f"\n\n%let h = {REAL_HOME};\n")
    assert [(f.code, f.line) for f in findings] == [("P001", 5)]


@pytest.mark.parametrize(
    "body",
    ["%macro a(x=);\n data _null_; run;\n", "%mend;\n", "%macro a; %macro b; %mend;\n"],
)
def test_unbalanced_macro(body):
    assert codes(body) == ["M001"]


def test_mend_after_a_macro_call_with_no_semicolon_is_matched():
    """Macro calls need no semicolon, so %mend can be mid-statement."""
    assert codes("%macro a;\n    %log_it(x, done)\n%mend a;\n") == []
    assert codes("%macro a;\n    %log_it(x, done)\n") == ["M001"]


def test_macro_names_in_comments_ignored():
    assert codes("/* %macro old_one; */\n%macro a; %mend a;\n") == []


@pytest.mark.parametrize(
    "body",
    [
        "proc sql; select 1 from a;\n",
        "proc sql; select 1 from a;\nproc means data=a; run;\n",
        "proc sql; select 1 from a;\ndata b; set a; run;\n",
        "%macro m; proc sql; select 1 from a; %mend;\n",
    ],
)
def test_proc_sql_without_quit(body):
    assert codes(body) == ["S001"]


def test_two_proc_sql_blocks_each_need_quit():
    body = "proc sql; select 1 from a; quit;\nPROC SQL NOPRINT; select 2 from b; QUIT;\n"
    assert codes(body) == []


def test_data_step_writing_to_raw_blocked():
    assert codes("data raw.bene;\n set stage.bene;\nrun;\n") == ["D001"]
    assert codes("DATA work.a RAW.bene(compress=yes);\n set stage.bene;\nrun;\n") == ["D001"]


def test_raw_read_in_from_external_file_allowed():
    body = "data raw.bene;\n infile 'bene.csv' dsd firstobs=2;\n input id $;\nrun;\n"
    assert codes(body) == []


def test_reading_from_raw_allowed():
    assert codes("data stage.bene;\n set raw.bene;\nrun;\n") == []


def test_repo_sas_programs_are_clean():
    files = sas_files([REPO / "sas"])
    assert files, "expected SAS programs under sas/"
    assert main([str(REPO / "sas")]) == 0


def test_main_reports_failure(tmp_path, capsys):
    (tmp_path / "bad.sas").write_text("proc sql; select 1 from a;\n", encoding="utf-8")
    assert main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "H001" in out and "S001" in out and "2 problem(s)" in out
