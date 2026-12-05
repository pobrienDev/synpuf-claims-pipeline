# KPI definitions

Status: agreed, December 2026. Based on the project plan (section 4.4) and a profile of the
real DE-SynPUF Sample 1 files.

The SAS and pandas implementations must both follow this text, not each other's code.
Change a definition here first, then change the code.

## Shared preparation

Both implementations apply these rules before computing any KPI.

**Inpatient claims: one row per claim.** A claim can span two `SEGMENT` rows. Collapse to one
row per `CLM_ID`:

- admission date = earliest `CLM_ADMSN_DT` across the claim's segments
- discharge date = latest `NCH_BENE_DSCHRG_DT` across the claim's segments

Use `CLM_ADMSN_DT` and `NCH_BENE_DSCHRG_DT`, not `CLM_FROM_DT` and `CLM_THRU_DT`: the
from/thru dates are blank on second-segment rows.

**Chronic-condition count.** The number of these 11 flags equal to 1 (yes) in that
beneficiary's row for that year: `SP_ALZHDMTA`, `SP_CHF`, `SP_CHRNKIDN`, `SP_CNCR`,
`SP_COPD`, `SP_DEPRESSN`, `SP_DIABETES`, `SP_ISCHMCHT`, `SP_OSTEOPRS`, `SP_RA_OA`,
`SP_STRKETIA`. A value of 2 means no. `SP_STATE_CODE` shares the prefix but is not a flag:
list the flags by name, never with an `SP_:` shorthand.

**Member-months.** Part A coverage months, `BENE_HI_CVRAGE_TOT_MONS`.

## Definitions

Every KPI is computed per calendar year (2008, 2009, 2010). No rounding before comparison.

| KPI | Definition | Tolerance |
| --- | --- | --- |
| K1 Enrollees | Distinct `DESYNPUF_ID` in the year's beneficiary file | Exact |
| K2 Member-months | Sum of `BENE_HI_CVRAGE_TOT_MONS` over the year's beneficiary file | Exact |
| K3 Admits per 1,000 | Collapsed inpatient claims with admission date in the year / (K2 / 12) x 1,000 | 0.01 |
| K4 30-day readmit rate | Readmitted index stays / index stays (see below) | 0.0001 |
| K5 PMPM by chronic bucket | Sum of `MEDREIMB_IP + MEDREIMB_OP + MEDREIMB_CAR` / sum of member-months, per bucket | 0.01 |

Tolerances are set in `config/pipeline.yaml` under `reconcile.tolerance`.

### K1 and K2

K1 counts every beneficiary with a row in the year's file, including those with zero
Part A months (5,294 people in 2008). K2 is the denominator for K3 and K5.

### K3 Admits per 1,000

The year is the year of the collapsed admission date. Admissions dated 2007 (226 claims,
stays that began before the data window) count in no year.

### K4 30-day readmit rate

- **Index stay:** every collapsed inpatient claim. Its year is the year of its discharge date.
- **Readmitted:** the same beneficiary has at least one *other* collapsed claim whose
  admission date is 1 to 30 days after the index discharge date, inclusive. The readmission
  may fall in the following year.
- **Day 0 is excluded.** A stay that begins on the discharge date is treated as a transfer,
  not a readmission.
- **Any later stay counts, not only the next one.** Stays overlap in this data, so checking
  only the next stay in date order misses readmissions. In SAS this needs a `PROC SQL`
  self-join; `LAG` alone gives a different (lower) answer.
- Stays discharged after 1 December 2010 have less than 30 days of follow-up. They stay in
  the denominator; see Limitations.

### K5 PMPM by chronic bucket

- Buckets by chronic-condition count for that year: `0`, `1-2`, `3-4`, `5+`.
- All three amounts come from the beneficiary file, so carrier cost is included without the
  carrier claim files. Do not sum claim payments: the beneficiary file's inpatient total
  differs from the sum of inpatient `CLM_PMT_AMT` by 0.04% (2008), 2.5% (2009) and 5.5% (2010).
- Negative amounts are kept as they are.
- The denominator is Part A months even though outpatient and carrier are Part B services.

## KPI table shape

Both implementations write their results in the same shape, one row per value:

| Column | Content |
| --- | --- |
| `kpi` | `K1` to `K5` |
| `year` | 2008, 2009 or 2010 |
| `bucket` | `ALL` for K1-K4; `0`, `1-2`, `3-4` or `5+` for K5 |
| `value` | the number; missing when the denominator is zero |

Every year has all eight rows (K1-K4 and the four K5 buckets), so a full run has 24 rows.
SAS writes this as `MART.KPI_SAS`. A value missing on both sides counts as a match; a value
missing on one side only is a failure.

## Reference values

From an exploratory pandas profile on 2026-12-04, following the text above. They are a
third opinion for debugging, not the reconciliation target: the pipeline compares the SAS
and pandas implementations with each other.

| KPI | 2008 | 2009 | 2010 |
| --- | ---: | ---: | ---: |
| K1 Enrollees | 116,352 | 114,538 | 112,754 |
| K2 Member-months | 1,296,626 | 1,285,433 | 1,262,399 |
| K3 admissions | 27,680 | 25,230 | 13,569 |
| K3 Admits per 1,000 | 256.17 | 235.53 | 128.98 |
| K4 readmitted / index stays | 4,247 / 27,496 | 1,923 / 25,293 | 585 / 13,916 |
| K4 30-day readmit rate | 0.1545 | 0.0760 | 0.0420 |
| K5 PMPM, bucket 0 | 20.29 | 27.57 | 32.52 |
| K5 PMPM, bucket 1-2 | 157.63 | 196.60 | 182.44 |
| K5 PMPM, bucket 3-4 | 353.86 | 418.54 | 368.44 |
| K5 PMPM, bucket 5+ | 1,165.75 | 915.88 | 626.73 |

## Data findings behind these choices

Inpatient file: 66,773 rows, 66,705 distinct claims.

- 68 claims have two segments; in 61 of them the segments carry different admission dates.
- `CLM_ADMSN_DT` and `CLM_FROM_DT` never fall in different years and differ on 53 claims.
- 290 stays begin on the day of the same beneficiary's previous discharge; 187 of those are
  at a different provider.
- 1,875 stays begin before the same beneficiary's previous stay ends.
- With a 1-30 day window, checking only the next stay finds 6,420 readmissions; checking
  any later stay finds 6,755.
- 55 inpatient claims (0.08%) and 2,557 outpatient claims (0.33%) have a negative
  `CLM_PMT_AMT`, and 19 beneficiary yearly reimbursement totals are negative. A strict QA
  check of "payments not negative" fails on the real data, so the check allows up to 1% of
  rows to be negative (`qa.max_negative_pct` in `config/pipeline.yaml`).

## Limitations

- Admissions fall from 27,680 to 13,569 between 2008 and 2010 and the readmit rate falls
  with them. This is how the synthetic data was built, not a real trend.
- K4 for 2010 is slightly understated: 312 index stays discharged after 1 December 2010
  cannot show a full 30 days of follow-up.
- K4 does not exclude deaths, planned readmissions or transfers beyond the day-0 rule. It
  is an engineering measure, not a clinical quality measure.
