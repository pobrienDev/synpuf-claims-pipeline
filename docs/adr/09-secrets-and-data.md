# ADR-09: Secrets and data handling

Status: Accepted (December 2026)

## Decision

ODA credentials live only in the saspy authinfo file in the developer's home directory. `data/`, `runs/`, SAS logs and any `.sas7bdat` files are gitignored. A download script rebuilds data from CMS.

## Why

Secrets and data stay out of the repo, and the repo stays small and clean.

## Rejected

Committing data (large, pointless); env vars in a `.env` file (easy to leak).

## Trade-off

Anyone reproducing it needs their own free ODA account.

## Implementation notes

Enforced by `.gitignore` and `tools/check_sensitive.sh`, which runs as a pre-commit hook and in CI. The real ODA home path (it contains the account id) goes in the gitignored `config/pipeline.local.yaml`; committed files use the `/home/u00000000` placeholder. Run manifests under `runs/` stay untracked until they are confirmed free of account ids.
