# ADR-08: Verification: independent recomputation

Status: Accepted (December 2026)

## Decision

Five KPIs are computed separately in pandas from the same STAGE data and compared with the SAS MART results.

## Why

Two independent implementations agreeing is strong evidence both are right.

## Rejected

Trusting the SAS output; snapshot tests only (catch change, not wrongness).

## Trade-off

Duplicate logic to maintain. The pandas side stays small: KPIs only.
