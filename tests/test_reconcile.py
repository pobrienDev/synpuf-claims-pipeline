"""KPI tests. Expected values are hand-calculated in tests/fixtures/README.md."""

import argparse
import math
from pathlib import Path

import pandas as pd
import pytest

from pipeline import cli
from pipeline.reconcile import (
    ALL,
    BUCKETS,
    CHRONIC_FLAGS,
    ReconcileError,
    all_pass,
    chronic_bucket,
    collapse_claims,
    compare,
    compute_kpis,
    read_beneficiaries,
    read_inpatient,
    read_kpi_csv,
    readmitted,
)

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "tests" / "fixtures"
RAW = REPO / "data" / "raw"
TOLERANCE = {"K1": 0, "K2": 0, "K3": 0.01, "K4": 0.0001, "K5": 0.01}
NAN = float("nan")

EXPECTED = {
    ("K1", 2008, ALL): 6,
    ("K2", 2008, ALL): 54,
    ("K3", 2008, ALL): 2000.0,
    ("K4", 2008, ALL): 0.4,
    ("K5", 2008, "0"): 10.0,
    ("K5", 2008, "1-2"): 1900 / 18,
    ("K5", 2008, "3-4"): 300.0,
    ("K5", 2008, "5+"): 11000 / 12,
    ("K1", 2009, ALL): 5,
    ("K2", 2009, ALL): 51,
    ("K3", 2009, ALL): 2 / (51 / 12) * 1000,
    ("K4", 2009, ALL): 0.0,
    ("K5", 2009, "0"): NAN,
    ("K5", 2009, "1-2"): 10.0,
    ("K5", 2009, "3-4"): NAN,
    ("K5", 2009, "5+"): 120.0,
}


@pytest.fixture(scope="module")
def bene() -> pd.DataFrame:
    return read_beneficiaries(
        {2008: FIXTURES / "bene_2008.csv", 2009: FIXTURES / "bene_2009.csv"}
    )


@pytest.fixture(scope="module")
def inpatient() -> pd.DataFrame:
    return read_inpatient(FIXTURES / "inpatient.csv")


@pytest.fixture(scope="module")
def kpis(bene, inpatient) -> pd.DataFrame:
    return compute_kpis(bene, inpatient, [2008, 2009])


def as_dict(frame: pd.DataFrame) -> dict:
    return {(r.kpi, r.year, r.bucket): r.value for r in frame.itertuples()}


# ---- KPI values --------------------------------------------------------------


@pytest.mark.parametrize("key", EXPECTED, ids=lambda k: f"{k[0]}-{k[1]}-{k[2]}")
def test_kpi_matches_hand_calculation(kpis, key):
    actual, expected = as_dict(kpis)[key], EXPECTED[key]
    if math.isnan(expected):
        assert math.isnan(actual)
    else:
        assert actual == pytest.approx(expected, abs=1e-9)


def test_kpi_table_has_exactly_the_expected_rows(kpis):
    assert list(kpis.columns) == ["kpi", "year", "bucket", "value"]
    assert set(as_dict(kpis)) == set(EXPECTED)
    assert len(kpis) == len(EXPECTED)


def test_a_year_with_no_data_gives_zero_counts_and_missing_rates(bene, inpatient):
    values = as_dict(compute_kpis(bene, inpatient, [2010]))
    assert values[("K1", 2010, ALL)] == 0
    assert values[("K2", 2010, ALL)] == 0
    assert math.isnan(values[("K3", 2010, ALL)])
    assert math.isnan(values[("K4", 2010, ALL)])
    assert all(math.isnan(values[("K5", 2010, b)]) for b in BUCKETS)


# ---- shared preparation --------------------------------------------------------


def test_segments_collapse_to_earliest_admission_and_latest_discharge(inpatient):
    claims = collapse_claims(inpatient).set_index("CLM_ID")
    assert len(inpatient) == 13 and len(claims) == 12
    assert claims.loc["c06", "admit"] == pd.Timestamp("2008-05-01")
    assert claims.loc["c06", "discharge"] == pd.Timestamp("2008-05-20")


