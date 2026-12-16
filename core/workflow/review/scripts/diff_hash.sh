#!/usr/bin/env bash
# Hash of the code state of a worktree against a merge-base: the tree of the base, then every changed,
# added or deleted path with its mode (100644, 100755, 120000 symlink, 160000 submodule) and the
# object of its current content (a submodule: its HEAD, plus the hash of its own edits when dirty; not
# initialized: its gitlink, so a clean submodule at its gitlink hashes the same initialized or not).
# Same value before and after committing the same code; any change of
# content, mode or base gives a new value. A path that cannot be read exits 2 with no hash.
# Every gitlink of the index is listed, and no `ignore` setting (.gitmodules, submodule.<name>.ignore,
# diff.ignoreSubmodules) hides a submodule: the branch never decides what the hash sees.
# Review records and the ship check are bound to it.
# Keep this file identical in review/scripts and ship/scripts.
#
# Usage: diff_hash.sh <worktree> <merge-base-sha>
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
set -uo pipefail
if [ "$#" -ne 2 ]; then
  echo "usage: $0 <worktree> <merge-base-sha>" >&2
  exit 2
fi
wt=$1; mb=$2
git -C "$wt" rev-parse --verify --quiet "$mb^{commit}" >/dev/null || { echo "bad merge-base: $mb" >&2; exit 2; }
tree=$(git -C "$wt" rev-parse --verify --quiet "$mb^{tree}") || { echo "bad merge-base: $mb" >&2; exit 2; }
sha() { if command -v sha256sum >/dev/null; then sha256sum | cut -d' ' -f1; else shasum -a 256 | cut -d' ' -f1; fi; }
entries() {
  printf 'base %s\n' "$tree"
  { git -C "$wt" diff --ignore-submodules=none --no-renames --name-only -z "$mb" || exit 1
    git -C "$wt" ls-files --others --exclude-standard -z || exit 1
    # gitlinks (mode 160000) of the index, whatever the diff settings say
    git -C "$wt" ls-files -s -z | python3 -I -c 'import sys
for e in sys.stdin.buffer.read().split(b"\0"):
    if e.startswith(b"160000 "):
        sys.stdout.buffer.write(e.split(b"\t", 1)[1] + b"\0")' || exit 1
  } | LC_ALL=C sort -zu | while IFS= read -r -d '' f; do
    p="$wt/$f"
    if [ -L "$p" ]; then
      # the target bytes as git stores them (a command substitution would drop a trailing newline)
      mode=120000; obj=$(python3 -I -c 'import os, sys; sys.stdout.buffer.write(os.fsencode(os.readlink(sys.argv[1])))' "$p" \
        | git -C "$wt" hash-object --stdin) || exit 1
    elif [ -d "$p" ]; then
      mode=160000
      top=$(git -C "$p" rev-parse --show-toplevel 2>/dev/null || true)
      if [ -n "$top" ] && [ "$(cd "$top" && pwd -P)" = "$(cd "$p" && pwd -P)" ]; then
        # a submodule runs its HEAD plus any edit in its tree: hash those too (this script, recursively)
        obj=$(git -C "$p" rev-parse --verify HEAD) || exit 1
        if [ -n "$(git -C "$p" status --porcelain --untracked-files=all --ignore-submodules=none)" ]; then
          obj="$obj+$(bash "$0" "$p" "$obj")" || exit 1
        fi
      else
        # not initialized (git worktree add leaves it empty): git -C there answers for the superproject,
        # so the hash takes the gitlink of the index, never that HEAD and never a recursion. No marker:
        # a clean initialized submodule at that gitlink is the same code and gives the same hash
        obj="$(git -C "$wt" ls-files -s -- "$f" | cut -d' ' -f2)" || exit 1
      fi
    elif [ -e "$p" ]; then
      [ -r "$p" ] || exit 1
      if [ -x "$p" ]; then mode=100755; else mode=100644; fi
      obj=$(git -C "$wt" hash-object -- "$f") || exit 1
    else
      printf 'deleted %s\0' "$f"; continue
    fi
    printf '%s %s %s\0' "$mode" "$obj" "$f"
  done
}
out=$(entries | sha) || { echo "diff_hash: cannot read the code state of $wt (path unreadable or git failed)" >&2; exit 2; }
echo "$out"
