"""Log gate tests.

Most sample logs are written by hand from SAS's standard message wording.
The files in tests/fixtures/logs/ are real logs from SAS on ODA, with the user id masked:
three downloaded from SAS Studio (HTML) and one returned by saspy (plain text).
"""

import argparse
import re
from pathlib import Path

import pytest

from pipeline import cli
from pipeline.log_gate import (
    LogGateError,
    format_report,
    load_allowlist,
    messages,
    scan_log,
    to_text,
)

LOGS = Path(__file__).parent / "fixtures" / "logs"
REAL_HTML_LOG = LOGS / "sas_studio_clean.html"

CLEAN_LOG = """\
1          data stage.bene;
2             set raw.bene;
3             /* make sure no variable is uninitialized here */
4             %put WARNING- this echoed source line is not a message;
5          run;

NOTE: There were 116352 observations read from the data set RAW.BENE.
NOTE: The data set STAGE.BENE has 116352 observations and 32 variables.
NOTE: DATA statement used (Total process time):
      real time           0.05 seconds
      cpu time            0.04 seconds

6          proc sort data=stage.bene nodupkey; by desynpuf_id; run;

NOTE: 0 observations with duplicate key values were deleted.
"""


def scan(text: str, *allow: str):
    return scan_log(text, [re.compile(p) for p in allow])


def rules(text: str) -> list[tuple[str, str]]:
    return [(f.status, f.rule) for f in scan(text).findings]


def test_clean_log_passes():
    result = scan(CLEAN_LOG)
    assert result.findings == ()
    assert result.passed


@pytest.mark.parametrize(
    ("message", "rule"),
    [
        ("ERROR: File RAW.BENEX.DATA does not exist.", "error"),
        ("ERROR 180-322: Statement is not valid or it is used out of proper order.", "error"),
        (
            "WARNING: Multiple lengths were specified for the variable SP_STATE_CODE by input "
            "data set(s). This can cause truncation of data.",
            "warning",
        ),
        ("WARNING 1-322: Assuming the symbol DATA was misspelled as dta.", "warning"),
        ("NOTE: Variable bene_sx is uninitialized.", "uninitialized"),
        (
            "NOTE: MERGE statement has more than one data set with repeats of BY values.",
            "many_to_many_merge",
        ),
        ("NOTE: Invalid data for BENE_BIRTH_DT in line 14 13-20.", "invalid_data"),
        ("NOTE: Invalid argument to function INPUT at line 9 column 12.", "invalid_data"),
        (
            "NOTE: Character values have been converted to numeric values at the places "
            "given by: (Line):(Column).",
            "type_conversion",
        ),
        (
            "NOTE: Numeric values have been converted to character values at the places "
            "given by: (Line):(Column).",
            "type_conversion",
        ),
        ("NOTE: Division by zero detected at line 31 column 18.", "division_by_zero"),
    ],
)
def test_blocking_messages(message, rule):
    result = scan(CLEAN_LOG + message + "\n")
    assert [(f.status, f.rule) for f in result.findings] == [("BLOCK", rule)]
    assert not result.passed


def test_missing_values_note_warns_without_blocking():
    log = (
        "NOTE: Missing values were generated as a result of performing an operation on "
        "missing values.\n"
        "      Each place is given by: (Number of times) at (Line):(Column).\n"
        "      3 at 25:10\n"
    )
    result = scan(log + log)
    assert [(f.status, f.rule) for f in result.findings] == [("WARN", "missing_generated")] * 2
    assert result.passed
    assert result.counts()["WARN"] == {"missing_generated": 2}


def test_wording_wrapped_onto_a_continuation_line_still_matches():
    log = (
        "NOTE: Character values have been converted to numeric\n"
        "      values at the places given by: (Line):(Column).\n"
        "      12:15\n"
    )
    assert rules(log) == [("BLOCK", "type_conversion")]


def test_specific_rule_wins_over_generic_warning():
    assert rules("WARNING: Division by zero in the WHERE clause.\n") == [
        ("BLOCK", "division_by_zero")
    ]