def test_claim_shared_by_two_beneficiaries_is_rejected(inpatient):
    bad = inpatient.copy()
    bad.loc[bad["CLM_ID"] == "c06", "DESYNPUF_ID"] = ["D", "X"]
    with pytest.raises(ReconcileError, match="more than one beneficiary"):
        collapse_claims(bad)


def test_readmission_flags(inpatient):
    claims = collapse_claims(inpatient)
    flagged = set(claims.loc[readmitted(claims), "CLM_ID"])
    assert flagged == {"c02", "c06", "c07", "c10"}


def stays(*rows: tuple[str, str, str]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=["bene", "admit", "discharge"])
    frame["CLM_ID"] = [f"s{i}" for i in range(len(frame))]
    frame[["admit", "discharge"]] = frame[["admit", "discharge"]].apply(pd.to_datetime)
    return frame


@pytest.mark.parametrize(
    ("next_admit", "expected"),
    [
        ("2008-01-10", False),  # day 0: transfer
        ("2008-01-11", True),  # day 1
        ("2008-02-09", True),  # day 30
        ("2008-02-10", False),  # day 31
        ("2008-01-08", False),  # overlapping stay
    ],
)
def test_readmission_window_edges(next_admit, expected):
    claims = stays(("P", "2008-01-05", "2008-01-10"), ("P", next_admit, "2008-03-01"))
    assert list(readmitted(claims)) == [expected, False]


def test_readmission_needs_the_same_beneficiary():
    claims = stays(("P", "2008-01-05", "2008-01-10"), ("Q", "2008-01-15", "2008-01-20"))
    assert not readmitted(claims).any()


def test_state_code_is_not_a_chronic_flag(bene):
    row = bene[(bene["DESYNPUF_ID"] == "A") & (bene["YEAR"] == 2008)]
    assert "SP_STATE_CODE" not in bene.columns
    assert list(chronic_bucket(row)) == ["0"]


@pytest.mark.parametrize(
    ("flags_set", "bucket"),
    [(0, "0"), (1, "1-2"), (2, "1-2"), (3, "3-4"), (4, "3-4"), (5, "5+"), (11, "5+")],
)
def test_bucket_edges(flags_set, bucket):
    values = [1] * flags_set + [2] * (len(CHRONIC_FLAGS) - flags_set)
    assert list(chronic_bucket(pd.DataFrame([values], columns=CHRONIC_FLAGS))) == [bucket]


def test_unexpected_flag_value_is_rejected():
    values = [0] + [2] * (len(CHRONIC_FLAGS) - 1)
    with pytest.raises(ReconcileError, match="must be 1"):
        chronic_bucket(pd.DataFrame([values], columns=CHRONIC_FLAGS))


def test_missing_input_file_and_missing_column_are_reported(tmp_path):
    with pytest.raises(ReconcileError, match="run `ingest` first"):
        read_inpatient(tmp_path / "absent.csv")
    (tmp_path / "ip.csv").write_text("DESYNPUF_ID,CLM_ID\nA,c1\n")
    with pytest.raises(ReconcileError, match="ip.csv"):
        read_inpatient(tmp_path / "ip.csv")


def test_bad_date_is_reported(tmp_path):
    (tmp_path / "ip.csv").write_text(
        "DESYNPUF_ID,CLM_ID,CLM_ADMSN_DT,NCH_BENE_DSCHRG_DT\nA,c1,20081345,20080102\n"
    )
    with pytest.raises(ReconcileError, match="bad date"):
        read_inpatient(tmp_path / "ip.csv")


# ---- comparison ----------------------------------------------------------------


