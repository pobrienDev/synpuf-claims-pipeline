#!/usr/bin/env bash
# Blocks data files, credentials and machine-specific ids from entering the repo.
#
#   tools/check_sensitive.sh --staged   check what is staged (used by .githooks/pre-commit)
#   tools/check_sensitive.sh --all      check every tracked file (used by CI)
set -uo pipefail

mode=${1:---staged}
case "$mode" in
  --staged|--all) ;;
  *) echo "usage: $0 [--staged|--all]" >&2; exit 64 ;;
esac

cd "$(git rev-parse --show-toplevel)" || exit 70

MAX_BYTES=$((2 * 1024 * 1024))
fail=0
block() { printf 'BLOCKED  %s\n' "$1" >&2; fail=1; }

list_files() {
  if [ "$mode" = --staged ]; then
    git diff --cached --name-only --diff-filter=ACMR -z
  else
    git ls-files -z
  fi
}

file_size() {
  if [ "$mode" = --staged ]; then
    git cat-file -s ":$1" 2>/dev/null || echo 0
  elif [ -f "$1" ]; then
    wc -c < "$1" | tr -d ' '
  else
    echo 0
  fi
}

# ---- 1. File paths, types and sizes ---------------------------------------
while IFS= read -r -d '' f; do
  lower=$(printf '%s' "$f" | tr '[:upper:]' '[:lower:]')
  base=${lower##*/}

  case "$lower" in
    data/*|*/data/*|runs/*) block "$f  (data/run output directory)" ;;
  esac

  case "$base" in
    .env.example) ;;
    _authinfo|.authinfo|*.authinfo|.netrc|sascfg_personal.py|.env|.env.*|credentials*.json|secrets*.yml|secrets*.yaml|*.local.yaml|*.local.yml)
      block "$f  (credential or machine-specific config file)" ;;
  esac

  case "$base" in
    *.sas7bdat|*.sas7bcat|*.sas7bndx|*.xpt|*.zip|*.pem|*.key|*.p12|*.pfx|*.log|*.lst)
      block "$f  (data, key or log file type)" ;;
    *.csv)
      case "$lower" in
        tests/fixtures/*) ;;
        *) block "$f  (CSV outside tests/fixtures/)" ;;
      esac ;;
  esac

  size=$(file_size "$f")
  if [ "$size" -gt "$MAX_BYTES" ]; then
    block "$f  (${size} bytes, over 2 MB limit)"
  fi
done < <(list_files)

# ---- 2. File content -------------------------------------------------------
added=""
if [ "$mode" = --staged ]; then
  added=$(git diff --cached -U0 --no-color --diff-filter=ACMR | grep -E '^\+' | grep -vE '^\+\+\+ ' || true)
fi

find_hits() { # $1 = extended regex, $2 = optional extra grep flag
  if [ "$mode" = --staged ]; then
    printf '%s\n' "$added" | grep -nE ${2:-} -e "$1" || true
  else
    git grep -nIE ${2:-} -e "$1" || true
  fi
}

scan() { # $1 = label, $2 = extended regex, $3 = optional extra grep flag
  local hits
  hits=$(find_hits "$2" "${3:-}")
  if [ -n "$hits" ]; then
    block "$1"
    printf '%s\n' "$hits" | cut -c1-80 | sed 's/^/           /' >&2
  fi
}

scan "GitHub token"            'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}'
scan "AWS access key id"       'AKIA[0-9A-Z]{16}'
scan "private key block"       '-----BEGIN [A-Z ]*PRIVATE KEY-----'
scan "authinfo-style login"    'user[[:space:]]+[^[:space:]]+[[:space:]]+password[[:space:]]+[^[:space:]]+' -i
scan "hard-coded secret value" "(password|passwd|secret|api[_-]?key|token)[[:space:]]*[:=][[:space:]]*['\"][^'\"]{8,}['\"]" -i

# Real ODA home paths are /home/u + digits; only the all-zero placeholder is allowed.
oda=$(find_hits '/home/u[0-9]{5,}' | grep -oE '/home/u[0-9]{5,}' | grep -vE '^/home/u0+$' || true)
if [ -n "$oda" ]; then
  block "real ODA home path (use the /home/u00000000 placeholder; put the real one in config/*.local.yaml)"
fi

if [ "$fail" -ne 0 ]; then
  printf '\nStopped: sensitive or disallowed content found. Remove or unstage it and retry.\n' >&2
  exit 1
fi
exit 0
