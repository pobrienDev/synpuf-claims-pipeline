"""Recompute KPIs K1-K5 in pandas and compare them with the SAS values.

This is the independent second implementation (plan ADR-08). It follows docs/kpis.md,
never the SAS code, and reads the raw CMS CSVs directly.

KPI tables on both sides share one shape: kpi, year, bucket, value. The bucket is "ALL"
for K1-K4 and one of "0", "1-2", "3-4", "5+" for K5.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

import pandas as pd

CHRONIC_FLAGS = (
    "SP_ALZHDMTA",
    "SP_CHF",
    "SP_CHRNKIDN",
    "SP_CNCR",
    "SP_COPD",
    "SP_DEPRESSN",
    "SP_DIABETES",
    "SP_ISCHMCHT",
    "SP_OSTEOPRS",
    "SP_RA_OA",
    "SP_STRKETIA",
)
REIMBURSEMENTS = ("MEDREIMB_IP", "MEDREIMB_OP", "MEDREIMB_CAR")
MONTHS = "BENE_HI_CVRAGE_TOT_MONS"
BUCKETS = ("0", "1-2", "3-4", "5+")
ALL = "ALL"
KEYS = ["kpi", "year", "bucket"]
READMIT_WINDOW_DAYS = (1, 30)


class ReconcileError(RuntimeError):
    """Input data or a KPI table is not in the expected form."""


# ---- reading ----------------------------------------------------------------


def _read(path: Path, columns: Sequence[str], **kwargs) -> pd.DataFrame:
    try:
        return pd.read_csv(path, usecols=list(columns), **kwargs)
    except FileNotFoundError:
        raise ReconcileError(f"{path.name} not found; run `ingest` first") from None
    except ValueError as exc:  # pandas reports missing usecols this way
        raise ReconcileError(f"{path.name}: {exc}") from exc


def read_beneficiaries(paths: Mapping[int, Path]) -> pd.DataFrame:
    """Stack the yearly beneficiary files into one frame with a YEAR column."""
    columns = ["DESYNPUF_ID", MONTHS, *CHRONIC_FLAGS, *REIMBURSEMENTS]
    frames = [
        _read(path, columns, dtype={"DESYNPUF_ID": str}).assign(YEAR=year)
        for year, path in sorted(paths.items())
    ]
    return pd.concat(frames, ignore_index=True)


def read_inpatient(path: Path) -> pd.DataFrame:
    """Inpatient claim rows with parsed admission and discharge dates."""
    dates = ["CLM_ADMSN_DT", "NCH_BENE_DSCHRG_DT"]
    frame = _read(path, ["DESYNPUF_ID", "CLM_ID", *dates], dtype=str)
    try:
        for column in dates:
            frame[column] = pd.to_datetime(frame[column], format="%Y%m%d")
    except ValueError as exc:
        raise ReconcileError(f"{path.name}: bad date ({exc})") from exc
    if frame[dates].isna().any().any():
        raise ReconcileError(f"{path.name}: missing admission or discharge date")
    return frame


# ---- shared preparation (docs/kpis.md) --------------------------------------


def collapse_claims(inpatient: pd.DataFrame) -> pd.DataFrame:
    """One row per CLM_ID: earliest admission, latest discharge."""
    grouped = inpatient.groupby("CLM_ID", sort=True)
    if (grouped["DESYNPUF_ID"].nunique() > 1).any():
        raise ReconcileError("a CLM_ID belongs to more than one beneficiary")
    return grouped.agg(
        bene=("DESYNPUF_ID", "first"),
        admit=("CLM_ADMSN_DT", "min"),
        discharge=("NCH_BENE_DSCHRG_DT", "max"),
    ).reset_index()


def chronic_bucket(beneficiaries: pd.DataFrame) -> pd.Series:
    """Bucket label per row from the count of the 11 chronic flags equal to 1."""
    flags = beneficiaries[list(CHRONIC_FLAGS)]
    if not flags.isin([1, 2]).all().all():
        raise ReconcileError("chronic flags must be 1 (yes) or 2 (no)")
    count = (flags == 1).sum(axis=1)
    return pd.cut(count, [-1, 0, 2, 4, len(CHRONIC_FLAGS)], labels=list(BUCKETS)).astype(str)


def readmitted(claims: pd.DataFrame) -> pd.Series:
    """True where the beneficiary has another stay admitted 1-30 days after discharge.

    Every stay is paired with every stay of the same beneficiary. A stay cannot match
    itself because its own admission is never after its own discharge.
    """
    pairs = claims.merge(claims[["bene", "admit"]], on="bene", suffixes=("", "_other"))
    gap_days = (pairs["admit_other"] - pairs["discharge"]).dt.days
    hits = pairs.loc[gap_days.between(*READMIT_WINDOW_DAYS), "CLM_ID"].unique()
    return claims["CLM_ID"].isin(hits)


# ---- KPIs --------------------------------------------------------------------


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else float("nan")


def compute_kpis(
    beneficiaries: pd.DataFrame, inpatient: pd.DataFrame, years: Sequence[int]
) -> pd.DataFrame:
    """K1-K5 for each year, in the shared kpi/year/bucket/value shape."""
    claims = collapse_claims(inpatient)
    claims["readmitted"] = readmitted(claims)
    bene = beneficiaries.assign(
        bucket=chronic_bucket(beneficiaries),
        cost=beneficiaries[list(REIMBURSEMENTS)].sum(axis=1),
    )

    rows: list[tuple[str, int, str, float]] = []
    for year in years:
        members = bene[bene["YEAR"] == year]
        member_months = int(members[MONTHS].sum())
        admissions = int((claims["admit"].dt.year == year).sum())
        index_stays = claims[claims["discharge"].dt.year == year]

        rows.append(("K1", year, ALL, float(members["DESYNPUF_ID"].nunique())))
        rows.append(("K2", year, ALL, float(member_months)))
        rows.append(("K3", year, ALL, _ratio(admissions * 1000, member_months / 12)))
        rows.append(
            ("K4", year, ALL, _ratio(int(index_stays["readmitted"].sum()), len(index_stays)))
        )
        by_bucket = members.groupby("bucket")[["cost", MONTHS]].sum()
        for bucket in BUCKETS:
            if bucket in by_bucket.index:
                cost, months = by_bucket.loc[bucket, "cost"], by_bucket.loc[bucket, MONTHS]
                rows.append(("K5", year, bucket, _ratio(float(cost), float(months))))
            else:
                rows.append(("K5", year, bucket, float("nan")))
    return pd.DataFrame(rows, columns=[*KEYS, "value"])


# ---- comparison ---------------------------------------------------------------


def normalize_kpis(frame: pd.DataFrame, source: str) -> pd.DataFrame:
    """Lower-case the column names and tidy key types so two KPI tables can be joined."""
    frame = frame.rename(columns=lambda c: str(c).strip().lower())
    missing = {*KEYS, "value"} - set(frame.columns)
    if missing:
        raise ReconcileError(f"{source}: missing column(s) {', '.join(sorted(missing))}")
    year = pd.to_numeric(frame["year"], errors="coerce")
    if year.isna().any() or (year % 1 != 0).any():
        raise ReconcileError(f"{source}: year must be a whole number")
    tidy = pd.DataFrame(
        {
            "kpi": frame["kpi"].astype(str).str.strip().str.upper(),
            "year": year.astype(int),
            "bucket": frame["bucket"].astype(str).str.strip().str.upper(),
            "value": pd.to_numeric(frame["value"], errors="coerce"),
        }
    )
    if tidy.duplicated(KEYS).any():
        raise ReconcileError(f"{source}: more than one row for the same kpi, year and bucket")
    return tidy


def read_kpi_csv(path: Path) -> pd.DataFrame:
    """Read a KPI table exported from SAS. SAS writes a missing number as a dot."""
    try:
        frame = pd.read_csv(path, dtype=str, na_values=["."], keep_default_na=True)
    except FileNotFoundError:
        raise ReconcileError(f"{path.name} not found") from None
    return normalize_kpis(frame, path.name)


def compare(
    sas: pd.DataFrame, pandas_kpis: pd.DataFrame, tolerance: Mapping[str, float]
) -> pd.DataFrame:
    """One row per KPI value with both numbers, the difference and PASS or FAIL.

    A value present on only one side fails. Missing on both sides passes (for example
    a K5 bucket with no members).
    """
    left = normalize_kpis(sas, "SAS KPIs").rename(columns={"value": "sas"})
    right = normalize_kpis(pandas_kpis, "pandas KPIs").rename(columns={"value": "pandas"})
    table = left.merge(right, on=KEYS, how="outer").sort_values(KEYS, ignore_index=True)

    unknown = sorted(set(table["kpi"]) - set(tolerance))
    if unknown:
        raise ReconcileError(f"no tolerance configured for {', '.join(unknown)}")
    table["tolerance"] = table["kpi"].map(tolerance).astype(float)
    table["diff"] = table["sas"] - table["pandas"]

    both_missing = table["sas"].isna() & table["pandas"].isna()
    within = table["diff"].abs() <= table["tolerance"]
    table["status"] = (both_missing | within).map({True: "PASS", False: "FAIL"})
    return table[[*KEYS, "sas", "pandas", "diff", "tolerance", "status"]]


def all_pass(table: pd.DataFrame) -> bool:
    return bool((table["status"] == "PASS").all())


def format_table(frame: pd.DataFrame) -> str:
    return frame.to_string(index=False, na_rep="missing", float_format=lambda v: f"{v:,.4f}")
