# Runbook

Stub. Written in plan Phase 8, once the pipeline runs end to end.

Planned sections: first-time setup (ODA account, saspy, Java), running the pipeline,
rerunning one layer, reading a failed run (exit codes 2-5), freeing ODA storage.

## Loading RAW by hand in SAS Studio

The five CSVs must already be in `synpuf/raw_csv` on the SAS server. Paste and run these files in
this order, in one program tab:

1. `sas/local_defaults.sas` - sets `&home` and `&sample`.
2. `sas/00_setup.sas` - assigns the RAW, STAGE, MART and QA libraries.
3. `sas/macros/load_bene.sas`, `load_inpatient.sas`, `load_outpatient.sas` - define the load macros.
4. `sas/10_stage.sas` - calls them.

Expected row counts: `RAW.BENE_2008` 116,352; `RAW.BENE_2009` 114,538; `RAW.BENE_2010` 112,754;
`RAW.INPATIENT` 66,773; `RAW.OUTPATIENT` 790,790. The whole load takes about five seconds.

Download the log as HTML and check it:

```bash
.venv/bin/python -m pipeline gate ~/Downloads/"Program 1-log.html"
```
