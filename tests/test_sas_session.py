"""SasRunner tests. A stand-in session object is used; nothing connects to SAS."""

import pandas as pd
import pytest

from pipeline.sas_session import SasConnectionError, SasError, SasRunner


class FakeSession:
    def __init__(self):
        self.vars = {}
        self.submitted = []
        self.ended = False
        self.info = {"File Size (bytes)": "120"}
        self.upload_ok = True
        self.frame = pd.DataFrame({"a": [1]})

    def symput(self, name, value):
        self.vars[name] = value

    def symget(self, name):
        return self.vars[name]

    def submit(self, code, results="text"):
        self.submitted.append(code)
        return {"LOG": f"log of {code}", "LST": ""}

    def sd2df(self, name, libref=""):
        return self.frame

    def df2sd(self, frame, table="", libref=""):
        self.sent = (table, libref, len(frame))

    def file_info(self, path, quiet=False):
        return self.info

    def upload(self, local, remote, overwrite=True):
        return {"Success": self.upload_ok, "LOG": ""}

    def download(self, local, remote, overwrite=True):
        self.downloaded = (local, remote)
        return {"Success": self.upload_ok, "LOG": ""}

    def endsas(self):
        self.ended = True


def runner_with(session):
    return SasRunner("oda", connect=lambda cfgname: session)


def test_connects_on_the_first_try_without_waiting():
    waits = []
    runner = SasRunner("oda", connect=lambda cfgname: FakeSession(), sleep=waits.append)
    assert isinstance(runner.sas, FakeSession)
    assert waits == []


def test_one_retry_after_a_failed_connection():
    attempts, waits = [], []

    def connect(cfgname):
        attempts.append(cfgname)
        if len(attempts) == 1:
            raise OSError("connection reset")
        return FakeSession()

    SasRunner("oda", connect=connect, wait_seconds=7, sleep=waits.append)
    assert attempts == ["oda", "oda"]
    assert waits == [7]


def test_two_failed_connections_raise_a_connection_error():
    def connect(cfgname):
        raise OSError("no route to host")

    with pytest.raises(SasConnectionError, match="after 2 attempts: no route to host"):
        SasRunner("oda", connect=connect, sleep=lambda seconds: None)


def test_macro_variables_are_set_as_text_and_read_back():
    session = FakeSession()
    runner = runner_with(session)
    runner.set_vars(home="/home/u00000000/synpuf", qa_max_negative_pct=1)
    assert session.vars == {"home": "/home/u00000000/synpuf", "qa_max_negative_pct": "1"}
    session.vars["rc"] = "   0 "
    assert runner.get_var("rc") == "0"


def test_submit_returns_the_log_and_keeps_it(tmp_path):
    runner = runner_with(FakeSession())
    assert runner.submit("data a; run;") == "log of data a; run;"
    program = tmp_path / "p.sas"
    program.write_text("proc print; run;")
    assert runner.run_file(program) == "log of proc print; run;"
    assert len(runner.logs) == 2


def test_table_transfer():
    session = FakeSession()
    runner = runner_with(session)
    assert runner.table("kpi_sas", "mart").equals(session.frame)
    runner.send_table(session.frame, "kpi_py")
    assert session.sent == ("kpi_py", "work", 1)
    session.frame = None
    with pytest.raises(SasError, match="could not read mart.kpi_sas"):
        runner.table("kpi_sas", "mart")


@pytest.mark.parametrize(
    ("info", "size"),
    [({"File Size (bytes)": "120"}, 120), (None, None), ({}, None)],
)
def test_remote_size(info, size):
    session = FakeSession()
    session.info = info
    assert runner_with(session).remote_size("/x/a.csv") == size


def test_download_creates_the_folder_and_reports_failure(tmp_path):
    session = FakeSession()
    runner = runner_with(session)
    target = tmp_path / "reports" / "r.pdf"
    runner.download("/x/reports/r.pdf", target)
    assert target.parent.is_dir()
    assert session.downloaded == (str(target), "/x/reports/r.pdf")
    session.upload_ok = False
    with pytest.raises(SasError, match="download of r.pdf failed"):
        runner.download("/x/reports/r.pdf", target)


def test_failed_upload_is_an_error(tmp_path):
    session = FakeSession()
    runner = runner_with(session)
    runner.upload(tmp_path / "a.csv", "/x/a.csv")
    session.upload_ok = False
    with pytest.raises(SasError, match="upload of a.csv failed"):
        runner.upload(tmp_path / "a.csv", "/x/a.csv")


def test_close_ends_the_session():
    session = FakeSession()
    runner_with(session).close()
    assert session.ended
