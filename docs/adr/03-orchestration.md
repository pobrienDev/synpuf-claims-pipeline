# ADR-03: Orchestration: Python + saspy

Status: Accepted (December 2026)

## Decision

A Python CLI opens one saspy session per run and submits SAS programs in order.

## Why

saspy is SAS's own Python bridge and the documented way to reach ODA from outside the browser. It mirrors how mixed SAS/Python shops automate jobs.

## Rejected

Manual runs in SAS Studio (not automatable); SAS Studio flows (cannot be triggered from outside); Airflow/Prefect (too heavy for one pipeline).

## Trade-off

Setup needs Java and the IOM encryption jars.
