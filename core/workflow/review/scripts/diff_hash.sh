#!/usr/bin/env bash
# Hash of the code state of a worktree against a merge-base: every changed, added or deleted path
# with the blob hash of its current content. Same value before and after committing the same code;
# any code change gives a new value. Review records and the ship check are bound to it.
# Keep this file identical in review/scripts and ship/scripts.
#
# Usage: diff_hash.sh <worktree> <merge-base-sha>
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
set -u
if [ "$#" -ne 2 ]; then
  echo "usage: $0 <worktree> <merge-base-sha>" >&2
  exit 2
fi
wt=$1; mb=$2
git -C "$wt" rev-parse --verify --quiet "$mb^{commit}" >/dev/null || { echo "bad merge-base: $mb" >&2; exit 2; }
sha() { if command -v sha256sum >/dev/null; then sha256sum | cut -d' ' -f1; else shasum -a 256 | cut -d' ' -f1; fi; }
{
  git -C "$wt" diff --no-renames --name-only "$mb"
  git -C "$wt" ls-files --others --exclude-standard
} | LC_ALL=C sort -u | while IFS= read -r f; do
  if [ -e "$wt/$f" ]; then
    printf '%s %s\n' "$f" "$(git -C "$wt" hash-object -- "$f")"
  else
    printf '%s deleted\n' "$f"
  fi
done | sha
