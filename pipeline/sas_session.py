"""saspy wrapper: connect (one retry), set macro variables, submit programs.

Everything the pipeline needs from SAS goes through SasRunner, so the orchestration
can be tested with a stand-in that never opens a connection.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd

FILE_SIZE_KEY = "File Size (bytes)"


class SasConnectionError(RuntimeError):
    """No SAS session could be opened."""


class SasError(RuntimeError):
    """SAS refused an upload or a table transfer."""


def _saspy_session(cfgname: str) -> Any:
    import saspy  # imported here so tests and CI never need a SAS connection

    return saspy.SASsession(cfgname=cfgname)


class SasRunner:
    """One SAS session. Connecting is tried twice (plan ADR-10: one retry on connect only)."""

    def __init__(
        self,
        cfgname: str,
        *,
        connect: Callable[[str], Any] = _saspy_session,
        retries: int = 1,
        wait_seconds: float = 5.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.logs: list[str] = []
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            if attempt:
                sleep(wait_seconds)
            try:
                self.sas = connect(cfgname)
                return
            except Exception as exc:  # saspy raises several unrelated exception types
                last_error = exc
        raise SasConnectionError(
            f"could not connect to SAS with profile '{cfgname}' after {retries + 1} attempts: "
            f"{last_error}"
        ) from last_error

    def set_vars(self, **values: object) -> None:
        """Set global macro variables (plan ADR-06: config is pushed into SAS)."""
        for name, value in values.items():
            self.sas.symput(name, str(value))

    def get_var(self, name: str) -> str:
        return str(self.sas.symget(name)).strip()

    def submit(self, code: str) -> str:
        """Run SAS code and return its log."""
        log = self.sas.submit(code, results="text")["LOG"]
        self.logs.append(log)
        return log

    def run_file(self, path: Path) -> str:
        return self.submit(path.read_text(encoding="utf-8"))

    def table(self, name: str, lib: str) -> pd.DataFrame:
        frame = self.sas.sd2df(name, libref=lib)
        if frame is None:
            raise SasError(f"could not read {lib}.{name} from SAS")
        return frame

    def send_table(self, frame: pd.DataFrame, name: str, lib: str = "work") -> None:
        self.sas.df2sd(frame, table=name, libref=lib)

    def remote_size(self, remote: str) -> int | None:
        """Size in bytes of a file on the SAS server, or None when it does not exist."""
        info = self.sas.file_info(remote, quiet=True)
        if not info or FILE_SIZE_KEY not in info:
            return None
        return int(info[FILE_SIZE_KEY])

    def upload(self, local: Path, remote: str) -> None:
        result = self.sas.upload(str(local), remote, overwrite=True)
        if not result.get("Success"):
            raise SasError(f"upload of {local.name} failed")

    def download(self, remote: str, local: Path) -> None:
        local.parent.mkdir(parents=True, exist_ok=True)
        result = self.sas.download(str(local), remote, overwrite=True)
        if not result.get("Success"):
            raise SasError(f"download of {local.name} failed")

    def close(self) -> None:
        self.sas.endsas()