def test_message_text_and_line_number_are_reported():
    log = "1    data a;\n\nNOTE: Variable x is uninitialized.\nNOTE: Fine.\n"
    (finding,) = scan(log).findings
    assert (finding.line, finding.text) == (3, "NOTE: Variable x is uninitialized.")


def test_messages_groups_continuation_lines():
    log = "NOTE: first\n      more\n2    data b;\n      not part of a message\nERROR: second\n"
    assert list(messages(log)) == [(1, "NOTE: first more"), (5, "ERROR: second")]


def test_keywords_in_echoed_source_are_ignored():
    log = (
        "10   %put ERROR: this is source, not a message;\n"
        "11   /* Division by zero is checked elsewhere */\n"
        "       ERROR: indented text is not a message either\n"
    )
    assert scan(log).findings == ()


def test_put_statement_output_counts_as_a_real_error():
    assert rules("10   %put ERROR: row counts differ;\nERROR: row counts differ\n") == [
        ("BLOCK", "error")
    ]


# ---- allowlist -------------------------------------------------------------

REGISTRY = (
    "WARNING: Unable to copy SASUSER registry to WORK registry. Because of this, you will "
    "not see registry customizations during this session.\n"
)


def test_allowlisted_warning_does_not_block_but_is_still_reported():
    result = scan(REGISTRY, r"Unable to copy SASUSER registry")
    assert [(f.status, f.rule) for f in result.findings] == [("ALLOW", "warning")]
    assert result.passed
    assert result.counts() == {"BLOCK": {}, "WARN": {}, "ALLOW": {"warning": 1}}


def test_allowlist_only_approves_matching_messages():
    result = scan(REGISTRY + "WARNING: Something else.\n", r"Unable to copy SASUSER registry")
    assert [f.status for f in result.findings] == ["ALLOW", "BLOCK"]


def test_notes_can_be_allowlisted():
    result = scan("NOTE: Variable tmp is uninitialized.\n", r"Variable tmp is uninitialized")
    assert result.passed


def test_errors_can_never_be_allowlisted():
    result = scan("ERROR: File RAW.X.DATA does not exist.\n", r".*")
    assert [(f.status, f.rule) for f in result.findings] == [("BLOCK", "error")]


def test_load_allowlist(tmp_path):
    path = tmp_path / "allow.txt"
    path.write_text(
        "# header comment\n\n"
        "# ODA sessions cannot write the registry; harmless\n"
        "Unable to copy SASUSER registry\n"
        "\n"
        "# two entries may share one comment block\n"
        "first pattern\n"
        "second pattern\n"
    )
    assert [p.pattern for p in load_allowlist(path)] == [
        "Unable to copy SASUSER registry",
        "first pattern",
        "second pattern",
    ]


def test_missing_allowlist_file_means_no_entries(tmp_path):
    assert load_allowlist(tmp_path / "absent.txt") == []


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("Unable to copy\n", "allow.txt:1: entry needs a comment"),
        ("# why\n\nUnable to copy\n", "allow.txt:3: entry needs a comment"),
        ("# why\n(unclosed\n", "allow.txt:2: invalid regex"),
    ],
)
def test_bad_allowlist_is_rejected(tmp_path, content, message):
    path = tmp_path / "allow.txt"
    path.write_text(content)
    with pytest.raises(LogGateError, match=message):
        load_allowlist(path)


def test_committed_allowlist_is_valid():
    repo = Path(__file__).resolve().parents[1]
    assert load_allowlist(repo / "config" / "log_allowlist.txt") == []


# ---- report and CLI --------------------------------------------------------


def test_report_lists_findings_and_verdict():
    log = "NOTE: Variable x is uninitialized.\n" + REGISTRY
    report = format_report(scan(log, r"SASUSER registry"), source="run.txt")
    assert report.splitlines() == [
        "BLOCK  run.txt:1  uninitialized  NOTE: Variable x is uninitialized.",
        "ALLOW  run.txt:2  warning  " + REGISTRY.strip(),
        "log gate FAILED for run.txt: 1 blocking, 0 warning(s), 1 allowlisted",
    ]


