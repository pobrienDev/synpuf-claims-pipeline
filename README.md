# SynPUF Claims Pipeline

A SAS + Python pipeline for CMS DE-SynPUF synthetic Medicare claims: SAS builds the
analysis tables and reports, checks its own output, and Python independently recomputes
the key numbers so every published figure is verified two ways.

**Status: work in progress.** The repository layout, CI and SAS linter exist; the pipeline
itself is not built yet.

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

## Secrets and data

Nothing sensitive belongs in this repository: no credentials, no data files, no SAS logs,
no real ODA account id. See [ADR-09](docs/adr/09-secrets-and-data.md).