def test_identical_tables_pass(kpis):
    table = compare(kpis, kpis, TOLERANCE)
    assert all_pass(table)
    assert len(table) == len(kpis)
    # buckets with no members are missing on both sides and still pass
    empty = table[(table["kpi"] == "K5") & (table["year"] == 2009) & (table["bucket"] == "0")]
    assert list(empty["status"]) == ["PASS"]


@pytest.mark.parametrize(
    ("kpi", "delta", "status"),
    [
        ("K1", 1, "FAIL"),
        ("K2", 0, "PASS"),
        ("K3", 0.009, "PASS"),
        ("K3", 0.011, "FAIL"),
        ("K4", 0.00009, "PASS"),
        ("K4", -0.00011, "FAIL"),
    ],
)
def test_tolerance_per_kpi(kpis, kpi, delta, status):
    sas = kpis.copy()
    row = (sas["kpi"] == kpi) & (sas["year"] == 2008)
    sas.loc[row, "value"] += delta
    table = compare(sas, kpis, TOLERANCE)
    result = table[(table["kpi"] == kpi) & (table["year"] == 2008)].iloc[0]
    assert result["status"] == status
    assert result["diff"] == pytest.approx(delta)
    assert all_pass(table) == (status == "PASS")


def test_value_on_only_one_side_fails(kpis):
    sas = kpis[~((kpis["kpi"] == "K4") & (kpis["year"] == 2009))]
    table = compare(sas, kpis, TOLERANCE)
    row = table[(table["kpi"] == "K4") & (table["year"] == 2009)].iloc[0]
    assert math.isnan(row["sas"]) and row["status"] == "FAIL"

    missing_value = kpis.copy()
    missing_value.loc[missing_value["kpi"] == "K1", "value"] = NAN
    assert not all_pass(compare(missing_value, kpis, TOLERANCE))


def test_compare_rejects_bad_tables(kpis):
    with pytest.raises(ReconcileError, match="missing column"):
        compare(kpis.drop(columns="bucket"), kpis, TOLERANCE)
    with pytest.raises(ReconcileError, match="more than one row"):
        compare(pd.concat([kpis, kpis]), kpis, TOLERANCE)
    with pytest.raises(ReconcileError, match="no tolerance configured for K5"):
        compare(kpis, kpis, {k: v for k, v in TOLERANCE.items() if k != "K5"})


def test_year_written_as_a_decimal_is_read(tmp_path, kpis):
    """A table that passed through pandas on the way out of SAS has years like 2008.0."""
    lines = ["kpi,year,bucket,value"]
    for r in kpis.itertuples():
        value = "." if math.isnan(r.value) else repr(r.value)
        lines.append(f"{r.kpi},{float(r.year)},{r.bucket},{value}")
    path = tmp_path / "kpi_sas.csv"
    path.write_text("\n".join(lines) + "\n")
    assert all_pass(compare(read_kpi_csv(path), kpis, TOLERANCE))


@pytest.mark.parametrize("year", ["2008.5", "last year", ""])
def test_year_that_is_not_a_whole_number_is_rejected(tmp_path, year):
    path = tmp_path / "kpi_sas.csv"
    path.write_text(f"kpi,year,bucket,value\nK1,{year},ALL,1\n")
    with pytest.raises(ReconcileError, match="year must be a whole number"):
        read_kpi_csv(path)


def test_sas_style_csv_is_read(tmp_path, kpis):
    """Upper-case headers, lower-case KPI names, padding, and a dot for missing."""
    lines = ["KPI,YEAR,BUCKET,VALUE"]
    for r in kpis.itertuples():
        value = "." if math.isnan(r.value) else repr(r.value)
        lines.append(f"{r.kpi.lower()} ,{r.year}, {r.bucket.lower()},{value}")
    path = tmp_path / "kpi_sas.csv"
    path.write_text("\n".join(lines) + "\n")
    assert all_pass(compare(read_kpi_csv(path), kpis, TOLERANCE))


# ---- CLI -----------------------------------------------------------------------


