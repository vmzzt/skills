#!/usr/bin/env bash
# List every consumer of one or more names (symbol, route, env var, file path) in a repo,
# grouped by kind, as "kind<TAB>file:line<TAB>text". Read-only.
#
# Usage: find_consumers.sh <repo-dir> <name> [<name> ...]
# Exit: 0 with hits, 1 with no hits, 2 on usage error.
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
set -u
if [ "$#" -lt 2 ] || [ ! -d "$1" ]; then
  echo "usage: $0 <repo-dir> <name> [<name> ...]" >&2
  exit 2
fi
repo=$1; shift

classify() {
  case "$1" in
    *.test.*|*.spec.*|*_test.*|*_spec.rb|test_*|*/test_*.py|test/*|tests/*|__tests__/*|*/test/*|*/tests/*|*/__tests__/*|*Tests/*) echo test ;;
    .github/*|.gitlab-ci*|*/.github/*|Jenkinsfile|azure-pipelines*|.circleci/*) echo ci ;;
    *Dockerfile*|*docker-compose*|*compose.y*ml|.devcontainer/*) echo build ;;
    *k8s/*|*kustomiz*|*helm/*|*charts/*|*terraform/*|*.tf|vercel.json|*deploy*|*manifests/*) echo deploy ;;
    *Makefile|*.sh|*.ps1|*.bat|*.cmd|scripts/*|*/scripts/*|package.json|pyproject.toml|Cargo.toml|*.csproj) echo scripts ;;
    README*|*/README*|docs/*|*/docs/*|*.md|CONTRIBUTING*) echo docs ;;
    *.env*|*.yaml|*.yml|*.toml|*.ini|*.json|*.config.*) echo config ;;
    *) echo code ;;
  esac
}

tmp=$(mktemp) || { echo "no temporary folder for the hits (TMPDIR=${TMPDIR:-})" >&2; exit 2; }
trap 'rm -f "$tmp"' EXIT
for name in "$@"; do
  if git -C "$repo" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    git -C "$repo" grep --untracked -n -I -F -e "$name" -- . ':!*.lock' ':!*lock.json' ':!*.min.*' >>"$tmp"
  else
    grep -rnIF --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=dist \
      --exclude-dir=target --exclude-dir=.venv --exclude='*.lock' -e "$name" "$repo" \
      | sed "s#^$repo/##" >>"$tmp"
  fi
done

if [ ! -s "$tmp" ]; then
  echo "no hits for: $*"
  exit 1
fi

sort -u "$tmp" | while IFS= read -r line; do
  file=${line%%:*}
  rest=${line#*:}
  lineno=${rest%%:*}
  text=${rest#*:}
  printf '%s\t%s:%s\t%s\n' "$(classify "$file")" "$file" "$lineno" "$(printf '%s' "$text" | sed 's/^[[:space:]]*//' | cut -c1-160)"
done | sort -t$'\t' -k1,1 -k2,2

echo "---"
cut -f1 <(sort -u "$tmp" | while IFS= read -r l; do classify "${l%%:*}"; done) | sort | uniq -c | awk '{printf "%s: %s\n", $2, $1}'
exit 0
