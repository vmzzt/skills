#!/usr/bin/env bash
# Change coupling between top-level modules from git history (Tornhill, Software Design X-Rays).
# Usage: change_coupling.sh <since, e.g. "6 months ago"> [min_count=5] [depth=2]
# depth = number of path segments that identify a module (src/billing -> 2).
# Prints "count moduleA moduleB" for pairs changed in the same commit, most coupled first.
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
set -euo pipefail
[ "$#" -ge 1 ] || { echo "usage: change_coupling.sh <since, e.g. \"6 months ago\"> [min_count=5] [depth=2]" >&2; exit 2; }
since="$1"
min="${2:-5}"
depth="${3:-2}"
git rev-parse --is-inside-work-tree >/dev/null
git log --since="$since" --no-merges --name-only --pretty=format:'@@%H' \
| awk -v d="$depth" -v min="$min" '
  /^@@/ { flush(); next }
  NF { n = split($0, p, "/"); if (n == 1) next; m = p[1]; for (i = 2; i <= d && i < n; i++) m = m "/" p[i]; mods[m] = 1 }
  END { flush(); for (k in pair) if (pair[k] >= min) print pair[k], k }
  function flush(   a, b, list, c, i, j) {
    c = 0; for (a in mods) list[++c] = a
    for (i = 1; i <= c; i++) for (j = i + 1; j <= c; j++) {
      a = list[i]; b = list[j]; if (a > b) { t = a; a = b; b = t }
      pair[a " " b]++
    }
    delete mods
  }' \
| sort -rn
