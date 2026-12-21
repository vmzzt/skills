#!/usr/bin/env bash
# Change coupling between top-level modules from git history (Tornhill, Software Design X-Rays).
# Usage: change_coupling.sh <since, e.g. "6 months ago"> [min_count=5] [depth=2]
# depth = number of path segments that identify a module (src/billing -> 2, src/modules/billing -> 3).
# Prints "count moduleA moduleB" for pairs changed in the same commit, most coupled first, and on stderr
# what was measured. Exit 2 with `not covered` when the depth hides the modules (a `modules`, `packages`,
# `crates` or `apps` folder counted as one module) or fewer than 2 modules changed: that is no evidence.
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
set -euo pipefail
[ "$#" -ge 1 ] || { echo "usage: change_coupling.sh <since, e.g. \"6 months ago\"> [min_count=5] [depth=2]" >&2; exit 2; }
since="$1"
min="${2:-5}"
depth="${3:-2}"
for n in "$min" "$depth"; do
  [[ "$n" =~ ^[1-9][0-9]*$ ]] || { echo "bad input: min_count and depth are whole numbers from 1, got '$n'" >&2; exit 2; }
done
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || { echo "bad input: not inside a git work tree" >&2; exit 2; }
git rev-parse -q --verify HEAD >/dev/null || { echo "not covered: the repository has no commit" >&2; exit 2; }
git -c core.quotepath=off log --since="$since" --no-merges --name-only --pretty=format:'@@%H' \
| awk -v d="$depth" -v min="$min" '
  /^@@/ { flush(); commits++; next }
  NF {
    n = split($0, p, "/"); if (n == 1) next
    m = p[1]; for (i = 2; i <= d && i < n; i++) m = m "/" p[i]
    mods[m] = 1; if (!(m in all)) { all[m] = 1; total++ }
    box = p[1]
    for (i = 1; i + 1 < n; i++) {
      if (i > 1) box = box "/" p[i]
      if (i < d && p[i] ~ /^(modules|packages|crates|apps)$/) break  # the depth already names a module
      if (i >= d && p[i] ~ /^(modules|packages|crates|apps)$/ && !((box, p[i + 1]) in child)) {
        child[box, p[i + 1]] = 1; if (++inside[box] == 2) hidden[box] = i + 1
      }
    }
  }
  END {
    flush(); for (k in pair) if (pair[k] >= min) print pair[k], k
    printf "change_coupling: %d commit(s), %d module(s) at depth %d, pairs from %d\n", commits, total, d, min > "/dev/stderr"
    for (b in hidden) { bad = 1; print "not covered: " b " holds modules and was counted as one; use depth " hidden[b] > "/dev/stderr" }
    if (total < 2) { bad = 1; print "not covered: fewer than 2 modules changed; raise the depth or widen <since>" > "/dev/stderr" }
    if (bad) exit 2
  }
  function flush(   a, b, list, c, i, j, t) {
    c = 0; for (a in mods) list[++c] = a
    for (i = 1; i <= c; i++) for (j = i + 1; j <= c; j++) {
      a = list[i]; b = list[j]; if (a > b) { t = a; a = b; b = t }
      pair[a " " b]++
    }
    delete mods
  }' \
| sort -rn
