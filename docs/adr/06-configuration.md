# ADR-06: Configuration: one YAML file, pushed into SAS as macro variables

Status: Accepted (December 2026)

## Decision

`config/pipeline.yaml` holds sample number, years, state filter, paths, QA thresholds and KPI tolerances. Python reads it and sets SAS macro variables with saspy before submitting code.

## Why

Single source of truth for both languages; no hard-coded values in SAS.

## Rejected

Separate SAS `%LET` file and Python config (they drift apart).

## Trade-off

SAS can be run standalone only if the macro variables are set by hand; `sas/local_defaults.sas` exists for that.
