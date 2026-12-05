# Fault injection tests

Plan section 7. Four bugs were planted in the SAS code, one at a time, to show that the
checks catch real mistakes and do not just exist. Last run: 2026-12-05, against SAS 9.4M9 on
SAS OnDemand for Academics. All four were caught, each by the layer expected.

| Planted bug | Caught by | Exit code | What the run reported |
| --- | --- | :---: | --- |
| Duplicate claim rows: two-segment inpatient claims are not collapsed | QA | 2 | `STAGE.IP_CLAIMS UNIQUE_KEY`: 68 duplicate keys; `NOT_NULL_CLM_FROM_DT`: 68 missing |
| Misspelled variable: `SP_DIABETS` in the chronic-condition count | Log gate | 3 | `mart` blocked: "Variable SP_DIABETS is uninitialized" |
| Many-to-many merge: claim totals kept per segment before the merge | Log gate | 3 | `stage` blocked: "MERGE statement has more than one data set with repeats of BY values" |
| 31-day readmission window instead of 30 | Reconciliation | 4 | 3 of 24 KPI values differ (K4 in each year) |

A clean run afterwards passed with exit code 0.

## Why each one matters

- **Duplicate rows** leave the SAS log perfectly clean. Only a data check finds them.
- **A misspelled variable** is a NOTE in SAS, not an ERROR: the step finishes and the
  diabetes flag silently drops out of every chronic-condition count. A run that only looks
  for ERRORs would publish wrong cost buckets.
- **A many-to-many merge** is also only a NOTE, and the output table still has plausible
  row counts.
- **The 31-day window** produces a clean log and passes every QA check: the table is well
  formed, the number is just wrong. Only the independent pandas calculation, written from
  `docs/kpis.md` and not from the SAS code, disagrees with it.

## Running them again

Needs a working SAS connection, so it is run by hand, not in CI.

```bash
.venv/bin/python tools/fault_tests.py
```

```bash
.venv/bin/python tools/fault_tests.py --list
```

The tool copies `sas/` to a temporary folder, makes one change there, and runs `stage`,
`mart`, `qa` and `reconcile` with the copy. The repository files are never edited. The
faulty runs overwrite the STAGE and MART tables on the server, so the tool always finishes
with a clean run that rebuilds them; it exits 0 only if every bug was caught by the expected
layer and the clean run passed. A full pass takes about four minutes.

CI checks, without SAS, that each fault still applies to the current code
(`tests/test_fault_tests.py`), so the tool cannot quietly go stale.