@pytest.fixture
def project(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "log_allowlist.txt").write_text("# harmless on ODA\nSASUSER registry\n")
    (tmp_path / "good.txt").write_text(CLEAN_LOG + REGISTRY)
    (tmp_path / "bad.txt").write_text(CLEAN_LOG + "ERROR: File RAW.X.DATA does not exist.\n")
    return tmp_path


def run_gate(root: Path, *names: str) -> int:
    return cli._gate(argparse.Namespace(logs=[root / n for n in names]), root=root)


def test_cli_gate_passes_clean_log(project, capsys):
    assert run_gate(project, "good.txt") == cli.EXIT_OK
    assert "log gate passed for good.txt: 0 blocking" in capsys.readouterr().out


def test_cli_gate_fails_with_exit_code_3_and_scans_every_file(project, capsys):
    assert run_gate(project, "bad.txt", "good.txt") == cli.EXIT_LOG_GATE == 3
    out = capsys.readouterr().out
    assert "BLOCK  bad.txt:" in out and "log gate passed for good.txt" in out


def test_cli_gate_reports_unreadable_file(project, capsys):
    assert run_gate(project, "absent.txt") == cli.EXIT_ERROR
    assert "cannot read" in capsys.readouterr().err


def test_cli_gate_reports_bad_allowlist(project, capsys):
    (project / "config" / "log_allowlist.txt").write_text("no comment above\n")
    assert run_gate(project, "good.txt") == cli.EXIT_ERROR
    assert "entry needs a comment" in capsys.readouterr().err


def test_cli_parses_gate_command():
    args = cli.build_parser().parse_args(["gate", "a.log", "b.log"])
    assert args.logs == [Path("a.log"), Path("b.log")]


# ---- SAS Studio format: leading space and HTML download ------------------------

STUDIO_TEXT = (
    " 69         data work.test2;\n"
    " 70           y = z + 1;\n"
    " 71         run;\n"
    " \n"
    " NOTE: Variable z is uninitialized.\n"
    " NOTE: Missing values were generated as a result of performing an operation on "
    "missing values.\n"
    "       Each place is given by: (Number of times) at (Line):(Column).\n"
    "       1 at 70:9\n"
    " NOTE: The data set WORK.TEST2 has 1 observations and 2 variables.\n"
    " 72         \n"
)


def test_messages_with_sas_studio_leading_space_are_found():
    assert rules(STUDIO_TEXT) == [("BLOCK", "uninitialized"), ("WARN", "missing_generated")]


def test_source_line_right_after_a_message_does_not_join_it():
    log = " NOTE: Variable z is uninitialized.\n 72         data next; set a; run;\n"
    assert list(messages(log)) == [(1, "NOTE: Variable z is uninitialized.")]


def test_real_sas_studio_html_log_passes():
    text = to_text(REAL_HTML_LOG.read_text(encoding="utf-8"))
    assert " NOTE: The data set WORK.TEST has 1 observations and 1 variables." in text.splitlines()
    assert "<div" not in text
    notes = [m for _, m in messages(text)]
    assert len(notes) == 2 and notes[1].startswith("NOTE: DATA statement used")
    result = scan(REAL_HTML_LOG.read_text(encoding="utf-8"))
    assert result.findings == () and result.passed


def test_html_log_with_a_problem_is_blocked():
    """The real log with one synthetic NOTE line added in SAS Studio's own markup."""
    html_log = REAL_HTML_LOG.read_text(encoding="utf-8")
    marker = '<div class="sasNote" id="sasLogNote2_'
    assert marker in html_log
    planted = '<div class="sasNote"> NOTE: Variable z is uninitialized.</div>'
    result = scan(html_log.replace(marker, planted + marker, 1))
    assert [(f.status, f.rule) for f in result.findings] == [("BLOCK", "uninitialized")]


