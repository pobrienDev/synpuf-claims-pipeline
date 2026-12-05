"""Write runs/<run_id>/manifest.json with timings, row counts and status.

The manifest is the audit record of a run. It is written whether the run succeeds or
fails (plan ADR-10). The runs/ folder is gitignored: SAS logs saved next to the manifest
contain the real ODA path.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def new_run_id(now: datetime | None = None) -> str:
    return (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")


class Manifest:
    def __init__(self, run_id: str, command: str) -> None:
        self.data: dict[str, Any] = {
            "run_id": run_id,
            "command": command,
            "started": datetime.now(UTC).isoformat(timespec="seconds"),
            "status": "running",
            "exit_code": None,
            "steps": [],
        }

    @contextmanager
    def step(self, name: str) -> Iterator[dict[str, Any]]:
        """Record one step. The body may add details to the yielded dict."""
        record: dict[str, Any] = {"name": name, "status": "running"}
        self.data["steps"].append(record)
        start = time.monotonic()
        try:
            yield record
        except BaseException:
            record["status"] = "failed"
            raise
        else:
            record["status"] = "ok"
        finally:
            record["seconds"] = round(time.monotonic() - start, 2)

    def finish(self, exit_code: int, error: str | None = None) -> None:
        self.data["exit_code"] = exit_code
        self.data["status"] = "ok" if exit_code == 0 else "failed"
        self.data["finished"] = datetime.now(UTC).isoformat(timespec="seconds")
        if error:
            self.data["error"] = error

    def write(self, run_dir: Path) -> Path:
        run_dir.mkdir(parents=True, exist_ok=True)
        path = run_dir / "manifest.json"
        path.write_text(json.dumps(self.data, indent=2, default=str) + "\n", encoding="utf-8")
        return path
