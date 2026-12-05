# SynPUF Claims Pipeline

A SAS + Python pipeline for CMS DE-SynPUF synthetic Medicare claims: SAS builds the
analysis tables and reports, checks its own output, and Python independently recomputes
the key numbers so every published figure is verified two ways.

One command takes five raw CMS files (857,563 claim rows and 343,644 beneficiary-year
rows) to analysis tables, 44 data-quality checks, 24 KPI values reconciled against pandas,
and an Excel and PDF report, in about a minute.

The data is public and synthetic (no PHI). CMS states it has very limited inferential
value, so this project is about engineering, not statistical conclusions.

## How it works

```mermaid
flowchart LR
    CMS[CMS zip files] -->|"ingest: download,<br>verify SHA-256"| CSV[CSVs on this machine]
    CSV -->|upload| RAW
    subgraph SAS[SAS OnDemand for Academics]
        RAW["RAW<br>typed load"] --> STAGE["STAGE<br>dates, codes,<br>one row per claim"]
        STAGE --> MART["MART<br>analysis tables,<br>KPI_SAS"]
        STAGE --> QA["QA.RESULTS<br>44 checks"]
        MART --> QA
        MART --> REPORT["Excel + PDF"]
    end
    CSV -->|"pandas recomputes<br>the KPIs"| REC{reconcile}
    MART --> REC
    REC --> REPORT
```

Python (saspy) drives every step, pushes the configuration into SAS as macro variables,
and scans each SAS log before the next step starts. Three independent layers can stop a run:

| Layer | Catches | Exit code |
| --- | --- | :---: |
| Log gate | ERRORs, WARNINGs and the NOTEs that mean wrong data (uninitialized variables, many-to-many merges, type conversions) | 3 |
| QA checks | Bad data in a clean log: duplicate keys, missing values, out-of-range values, orphan claims, row-count swings | 2 |
| Reconciliation | Wrong logic in well-formed tables: the KPIs are recomputed in pandas from the raw CSVs, following [docs/kpis.md](docs/kpis.md) and not the SAS code | 4 |

## Quick start

```bash
git config core.hooksPath .githooks
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m pipeline run
```

`run` needs a free SAS OnDemand for Academics account and a saspy profile; the
[runbook](docs/runbook.md) has the first-time setup. Everything that does not touch SAS
(ingest, the pandas KPIs, the log gate, the tests) works without one.

## Sample output

A report from a real run (2009, all states) is committed:
[PDF](reports/sample/synpuf_report_2009_all.pdf) and
[Excel](reports/sample/synpuf_report_2009_all.xlsx).

![Cost per member per month in 2009 by number of chronic conditions](docs/img/sample_pmpm_by_bucket.png)

## SAS and pandas agree

Every run compares all 24 values within the tolerances in `config/pipeline.yaml`. Both
implementations give the same numbers; the largest difference is about 1e-12.

| KPI | 2008 | 2009 | 2010 | Tolerance |
| --- | ---: | ---: | ---: | ---: |
| K1 Enrollees | 116,352 | 114,538 | 112,754 | exact |
| K2 Part A member-months | 1,296,626 | 1,285,433 | 1,262,399 | exact |
| K3 Admissions per 1,000 | 256.17 | 235.53 | 128.98 | 0.01 |
| K4 30-day readmit rate | 0.1545 | 0.0760 | 0.0420 | 0.0001 |
| K5 PMPM, 0 chronic conditions | 20.29 | 27.57 | 32.52 | 0.01 |
| K5 PMPM, 1-2 | 157.63 | 196.60 | 182.44 | 0.01 |
| K5 PMPM, 3-4 | 353.86 | 418.54 | 368.44 | 0.01 |
| K5 PMPM, 5+ | 1,165.75 | 915.88 | 626.73 | 0.01 |

The fall from 2008 to 2010 is how the synthetic data was built, not a real trend.

## The checks catch planted bugs

Four bugs were planted in the SAS code, one at a time
([docs/fault_tests.md](docs/fault_tests.md)). Each was caught, by a different kind of check:

| Planted bug | SAS log | Caught by |
| --- | --- | --- |
| Duplicate claim rows | clean | QA: 68 duplicate keys in `STAGE.IP_CLAIMS` |
| Misspelled variable | a NOTE, no ERROR | Log gate: "Variable SP_DIABETS is uninitialized" |
| Many-to-many merge | a NOTE, no ERROR | Log gate: "repeats of BY values" |
| 31-day readmission window | clean, QA passes | Reconciliation: K4 differs in all three years |

## Layout

| Path | What it holds |
| --- | --- |
| `config/pipeline.yaml` | Single source of configuration for Python and SAS |
| `pipeline/` | Python orchestrator: CLI, ingest, saspy session, log gate, reconciliation, manifest |
| `sas/` | Driver programs (`00_setup` to `40_report`) and the macro library |
| `tests/` | pytest suite and small fixture CSVs |
| `tools/sas_lint.py` | Static checks on `.sas` files |
| `tools/fault_tests.py` | Plants bugs in a copy of the SAS code to prove the checks catch them |
| `reports/sample/` | One committed example report |
| `tools/check_sensitive.sh` | Blocks credentials, data files and account ids |
| `docs/` | Architecture decision records, KPI definitions, fault tests, runbook |

## Development checks

The same ones CI runs:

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

## Design decisions

Ten short decision records are in [docs/adr](docs/adr/README.md): the dataset, the SAS
environment, Python orchestration, the layered libraries, macro organization, configuration,
CI, verification by independent recomputation, secrets, and the failure policy.

## Limitations

- The data is synthetic. The numbers show that the pipeline is right, not anything about
  Medicare.
- CI runs the Python tests and a static check of the SAS code. It does not run SAS: the SAS
  logic is verified by the reconciliation on each real run
  ([ADR-07](docs/adr/07-ci.md)).
- Cost uses the yearly totals in the beneficiary file; the carrier and Part D claim files are
  not loaded.
- The readmission rate is an engineering measure: it does not exclude deaths or planned
  readmissions, and 2010 is slightly understated for lack of follow-up
  ([docs/kpis.md](docs/kpis.md)).
- Only Sample 1 of the 20 DE-SynPUF samples is used.

## What building it showed

- A clean SAS log is not proof of a correct result. Two of the four planted bugs left the
  log spotless, and the other two were only NOTEs.
- Writing the KPI definitions down first ([docs/kpis.md](docs/kpis.md)) is what made two
  independent implementations possible. Profiling the real files changed the definitions:
  claims span two segment rows, hospital stays overlap, and checking only the next stay
  misses 335 readmissions.
- `PROC IMPORT` guesses column types; an explicit `INPUT` statement keeps ids and codes as
  text and loads faster.
- Reasonable-sounding checks fail on real data: a few payments are negative and 278
  outpatient claims have no start date, so the limits are explicit numbers in the config.