def test_html_entities_and_inline_tags_are_decoded():
    html_log = (
        "<!DOCTYPE HTML><html><body><pre>"
        '<div class="sasSource"> 1    data a; if x &lt; 1 &amp; y &gt; 2; run;</div>'
        '<div class="sasWarning"> WARNING: Variable <b>A&amp;B</b> not found.</div>'
        "</pre></body></html>"
    )
    assert to_text(html_log).splitlines() == [
        " 1    data a; if x < 1 & y > 2; run;",
        " WARNING: Variable A&B not found.",
    ]
    assert rules(html_log) == [("BLOCK", "warning")]


def test_html_without_log_lines_is_rejected():
    with pytest.raises(LogGateError, match="no log lines"):
        to_text("<html><body><p>Session expired</p></body></html>")


def test_plain_text_is_left_alone():
    assert to_text(CLEAN_LOG) == CLEAN_LOG


def test_cli_gate_reads_html_log_and_reports_unusable_html(project, capsys):
    (project / "studio.html").write_bytes(REAL_HTML_LOG.read_bytes())
    assert run_gate(project, "studio.html") == cli.EXIT_OK
    assert "log gate passed for studio.html: 0 blocking" in capsys.readouterr().out

    (project / "other.html").write_text("<html><body>Session expired</body></html>")
    assert run_gate(project, "other.html") == cli.EXIT_ERROR
    assert "no log lines" in capsys.readouterr().err


# --- real logs with problems, and lines SAS wrapped with no indent ---


def test_real_sas_studio_log_with_uninitialized_variable_is_blocked():
    result = scan_log((LOGS / "sas_studio_uninitialized.html").read_text(encoding="utf-8"))
    assert [(f.status, f.rule) for f in result.findings] == [
        ("BLOCK", "uninitialized"),
        ("WARN", "missing_generated"),
    ]
    assert result.blocking[0].text == "NOTE: Variable z is uninitialized."


def test_real_saspy_log_with_errors_is_blocked():
    result = scan_log((LOGS / "saspy_errors.txt").read_text(encoding="utf-8"))
    assert result.counts() == {
        "BLOCK": {"division_by_zero": 1, "error": 2, "invalid_data": 2, "warning": 1},
        "WARN": {"missing_generated": 1},
        "ALLOW": {},
    }
    assert "ERROR: File WORK.NO_SUCH_TABLE.DATA does not exist." in [
        f.text for f in result.blocking
    ]


def test_data_dump_after_a_real_message_does_not_join_it():
    texts = [t for _, t in messages((LOGS / "saspy_errors.txt").read_text(encoding="utf-8"))]
    assert "NOTE: Invalid data for dgns_cd in line 30 4-8." in texts
    assert "NOTE: Division by zero detected at line 39 column 20." in texts


def test_real_note_wrapped_with_no_indent_is_joined():
    text = to_text((LOGS / "sas_studio_wrapped_note.html").read_text(encoding="utf-8"))
    wrapped = [t for _, t in messages(text) if "parameter catalog" in t]
    assert len(wrapped) == 1
    assert wrapped[0].endswith("will be saved to WORK.PARMS.PARMS.SLIST.")


def test_allowlist_can_match_the_tail_of_a_wrapped_message():
    log = (LOGS / "sas_studio_wrapped_note.html").read_text(encoding="utf-8")
    log = log.replace("NOTE: Unable to open", "WARNING: Unable to open")
    assert not scan_log(log).passed
    assert scan_log(log, [re.compile(r"saved to WORK\.PARMS\.PARMS\.SLIST\.$")]).passed


def test_wrapped_line_joins_only_after_a_trailing_space():
    joined = "NOTE: values will be saved to \nWORK.PARMS.\n"
    assert list(messages(joined)) == [(1, "NOTE: values will be saved to WORK.PARMS.")]
    not_joined = "NOTE: Invalid data for x in line 30 4-8.\nx=. _ERROR_=1 _N_=2\n"
    assert list(messages(not_joined)) == [(1, "NOTE: Invalid data for x in line 30 4-8.")]


def test_source_line_after_a_trailing_space_does_not_join():
    log = " NOTE: Libref RAW was successfully assigned as follows: \n 72         data a; run;\n"
    assert list(messages(log)) == [(1, "NOTE: Libref RAW was successfully assigned as follows:")]
