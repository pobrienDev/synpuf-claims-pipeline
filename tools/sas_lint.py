"""Static checks for SAS programs (plan section 5.8).

Usage: python tools/sas_lint.py sas/ [more files or folders]

Rules
  H001  every .sas file starts with a header comment holding "Program:" and "Purpose:"
  P001  no hard-coded /home/u... paths outside 00_setup.sas and local_defaults.sas
  M001  every %macro has a matching %mend
  S001  every PROC SQL is closed with QUIT
  D001  no DATA step writes to RAW unless it reads an external file with INFILE

The checks work on statements split at semicolons with block comments removed.
They are deliberately simple: a semicolon inside a quoted string can confuse them.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

HOME_PATH_EXEMPT = {"00_setup.sas", "local_defaults.sas"}

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_HOME_PATH = re.compile(r"/home/u\d+")
_STEP_START = re.compile(r"(proc|data)\s")
_RAW_TARGET = re.compile(r"\braw\.\w+")


@dataclass(frozen=True)
class Finding:
    path: Path
    line: int
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.code} {self.message}"


def _blank_comments(text: str) -> str:
    """Replace block comments with spaces, keeping newlines so line numbers hold."""
    return _BLOCK_COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), text)


def _statements(code: str) -> Iterator[tuple[int, str]]:
    """Yield (line number, lower-cased single-spaced statement) for each statement."""
    pos = 0
    for raw in code.split(";"):
        stripped = raw.strip()
        if stripped:
            offset = pos + len(raw) - len(raw.lstrip())
            yield code.count("\n", 0, offset) + 1, " ".join(stripped.lower().split())
        pos += len(raw) + 1


def _check_header(path: Path, text: str) -> Iterator[Finding]:
    match = _BLOCK_COMMENT.match(text.lstrip())
    header = match.group().lower() if match else ""
    if "program:" not in header or "purpose:" not in header:
        yield Finding(path, 1, "H001", "missing header comment with Program: and Purpose:")


def _check_home_paths(path: Path, text: str) -> Iterator[Finding]:
    if path.name in HOME_PATH_EXEMPT:
        return
    for number, line in enumerate(text.splitlines(), start=1):
        if _HOME_PATH.search(line):
            yield Finding(path, number, "P001", "hard-coded /home/u path; use a macro variable")


def _check_macros(path: Path, statements: list[tuple[int, str]]) -> Iterator[Finding]:
    # A macro call needs no semicolon, so %mend can follow one inside the same
    # "statement". Look for the keywords anywhere in it, not only at its start.
    open_lines: list[int] = []
    for line, stmt in statements:
        for keyword in re.findall(r"%macro(?=\s)|%mend\b", stmt):
            if keyword == "%macro":
                open_lines.append(line)
            elif open_lines:
                open_lines.pop()
            else:
                yield Finding(path, line, "M001", "%mend without a matching %macro")
    for line in open_lines:
        yield Finding(path, line, "M001", "%macro without a matching %mend")


def _check_proc_sql(path: Path, statements: list[tuple[int, str]]) -> Iterator[Finding]:
    open_line: int | None = None
    for line, stmt in statements:
        ends_step = bool(_STEP_START.match(stmt)) or bool(re.match(r"%mend\b", stmt))
        if open_line is not None and ends_step:
            yield Finding(path, open_line, "S001", "PROC SQL without QUIT")
            open_line = None
        if re.match(r"proc\s+sql\b", stmt):
            open_line = line
        elif stmt == "quit":
            open_line = None
    if open_line is not None:
        yield Finding(path, open_line, "S001", "PROC SQL without QUIT")


def _check_raw_writes(path: Path, statements: list[tuple[int, str]]) -> Iterator[Finding]:
    for index, (line, stmt) in enumerate(statements):
        if not re.match(r"data\s", stmt) or not _RAW_TARGET.search(stmt):
            continue
        reads_external_file = False
        for _, later in statements[index + 1 :]:
            if later == "run" or _STEP_START.match(later):
                break
            if re.match(r"infile\s", later):
                reads_external_file = True
                break
        if not reads_external_file:
            yield Finding(path, line, "D001", "DATA step writes to RAW without reading INFILE")


def lint_text(path: Path, text: str) -> list[Finding]:
    statements = list(_statements(_blank_comments(text)))
    findings = [
        *_check_header(path, text),
        *_check_home_paths(path, text),
        *_check_macros(path, statements),
        *_check_proc_sql(path, statements),
        *_check_raw_writes(path, statements),
    ]
    return sorted(findings, key=lambda f: (f.line, f.code))


def sas_files(targets: Iterable[str | Path]) -> list[Path]:
    files: list[Path] = []
    for target in map(Path, targets):
        files.extend(sorted(target.rglob("*.sas")) if target.is_dir() else [target])
    return files


def main(argv: list[str] | None = None) -> int:
    targets = sys.argv[1:] if argv is None else argv
    if not targets:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 64
    files = sas_files(targets)
    findings = [f for path in files for f in lint_text(path, path.read_text(encoding="utf-8"))]
    for finding in findings:
        print(finding)
    print(f"sas_lint: {len(files)} file(s) checked, {len(findings)} problem(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
