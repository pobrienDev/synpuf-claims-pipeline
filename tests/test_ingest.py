"""Ingest tests. Nothing here touches the network: downloads are replaced by a fake."""

import argparse
import json
import zipfile
from pathlib import Path

import pytest

from pipeline import cli
from pipeline.config import load_config
from pipeline.ingest import (
    IngestError,
    SourceFile,
    count_rows,
    extract,
    ingest,
    load_pins,
    save_pins,
    sha256_file,
    source_files,
)

CSV = b"DESYNPUF_ID,YEAR\nA1,2008\nA2,2008\nA3,2008\n"
SPEC = SourceFile("bene_2008", "https://example.test/bene.zip", "Bene_Sample_1.csv")


def make_zip(path: Path, members: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for name, payload in members.items():
            archive.writestr(name, payload)


class FakeFetch:
    """Stands in for download(): writes a zip built from `members` and records calls."""

    def __init__(self, members: dict[str, bytes] | None = None):
        self.members = {SPEC.member: CSV} if members is None else members
        self.calls: list[str] = []

    def __call__(self, url: str, dest: Path) -> None:
        self.calls.append(url)
        make_zip(dest, self.members)


@pytest.fixture
def pinned(tmp_path):
    """A data dir that has been through one --pin run."""
    _, pins = ingest([SPEC], tmp_path, {}, pin=True, fetch=FakeFetch())
    return tmp_path, pins


def test_pin_run_records_checksum_and_manifest(tmp_path):
    fetch = FakeFetch()
    manifest, pins = ingest([SPEC], tmp_path, {}, pin=True, fetch=fetch)

    zip_path = tmp_path / "zips" / "bene_2008.zip"
    csv_path = tmp_path / "raw" / "Bene_Sample_1.csv"
    assert fetch.calls == [SPEC.url]
    assert csv_path.read_bytes() == CSV
    assert pins == {"bene_2008": sha256_file(zip_path)}

    (record,) = manifest["files"]
    assert record == {
        "name": "bene_2008",
        "url": SPEC.url,
        "downloaded": True,
        "zip_sha256": sha256_file(zip_path),
        "zip_bytes": zip_path.stat().st_size,
        "csv": "Bene_Sample_1.csv",
        "csv_sha256": sha256_file(csv_path),
        "csv_bytes": len(CSV),
        "rows": 3,
    }
    assert json.loads((tmp_path / "manifest.json").read_text()) == manifest


def test_unpinned_file_is_refused_without_pin_flag(tmp_path):
    fetch = FakeFetch()
    with pytest.raises(IngestError, match="no pinned checksum for bene_2008"):
        ingest([SPEC], tmp_path, {}, fetch=fetch)
    assert fetch.calls == []


def test_valid_existing_zip_is_reused(pinned):
    data_dir, pins = pinned
    fetch = FakeFetch()
    manifest, _ = ingest([SPEC], data_dir, pins, fetch=fetch)
    assert fetch.calls == []
    assert manifest["files"][0]["downloaded"] is False


def test_force_downloads_again(pinned):
    data_dir, pins = pinned
    fetch = FakeFetch()
    ingest([SPEC], data_dir, pins, force=True, fetch=fetch)
    assert fetch.calls == [SPEC.url]


def test_corrupted_local_zip_is_replaced(pinned):
    data_dir, pins = pinned
    (data_dir / "zips" / "bene_2008.zip").write_bytes(b"corrupted")
    fetch = FakeFetch()
    manifest, _ = ingest([SPEC], data_dir, pins, fetch=fetch)
    assert fetch.calls == [SPEC.url]
    assert manifest["files"][0]["zip_sha256"] == pins["bene_2008"]


def test_changed_upstream_content_fails_and_deletes_download(pinned):
    data_dir, pins = pinned
    changed = FakeFetch({SPEC.member: CSV + b"A4,2008\n"})
    with pytest.raises(IngestError, match="checksum mismatch"):
        ingest([SPEC], data_dir, pins, force=True, fetch=changed)
    assert not (data_dir / "zips" / "bene_2008.zip").exists()


def test_pin_run_always_downloads_fresh(pinned):
    data_dir, pins = pinned
    changed = FakeFetch({SPEC.member: CSV + b"A4,2008\n"})
    manifest, new_pins = ingest([SPEC], data_dir, pins, pin=True, fetch=changed)
    assert changed.calls == [SPEC.url]
    assert new_pins["bene_2008"] != pins["bene_2008"]
    assert manifest["files"][0]["rows"] == 4


def test_missing_member_is_reported(tmp_path):
    fetch = FakeFetch({"something_else.csv": CSV})
    with pytest.raises(IngestError, match="expected Bene_Sample_1.csv.*something_else.csv"):
        ingest([SPEC], tmp_path, {}, pin=True, fetch=fetch)


def test_extract_rejects_non_zip(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"<html>not a zip</html>")
    with pytest.raises(IngestError, match="not a valid zip"):
        extract(bad, SPEC.member, tmp_path)


def test_extract_never_writes_outside_destination(tmp_path):
    archive = tmp_path / "evil.zip"
    make_zip(archive, {"../../escaped.csv": CSV})
    dest = tmp_path / "out" / "raw"
    dest.mkdir(parents=True)
    target = extract(archive, "../../escaped.csv", dest)
    assert target == dest / "escaped.csv"
    assert not (tmp_path / "escaped.csv").exists()


@pytest.mark.parametrize(
    ("payload", "rows"), [(b"", 0), (b"H\n", 0), (b"H\n1\n2\n", 2), (b"H\n1\n2", 2)]
)
def test_count_rows(tmp_path, payload, rows):
    path = tmp_path / "f.csv"
    path.write_bytes(payload)
    assert count_rows(path) == rows


def test_pins_round_trip(tmp_path):
    path = tmp_path / "checksums.json"
    assert load_pins(path) == {}
    save_pins(path, {"b": "2", "a": "1"})
    assert load_pins(path) == {"a": "1", "b": "2"}
    assert path.read_text().index('"a"') < path.read_text().index('"b"')


@pytest.mark.parametrize(
    ("entries", "message"),
    [
        ([], "no dataset.files"),
        ([{"name": "a", "url": "https://x.test/a.zip"}], "needs name, url and member"),
        ([{"name": "a", "url": "http://x.test/a.zip", "member": "a.csv"}], "must use https"),
        (
            [
                {"name": "a", "url": "https://x.test/a.zip", "member": "a.csv"},
                {"name": "a", "url": "https://x.test/b.zip", "member": "b.csv"},
            ],
            "must be unique",
        ),
    ],
)
def test_bad_file_lists_are_rejected(entries, message):
    with pytest.raises(IngestError, match=message):
        source_files({"dataset": {"files": entries}})


def test_committed_config_lists_the_five_core_files():
    files = source_files(load_config())
    assert [f.name for f in files] == [
        "bene_2008",
        "bene_2009",
        "bene_2010",
        "inpatient",
        "outpatient",
    ]
    assert all(f.url.startswith("https://www.cms.gov/") and f.url.endswith(".zip") for f in files)
    assert all(f.member.endswith("_Sample_1.csv") for f in files)


def test_local_config_overrides_committed_values(tmp_path):
    (tmp_path / "pipeline.yaml").write_text("sas: {cfgname: oda, home: /placeholder}\n")
    (tmp_path / "pipeline.local.yaml").write_text("sas: {home: /mine}\n")
    assert load_config(tmp_path / "pipeline.yaml")["sas"] == {"cfgname": "oda", "home": "/mine"}


# ---- CLI -------------------------------------------------------------------


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A throwaway project root whose config points at SPEC, with downloads faked."""
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "pipeline.yaml").write_text(
        "dataset:\n  data_dir: data\n  files:\n"
        f"    - {{name: {SPEC.name}, url: '{SPEC.url}', member: {SPEC.member}}}\n"
    )
    monkeypatch.setattr(cli.ingest_step, "download", FakeFetch())
    return tmp_path


def run_ingest(root: Path, **flags) -> int:
    args = argparse.Namespace(**{"dry_run": False, "pin": False, "force": False, **flags})
    return cli._ingest(args, root=root)


def test_cli_dry_run_downloads_nothing(project, capsys):
    assert run_ingest(project, dry_run=True) == cli.EXIT_OK
    assert f"would fetch bene_2008: {SPEC.url}" in capsys.readouterr().out
    assert not (project / "data").exists()


def test_cli_refuses_unpinned_then_pins_then_verifies(project, capsys):
    assert run_ingest(project) == cli.EXIT_ERROR
    assert "no pinned checksum" in capsys.readouterr().err

    assert run_ingest(project, pin=True) == cli.EXIT_OK
    assert set(load_pins(project / "config" / "checksums.json")) == {"bene_2008"}
    assert "3 rows  downloaded" in capsys.readouterr().out

    assert run_ingest(project) == cli.EXIT_OK
    assert "3 rows  reused" in capsys.readouterr().out
