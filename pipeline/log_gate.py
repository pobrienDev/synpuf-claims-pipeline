"""Scan a SAS log for problems and decide whether the run may continue (plan section 5.5).

SAS reports many real problems as NOTEs rather than ERRORs, so the gate looks at every
ERROR, WARNING and NOTE message. A message is its first line plus any indented
continuation lines, joined, so wording that SAS wraps onto a second line still matches.
SAS also wraps a very long line at the line size with no indent; such a line is joined
when the line before it ends in a space. Echoed source code is ignored: only messages
are checked.

Two log formats are read: plain text, and the HTML file SAS Studio offers as its log
download. SAS Studio puts one space in front of every log line, so a single leading
space is allowed before a message.

Harmless messages can be approved in config/log_allowlist.txt (one regex per line, each
with a comment above it saying why). ERRORs can never be allowlisted.
"""

from __future__ import annotations

import html
import re
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

BLOCK = "block"
WARN = "warn"

_MESSAGE_START = re.compile(r"^ ?(ERROR|WARNING|NOTE)(?: \d+-\d+)?:")
_SOURCE_LINE = re.compile(r"^ ?\d+(\s|$)")
_HTML_START = re.compile(r"^\s*<(!doctype html|html)\b", re.IGNORECASE)
_HTML_LINE = re.compile(r"<div\b[^>]*>(.*?)</div>", re.DOTALL | re.IGNORECASE)
_HTML_TAG = re.compile(r"<[^>]+>")


class LogGateError(ValueError):
    """The allowlist file itself is wrong."""


@dataclass(frozen=True)
class Rule:
    name: str
    pattern: re.Pattern[str]
    action: str
    why: str
    allowlistable: bool = True


def _rule(name: str, regex: str, action: str, why: str, *, allowlistable: bool = True) -> Rule:
    return Rule(name, re.compile(regex, re.IGNORECASE), action, why, allowlistable)


# Checked in order; the first rule that matches a message wins, so the specific
# patterns come before the catch-all WARNING rule.
RULES: tuple[Rule, ...] = (
    _rule("error", r"^ERROR(?: \d+-\d+)?:", BLOCK, "step failed", allowlistable=False),
    _rule(
        "uninitialized",
        r"is uninitialized",
        BLOCK,
        "typo in a variable name; the column is silently all missing",
    ),
    _rule(
        "many_to_many_merge",
        r"MERGE statement has more than one data set with repeats of BY values",
        BLOCK,
        "many-to-many merge; row counts are wrong",
    ),
    _rule(
        "invalid_data",
        r"Invalid data for|Invalid argument",
        BLOCK,
        "bad input values became missing",
    ),
    _rule(
        "type_conversion",
        r"converted to (numeric|character) values",
        BLOCK,
        "implicit type conversion",
    ),
    _rule("division_by_zero", r"Division by zero", BLOCK, "rate calculation bug"),
    _rule(
        "missing_generated",
        r"Missing values were generated",
        WARN,
        "arithmetic on missing values",
    ),
    _rule(
        "warning",
        r"^WARNING(?: \d+-\d+)?:",
        BLOCK,
        "often truncation, missing variables or bad options",
    ),
)


@dataclass(frozen=True)
class Finding:
    line: int
    rule: str
    action: str
    text: str
    allowlisted: bool = False

    @property
    def status(self) -> str:
        if self.allowlisted:
            return "ALLOW"
        return "BLOCK" if self.action == BLOCK else "WARN"


@dataclass(frozen=True)
class GateResult:
    findings: tuple[Finding, ...]

    @property
    def blocking(self) -> list[Finding]:
        return [f for f in self.findings if f.status == "BLOCK"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.status == "WARN"]

    @property
    def allowed(self) -> list[Finding]:
        return [f for f in self.findings if f.status == "ALLOW"]

    @property
    def passed(self) -> bool:
        return not self.blocking

    def counts(self) -> dict[str, dict[str, int]]:
        """Findings per status and rule, for the run manifest."""
        tally: dict[str, Counter[str]] = {"BLOCK": Counter(), "WARN": Counter(), "ALLOW": Counter()}
        for finding in self.findings:
            tally[finding.status][finding.rule] += 1
        return {status: dict(sorted(rules.items())) for status, rules in tally.items()}


def to_text(log: str) -> str:
    """Return the log as plain text. A SAS Studio HTML log has one <div> per log line."""
    if not _HTML_START.match(log):
        return log
    lines = _HTML_LINE.findall(log)
    if not lines:
        raise LogGateError("HTML log has no log lines; expected SAS Studio's log download")
    return "\n".join(html.unescape(_HTML_TAG.sub("", line)) for line in lines)


def messages(log_text: str) -> Iterator[tuple[int, str]]:
    """Yield (line number, single-spaced text) for each ERROR, WARNING or NOTE message.

    A continuation line starts with at least two spaces. A line with less indent joins
    only when the line before it ends in a space, which is how SAS leaves a line it
    wrapped at the line size. Echoed source lines start with a line number after at most
    one space, so they never join a message.
    """
    start = 0
    parts: list[str] = []
    wrapped = False
    for number, line in enumerate(log_text.splitlines(), start=1):
        indented = line[:2].isspace() or line[:1] == "\t"
        if _MESSAGE_START.match(line):
            if parts:
                yield start, " ".join(parts)
            start, parts = number, [line.strip()]
        elif parts and line.strip() and (indented or (wrapped and not _SOURCE_LINE.match(line))):
            parts.append(line.strip())
        elif parts:
            yield start, " ".join(parts)
            parts = []
        wrapped = line.endswith(" ") and bool(line.strip())
    if parts:
        yield start, " ".join(parts)


def load_allowlist(path: Path) -> list[re.Pattern[str]]:
    """Read allowlist regexes. Every entry must have a comment directly above it."""
    patterns: list[re.Pattern[str]] = []
    if not path.exists():
        return patterns
    has_comment = False
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line:
            has_comment = False
        elif line.startswith("#"):
            has_comment = True
        else:
            if not has_comment:
                raise LogGateError(
                    f"{path.name}:{number}: entry needs a comment above it explaining why"
                )
            try:
                patterns.append(re.compile(line))
            except re.error as exc:
                raise LogGateError(f"{path.name}:{number}: invalid regex ({exc})") from exc
    return patterns


def scan_log(log_text: str, allowlist: Sequence[re.Pattern[str]] = ()) -> GateResult:
    findings = []
    for line, text in messages(to_text(log_text)):
        rule = next((r for r in RULES if r.pattern.search(text)), None)
        if rule is None:
            continue
        allowlisted = rule.allowlistable and any(p.search(text) for p in allowlist)
        findings.append(Finding(line, rule.name, rule.action, text, allowlisted))
    return GateResult(tuple(findings))


def format_report(result: GateResult, source: str = "log") -> str:
    lines = [
        f"{f.status:<5}  {source}:{f.line}  {f.rule}  {f.text[:200]}" for f in result.findings
    ]
    verdict = "passed" if result.passed else "FAILED"
    lines.append(
        f"log gate {verdict} for {source}: {len(result.blocking)} blocking, "
        f"{len(result.warnings)} warning(s), {len(result.allowed)} allowlisted"
    )
    return "\n".join(lines)
