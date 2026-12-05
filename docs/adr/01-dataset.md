# ADR-01: Dataset: CMS DE-SynPUF, Sample 1

Status: Accepted (December 2026)

## Decision

Use Sample 1 of the 2008-2010 DE-SynPUF. Start with the beneficiary, inpatient and outpatient files.

## Why

Public, synthetic, no PHI. CMS designed it so code built on it works on CMS Limited Data Sets, and CMS publishes SAS read-in programs and a codebook for it. Each sample is a linked subset joined by `DESYNPUF_ID`.

## Rejected

Kaggle healthcare sets (not claims-shaped); Synthea (good but FHIR/JSON-first, less SAS-like); real Medicaid data (not available, not appropriate).

## Trade-off

It is Medicare, and it is old (2008-2010). The README says so plainly.
