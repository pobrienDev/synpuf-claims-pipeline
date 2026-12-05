# SynPUF Claims Pipeline

A SAS + Python pipeline for CMS DE-SynPUF synthetic Medicare claims: SAS builds the
analysis tables and reports, checks its own output, and Python independently recomputes
the key numbers so every published figure is verified two ways.

**Status: work in progress.** One command runs the pipeline end to end: download, upload,
RAW, STAGE and MART tables in SAS, 44 QA checks, reconciliation of 24 KPI values against
pandas, and an Excel and PDF report.

The data is public and synthetic (no PHI). CMS states it has very limited inferential
value, so this project is about engineering, not statistical conclusions.

## Layout

| Path | What it holds |
| --- | --- |
| `config/pipeline.yaml` | Single source of configuration for Python and SAS |
| `pipeline/` | Python orchestrator: CLI, ingest, saspy session, log gate, reconciliation, manifest |
| `sas/` | Driver programs (`00_setup` to `40_report`) and the macro library |
| `tests/` | pytest suite and small fixture CSVs |
| `tools/sas_lint.py` | Static checks on `.sas` files |
| `tools/check_sensitive.sh` | Blocks credentials, data files and account ids |
| `docs/` | Architecture decision records, KPI definitions, runbook |

## Development setup

```bash
git config core.hooksPath .githooks
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

Checks (the same ones CI runs):

```bash
bash tools/check_sensitive.sh --all
ruff check .
pytest -q
python tools/sas_lint.py sas/
```

## Running the pipeline

```bash
python -m pipeline run --dry-run
python -m pipeline run
```

`run` needs a SAS OnDemand for Academics account, a saspy profile named in
`config/pipeline.yaml` (`sas.cfgname`), and your ODA folder in the gitignored
`config/pipeline.local.yaml`:

```yaml
sas:
  home: /home/u00000000/synpuf   # your own ODA home, not this placeholder
```

It runs these steps in order and stops at the first failure:

| Step | What happens |
| --- | --- |
| `ingest` | Download or reuse the CMS files and verify their checksums |
| `upload` | Copy the CSVs to ODA, skipping files already there |
| `stage` | Read the CSVs into RAW with declared types, then build STAGE |
| `mart` | Build the MART tables and `MART.KPI_SAS` |
| `qa` | Run the QA checks into `QA.RESULTS`; every check must be PASS |
| `reconcile` | Compare the SAS KPIs with pandas, in Python and with `PROC COMPARE` |
| `report` | Write the Excel and PDF reports with `%run_report` and copy them to `reports/` |

The config is pushed into SAS as macro variables, and every SAS log is scanned by the log
gate before the next step starts. A full run takes about a minute once the data is uploaded.
`stage`, `mart` and `qa` are also commands of their own, for rerunning one layer.

The report covers one year and one geography: enrollment, inpatient use, 30-day
readmissions, cost by chronic-condition bucket, the QA results, the SAS-against-pandas
reconciliation table and the run details. The Excel file has one sheet per section; the PDF
has a title page. The year is `report.default_year` in the config, or `--year`:

```bash
python -m pipeline report --year 2010
```

`report` reconciles the KPIs again and rewrites the files without rebuilding the tables.
`report.states` lists the geographies, one report each: `all`, or state codes such as `'05'`.
Files are named `reports/synpuf_report_<year>_<state>.xlsx` and `.pdf`; the folder is
gitignored.

A sample from a real run (2009, all states) is committed:
[PDF](reports/sample/synpuf_report_2009_all.pdf) and
[Excel](reports/sample/synpuf_report_2009_all.xlsx).

Each run writes `runs/<run_id>/` (gitignored): `manifest.json` with timings, row counts and
results, the SAS logs, `qa_results.csv` and `reconciliation.csv`. The manifest is written
even when the run fails.

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Other error (configuration, missing file, failed upload, missing report) |
| 2 | A QA check failed |
| 3 | The log gate blocked a SAS log |
| 4 | A KPI differs between SAS and pandas |
| 5 | Could not connect to SAS (after one retry) |

## Getting the data

```bash
python -m pipeline ingest --dry-run
python -m pipeline ingest
```

`ingest` downloads the five Sample 1 core files from CMS (about 48 MB zipped) into the
gitignored `data/` folder, checks each zip against the SHA-256 pinned in
`config/checksums.json`, extracts the CSVs and writes `data/manifest.json` with checksums
and row counts. `ingest --pin` records fresh checksums; use it only when CMS has knowingly
changed a file.

## Recomputing the KPIs in pandas

```bash
python -m pipeline reconcile
python -m pipeline reconcile --sas-kpis kpi_sas.csv
```

`reconcile` computes K1-K5 from the raw CSVs, following [docs/kpis.md](docs/kpis.md). Given a
CSV export of the SAS KPI table, it compares the two within the configured tolerances and
exits with code 4 if any value differs.

## Checking a SAS log

```bash
python -m pipeline gate my_run.log
```

`gate` scans saved SAS logs and exits with code 3 if it finds a problem. It blocks on
every ERROR and WARNING and on NOTEs that usually mean wrong data: uninitialized variables,
many-to-many merges, invalid data, implicit type conversions and division by zero.
Messages known to be harmless can be approved in `config/log_allowlist.txt`; ERRORs cannot.
It reads plain-text logs and the HTML file that SAS Studio's Log tab downloads.
Log files are gitignored.

## Secrets and data

Nothing sensitive belongs in this repository: no credentials, no data files, no SAS logs,
no real ODA account id. See [ADR-09](docs/adr/09-secrets-and-data.md).