@pytest.fixture
def project(tmp_path):
    """A throwaway project root whose raw folder holds the fixture files."""
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "pipeline.yaml").write_text(
        "dataset:\n  years: [2008, 2009]\n  data_dir: data\n  files:\n"
        "    - {name: bene_2008, url: 'https://x.test/a.zip', member: bene_2008.csv}\n"
        "    - {name: bene_2009, url: 'https://x.test/b.zip', member: bene_2009.csv}\n"
        "    - {name: inpatient, url: 'https://x.test/c.zip', member: inpatient.csv}\n"
        "reconcile:\n  tolerance: {K1: 0, K2: 0, K3: 0.01, K4: 0.0001, K5: 0.01}\n"
    )
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    for name in ("bene_2008.csv", "bene_2009.csv", "inpatient.csv"):
        (raw / name).write_bytes((FIXTURES / name).read_bytes())
    return tmp_path


def run_reconcile(root: Path, **flags) -> int:
    args = argparse.Namespace(**{"year": None, "dry_run": False, "sas_kpis": None, **flags})
    return cli._reconcile(args, root=root)


def test_cli_prints_pandas_kpis_when_there_is_nothing_to_compare(project, capsys):
    assert run_reconcile(project) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "K4" in out and "2009" in out
    assert "No SAS values given" in out


def test_cli_year_option_limits_the_years(project, capsys):
    assert run_reconcile(project, year=2008) == cli.EXIT_OK
    assert "2009" not in capsys.readouterr().out


def test_cli_compares_with_sas_export(project, kpis, capsys):
    good = project / "kpi_sas.csv"
    kpis.to_csv(good, index=False, na_rep=".")
    assert run_reconcile(project, sas_kpis=good) == cli.EXIT_OK
    assert "reconciliation passed" in capsys.readouterr().out

    wrong = kpis.copy()
    wrong.loc[wrong["kpi"] == "K4", "value"] += 0.01
    bad = project / "kpi_sas_bad.csv"
    wrong.to_csv(bad, index=False, na_rep=".")
    assert run_reconcile(project, sas_kpis=bad) == cli.EXIT_RECONCILE == 4
    out = capsys.readouterr().out
    assert "FAIL" in out and "reconciliation FAILED: 2 of 16" in out


def test_cli_reports_missing_data(project, capsys):
    (project / "data" / "raw" / "inpatient.csv").unlink()
    assert run_reconcile(project) == cli.EXIT_ERROR
    assert "run `ingest` first" in capsys.readouterr().err


# ---- real data (local only) ------------------------------------------------------

REFERENCE = {  # docs/kpis.md, "Reference values"
    2008: (116352, 1296626, 256.17, 0.1545, (20.29, 157.63, 353.86, 1165.75)),
    2009: (114538, 1285433, 235.53, 0.0760, (27.57, 196.60, 418.54, 915.88)),
    2010: (112754, 1262399, 128.98, 0.0420, (32.52, 182.44, 368.44, 626.73)),
}


@pytest.mark.skipif(not RAW.exists(), reason="real CMS files not downloaded (run ingest)")
def test_real_data_matches_reference_values_in_kpis_doc():
    paths = {y: RAW / f"DE1_0_{y}_Beneficiary_Summary_File_Sample_1.csv" for y in REFERENCE}
    inpatient = read_inpatient(RAW / "DE1_0_2008_to_2010_Inpatient_Claims_Sample_1.csv")
    values = as_dict(compute_kpis(read_beneficiaries(paths), inpatient, list(REFERENCE)))
    for year, (k1, k2, k3, k4, k5) in REFERENCE.items():
        assert values[("K1", year, ALL)] == k1
        assert values[("K2", year, ALL)] == k2
        assert values[("K3", year, ALL)] == pytest.approx(k3, abs=0.005)
        assert values[("K4", year, ALL)] == pytest.approx(k4, abs=0.00005)
        for bucket, expected in zip(BUCKETS, k5, strict=True):
            assert values[("K5", year, bucket)] == pytest.approx(expected, abs=0.005)
