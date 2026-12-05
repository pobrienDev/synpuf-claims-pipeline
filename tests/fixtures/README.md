# Test fixtures

Tiny hand-made files in the shape of the CMS DE-SynPUF CSVs. They contain no CMS data.
Only the columns the KPI code reads are present, plus a few that must be ignored.

## Hand-calculated answers

Definitions are in `docs/kpis.md`.

**Beneficiaries** (Part A months, chronic flags set, IP + OP + carrier reimbursement):

| ID | 2008 | 2009 |
| --- | --- | --- |
| A | 12 months, 0 flags, 120 | 12 months, 1 flag, 120 |
| B | 12 months, 1 flag, 1,300 | 12 months, 1 flag, 0 |
| C | 6 months, 2 flags, 600 | 12 months, 2 flags, 240 |
| D | 12 months, 3 flags, 3,600 | 12 months, 5 flags, 1,200 |
| E | 0 months, 5 flags, 0 | not present |
| F | 12 months, 6 flags, 11,000 (OP is -50) | 3 months, 6 flags, 600 |

`SP_STATE_CODE` is 1 for A and F to prove it is not counted as a chronic flag.

**Inpatient stays** (after collapsing `c06`, whose two segments have different admission dates):

| Claim | Person | Admitted | Discharged | Readmitted within days 1-30? |
| --- | --- | --- | --- | --- |
| c01 | B | 2008-01-10 | 2008-01-15 | No: c02 starts on day 0 (transfer), c03 on day 35 |
| c02 | B | 2008-01-15 | 2008-01-20 | Yes: c03 on day 30 |
| c03 | B | 2008-02-19 | 2008-02-25 | No |
| c04 | C | 2008-03-01 | 2008-03-10 | No: c05 on day 31 |
| c05 | C | 2008-04-10 | 2008-04-12 | No |
| c06 | D | 2008-05-01 | 2008-05-20 | Yes: c08 on day 5 (the next stay, c07, overlaps) |
| c07 | D | 2008-05-10 | 2008-05-12 | Yes: c08 on day 13 |
| c08 | D | 2008-05-25 | 2008-05-30 | No |
| c09 | F | 2007-12-28 | 2008-01-03 | No |
| c10 | F | 2008-12-20 | 2008-12-28 | Yes: c11 on day 8, in the next year |
| c11 | F | 2009-01-05 | 2009-01-09 | No |
| c12 | A | 2009-06-01 | 2009-06-02 | No |

**KPIs**

| KPI | 2008 | 2009 |
| --- | --- | --- |
| K1 Enrollees | 6 | 5 |
| K2 Member-months | 54 | 51 |
| K3 Admits per 1,000 | 9 admissions / (54 / 12) x 1,000 = 2,000 (c09 was admitted in 2007) | 2 / (51 / 12) x 1,000 = 470.5882 |
| K4 Readmit rate | 4 of 10 stays discharged in 2008 = 0.4 | 0 of 2 = 0 |
| K5 bucket 0 | 120 / 12 = 10 | no members: missing |
| K5 bucket 1-2 | 1,900 / 18 = 105.5556 | 360 / 36 = 10 |
| K5 bucket 3-4 | 3,600 / 12 = 300 | no members: missing |
| K5 bucket 5+ | 11,000 / 12 = 916.6667 (E adds no months) | 1,800 / 15 = 120 |
