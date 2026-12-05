# ADR-05: SAS code organization: macro library + thin drivers

Status: Accepted (December 2026)

## Decision

All logic lives in macros under `sas/macros/`, loaded with an autocall library (`SASAUTOS`). Driver programs (`00_setup.sas`, `10_stage.sas`, ...) only call macros.

## Why

Macros are SAS's unit of reuse. Thin drivers keep each step readable and rerunnable.

## Rejected

One long program (hard to test, hard to rerun one step).

## Trade-off

Macro debugging is harder; `MPRINT` and `MLOGIC` are turned on while developing.

## Implementation notes

The macros are not loaded through `SASAUTOS`. The SAS programs live on the developer machine, not on ODA, and uploading a file to ODA takes about five seconds, so an autocall folder would add nearly two minutes to every run. The orchestrator submits every file in `sas/macros/` as code at the start of the session instead, which defines the macros in about a second. One macro per file, named after the macro, is kept so the folder could be used as an autocall library unchanged.
