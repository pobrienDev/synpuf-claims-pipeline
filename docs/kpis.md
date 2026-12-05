# KPI definitions

Draft, taken from the project plan (section 4.4). Review against the DE-SynPUF codebook
before coding either side in Phase 3.

The SAS and pandas implementations must both follow this text, not each other's code.

| KPI | Definition | Tolerance |
| --- | --- | --- |
| K1 Enrollees | Distinct `DESYNPUF_ID` in `BENE_YEAR` for the year | Exact |
| K2 Member-months | Sum of `BENE_HI_CVRAGE_TOT_MONS` for the year | Exact |
| K3 Admits per 1,000 | Distinct inpatient `CLM_ID` with admission in the year / (member-months / 12) x 1,000 | 0.01 |
| K4 30-day readmit rate | Index admissions followed by another admission within 30 days of discharge / index admissions | 0.0001 |
| K5 PMPM by chronic bucket | Total IP + OP + carrier reimbursement / member-months, for buckets 0, 1-2, 3-4, 5+ | 0.01 |

Tolerances are set in `config/pipeline.yaml` under `reconcile.tolerance`.

## Open questions

- K3: which date decides "admission in the year" (`CLM_ADMSN_DT` or `CLM_FROM_DT`)?
- K4: do same-day transfers count as readmissions, and is the window day 1-30 inclusive?
- K5: carrier reimbursement comes from the beneficiary summary (`MEDREIMB_CAR`), not the carrier claim files.
