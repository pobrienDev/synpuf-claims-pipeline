# SynPUF Claims Pipeline

A SAS + Python pipeline for CMS DE-SynPUF synthetic Medicare claims: SAS builds the
analysis tables and reports, checks its own output, and Python independently recomputes
the key numbers so every published figure is verified two ways.

**Status: work in progress.** The data download step, pandas KPIs, SAS log gate, CI and SAS linter work; the SAS
programs and the rest of the orchestrator are not built yet.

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
