# Runbook

Stub. Written in plan Phase 8, once the pipeline runs end to end.

Planned sections: first-time setup (ODA account, saspy, Java), running the pipeline,
rerunning one layer, reading a failed run (exit codes 2-5), freeing ODA storage.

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
