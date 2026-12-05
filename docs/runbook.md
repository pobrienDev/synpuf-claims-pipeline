# Runbook

Draft. To be completed in plan Phase 8 (first-time setup, freeing ODA storage).

## Running the pipeline

```bash
.venv/bin/python -m pipeline run
```

See the README for the steps and exit codes. To rerun one layer:

```bash
.venv/bin/python -m pipeline stage
```

```bash
.venv/bin/python -m pipeline mart
```

```bash
.venv/bin/python -m pipeline qa
```

## Reading a failed run

The last lines of output give the exit code, the reason, and the path of the manifest.
Open `runs/<run_id>/manifest.json` and find the step whose status is `failed`.

- **Exit 3, log gate.** The blocking log lines are printed. The full log is
  `runs/<run_id>/<step>.log`. Fix the SAS code; add a line to `config/log_allowlist.txt`
  only for a message known to be harmless.
- **Exit 2, QA.** The failing checks are printed and saved in `runs/<run_id>/qa_results.csv`.
  Limits are in the `qa` section of `config/pipeline.yaml`.
- **Exit 4, reconciliation.** The differing KPIs are printed and saved in
  `runs/<run_id>/reconciliation.csv`. `docs/kpis.md` decides which side is wrong.
- **Exit 5, connection.** Check the ODA status page, then your saspy profile and login file.

## Running the SAS programs by hand in SAS Studio

The five CSVs must already be in `synpuf/raw_csv` on the SAS server. Paste and run these files in
this order, in one program tab:

1. `sas/local_defaults.sas` - sets `&home` and `&sample`.
2. `sas/00_setup.sas` - assigns the RAW, STAGE, MART and QA libraries and builds the formats.
3. Every file in `sas/macros/` - defines the macros.
4. `sas/10_stage.sas` - loads RAW and builds STAGE.
5. `sas/20_mart.sas` - builds the MART tables and `MART.KPI_SAS`.
6. `sas/30_qa.sas` - runs the QA checks into `QA.RESULTS` (44 rows, all `PASS` expected).

Expected row counts: `RAW.BENE_2008` 116,352; `RAW.BENE_2009` 114,538; `RAW.BENE_2010` 112,754;
`RAW.INPATIENT` 66,773; `RAW.OUTPATIENT` 790,790; `STAGE.BENE_YEAR` 343,644; `STAGE.IP_CLAIMS` 66,705;
`STAGE.OP_CLAIMS` 779,815; `MART.KPI_SAS` 24. The whole run takes about ten seconds.

Download the log as HTML and check it:

```bash
.venv/bin/python -m pipeline gate ~/Downloads/"Program 1-log.html"
```

To compare the SAS KPIs with pandas, save `MART.KPI_SAS` as a CSV with the columns `kpi`, `year`,
`bucket`, `value` (in `data/`, which is gitignored) and run:

```bash
.venv/bin/python -m pipeline reconcile --sas-kpis data/kpi_sas.csv
```
