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
