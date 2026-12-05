always create pull request and ask me to approve merge.

if something is wrong, one line for what you think it is, one line for what you tried and then try to fix it.

give me options to pick from when you need a human decision.

always state what effort to be on before we continue on to the next task.

if you notice something that needs to be added as instruction then add it to claude.md



never commit sensitive data: credentials, data files, SAS logs, run outputs or the real ODA user id. never get past the commit guard with `git add -f` or `--no-verify`, and never weaken it without asking.

after a fresh clone, run `git config core.hooksPath .githooks` to switch the commit guard on.

the real ODA home path goes in `config/*.local.yaml` (gitignored). committed files use the `/home/u00000000` placeholder.

commit with the GitHub noreply email, never a personal address.

the SynPUF Claims Pipeline Plan PDF is the project reference. follow it, and say so when something deviates from it.

before opening a pull request, run all four checks locally and report the results: `bash tools/check_sensitive.sh --all`, `ruff check .`, `pytest -q`, `python tools/sas_lint.py sas/`.

the guard's rules live in `tools/check_sensitive.sh` only; the pre-commit hook and CI both call it, so change rules there and nowhere else.

`docs/kpis.md` is the source of truth for KPI logic. change a definition there first, then the code; the SAS and pandas sides follow the text, never each other.

if no CI run has started about three minutes after opening or updating a pull request, close and reopen the pull request to re-trigger it, and say that you did.
