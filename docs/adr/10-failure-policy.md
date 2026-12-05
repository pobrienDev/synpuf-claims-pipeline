# ADR-10: Failure policy: fail fast, always write the manifest

Status: Accepted (December 2026)

## Decision

Any blocking failure stops the run at that step with a non-zero exit code. The run manifest is written in a `finally` block either way.

## Why

Bad data never reaches a report, and every run leaves an audit record.

## Rejected

Continue-and-warn (bad numbers get published).

## Trade-off

A flaky ODA connection fails the whole run; one retry on connect only.
