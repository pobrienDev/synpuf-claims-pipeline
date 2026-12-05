"""Download the in-scope CMS DE-SynPUF zips, verify their SHA-256 checksums, extract the CSVs.

Each zip is checked against a checksum pinned in config/checksums.json. CMS does not
publish checksums, so the pins are recorded once with `ingest --pin` and committed;
after that any change in what CMS serves fails the run.

Outputs, all under the gitignored data directory:
    zips/<name>.zip     the downloads
    raw/<member>.csv    the extracted files
    manifest.json       url, checksums, sizes and row counts for each file

Uploading the CSVs to ODA is added with the saspy session in plan Phase 5.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import ssl
import urllib.request
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import certifi

USER_AGENT = "synpuf-claims-pipeline"
TIMEOUT_SECONDS = 60
CHUNK_BYTES = 1024 * 1024
MAX_CSV_BYTES = 4 * 1024**3

Fetch = Callable[[str, Path], None]


class IngestError(RuntimeError):
    """A download, checksum or archive problem that must stop the run."""


@dataclass(frozen=True)
class SourceFile:
    name: str
    url: str
    member: str


def source_files(cfg: Mapping[str, Any]) -> list[SourceFile]:
    """Read dataset.files from the config."""
    entries = cfg.get("dataset", {}).get("files") or []
    if not entries:
        raise IngestError("config has no dataset.files")
    try:
        files = [SourceFile(e["name"], e["url"], e["member"]) for e in entries]
    except (KeyError, TypeError) as exc:
        raise IngestError("each dataset.files entry needs name, url and member") from exc
    names = [f.name for f in files]
    if len(set(names)) != len(names):
        raise IngestError("dataset.files names must be unique")
    for f in files:
        if urlsplit(f.url).scheme != "https":
            raise IngestError(f"{f.name}: url must use https")
    return files


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, dest: Path) -> None:
    """Stream url to dest, leaving no partial file behind on failure."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    partial = dest.with_name(dest.name + ".part")
    # certifi's bundle: some Python installs ship without usable root certificates.
    context = ssl.create_default_context(cafile=certifi.where())
    try:
        with (
            urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS, context=context) as response,
            partial.open("wb") as out,
        ):
            shutil.copyfileobj(response, out, CHUNK_BYTES)
    except OSError as exc:  # URLError, HTTPError and timeouts are all OSError
        partial.unlink(missing_ok=True)
        raise IngestError(f"download failed for {url}: {exc}") from exc
    partial.replace(dest)


def extract(zip_path: Path, member: str, dest_dir: Path) -> Path:
    """Extract one named member. The output name is fixed, so archive paths are not trusted."""
    target = dest_dir / Path(member).name
    try:
        with zipfile.ZipFile(zip_path) as archive:
            try:
                info = archive.getinfo(member)
            except KeyError:
                found = ", ".join(archive.namelist()) or "nothing"
                raise IngestError(
                    f"{zip_path.name}: expected {member}, archive holds {found}"
                ) from None
            if info.file_size > MAX_CSV_BYTES:
                raise IngestError(f"{zip_path.name}: {member} is larger than the size limit")
            with archive.open(info) as source, target.open("wb") as out:
                shutil.copyfileobj(source, out, CHUNK_BYTES)
    except zipfile.BadZipFile as exc:
        raise IngestError(f"{zip_path.name}: not a valid zip file") from exc
    return target


def count_rows(csv_path: Path) -> int:
    """Data rows, not counting the header line."""
    with csv_path.open("rb") as handle:
        return max(sum(1 for _ in handle) - 1, 0)


def load_pins(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_pins(path: Path, pins: Mapping[str, str]) -> None:
    path.write_text(json.dumps(dict(sorted(pins.items())), indent=2) + "\n", encoding="utf-8")


def ingest(
    files: Sequence[SourceFile],
    data_dir: Path,
    pins: Mapping[str, str],
    *,
    pin: bool = False,
    force: bool = False,
    fetch: Fetch = download,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Download, verify and extract every file.

    Returns (manifest, pins). With pin=True every zip is downloaded fresh and its
    checksum recorded; otherwise a missing or different pin raises IngestError.
    """
    missing = [f.name for f in files if f.name not in pins]
    if missing and not pin:
        raise IngestError(
            f"no pinned checksum for {', '.join(missing)}; run `ingest --pin` once to record them"
        )

    zip_dir, raw_dir = data_dir / "zips", data_dir / "raw"
    zip_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    new_pins = dict(pins)
    records = []
    for spec in files:
        zip_path = zip_dir / f"{spec.name}.zip"
        expected = pins.get(spec.name)
        reuse = (
            not pin and not force and zip_path.exists() and sha256_file(zip_path) == expected
        )
        if not reuse:
            fetch(spec.url, zip_path)
        actual = sha256_file(zip_path)
        if pin:
            new_pins[spec.name] = actual
        elif actual != expected:
            zip_path.unlink()
            raise IngestError(
                f"{spec.name}: checksum mismatch (expected {expected}, got {actual}); "
                "the download was deleted"
            )

        csv_path = extract(zip_path, spec.member, raw_dir)
        records.append(
            {
                "name": spec.name,
                "url": spec.url,
                "downloaded": not reuse,
                "zip_sha256": actual,
                "zip_bytes": zip_path.stat().st_size,
                "csv": csv_path.name,
                "csv_sha256": sha256_file(csv_path),
                "csv_bytes": csv_path.stat().st_size,
                "rows": count_rows(csv_path),
            }
        )

    manifest = {
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "files": records,
    }
    (data_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest, new_pins
