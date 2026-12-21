#!/usr/bin/env bash
# pr_drift.sh: measure how far a branch drifted from its base, without touching the working tree.
# Usage: pr_drift.sh <repo-or-worktree> <base-ref> [--head <ref>] [--max-behind N]
# Prints: behind, ahead, conflicting files (git merge-tree), files the base changed that the branch
# also changed (overlap). Exit 0: no action. Exit 1: update now (conflict, overlap, or behind > N).
# Exit 2: usage error. The caller fetches first with the project credential and reads its exit code.
set -u
usage() { sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'; }
[ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ] && { usage; exit 0; }
[ $# -lt 2 ] && { usage >&2; exit 2; }
repo=$1; base=$2; shift 2; head=HEAD; max=20
while [ $# -gt 0 ]; do
  case $1 in --head|--max-behind) [ -n "${2:-}" ] || { echo "$1 needs a value" >&2; exit 2; } ;; esac
  case $1 in
    --head) head=$2; shift 2 ;;
    --max-behind) max=$2; shift 2 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
case $max in ''|*[!0-9]*) echo "--max-behind needs an integer" >&2; exit 2 ;; esac
g() { git -C "$repo" "$@"; }
g rev-parse --verify -q "$base^{commit}" >/dev/null || { echo "base not found: $base" >&2; exit 2; }
g rev-parse --verify -q "$head^{commit}" >/dev/null || { echo "head not found: $head" >&2; exit 2; }
mb=$(g merge-base "$base" "$head") || { echo "no merge-base" >&2; exit 2; }
behind=$(g rev-list --count "$head..$base"); ahead=$(g rev-list --count "$base..$head")
conf=$(g merge-tree --write-tree --name-only --no-messages "$base" "$head" 2>/dev/null | tail -n +2 | sed '/^$/d')
ours=$(g diff --name-only "$mb" "$head" | sort -u)
theirs=$(g diff --name-only "$mb" "$base" | sort -u)
overlap=$(comm -12 <(printf '%s\n' "$ours") <(printf '%s\n' "$theirs") | sed '/^$/d')
echo "merge-base=$mb behind=$behind ahead=$ahead max_behind=$max"
echo "conflicts=$(printf '%s' "$conf" | grep -c .)"; printf '%s\n' "$conf" | sed '/^$/d;s/^/  conflict: /'
echo "overlap=$(printf '%s' "$overlap" | grep -c .)"; printf '%s\n' "$overlap" | sed '/^$/d;s/^/  overlap: /'
if [ -n "$conf" ] || [ -n "$overlap" ] || [ "$behind" -gt "$max" ]; then echo "verdict=UPDATE_NOW"; exit 1; fi
echo "verdict=OK"; exit 0
