# ADR-04: Layered SAS libraries: RAW, STAGE, MART, QA

Status: Accepted (December 2026)

## Decision

Four librefs, each a folder in the ODA home. Each layer reads only from the one above.

## Why

Clear lineage, easy reruns of one layer, and it matches the bronze/silver/gold pattern data teams already know. QA results become data that can be reported on.

## Rejected

Everything in WORK (lost when the session ends); one big library (no lineage).

## Trade-off

More disk use. Mitigated by keeping RAW as compressed datasets (`OPTIONS COMPRESS=YES`).
