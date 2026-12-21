#!/usr/bin/env bash
# Create the next decision record ADR-NNN-<slug>.md in a folder and append its line to INDEX.md.
# --supersedes only links the proposal (origin: supersedes ADR-NNN); the record in force is untouched.
# --accept NNN, after the owner or the team closed it: status accepted, and the record it supersedes
# becomes "superseded by ADR-NNN", in the files and in INDEX.md. Refused (exit 1, nothing written) when
# the record it supersedes is missing or no longer accepted (another successor won first).
# A number that names two files (parallel branches) is refused: renumber the newer one first.
#
# Usage: new_record.sh <decisions-dir> "<title>" [--supersedes NNN]
#        new_record.sh <decisions-dir> --accept NNN
# Prints the path of the new (or accepted) file. Exit 2 on usage error (a title with a pipe, a line break or an
# em dash too), 1 if the target exists, or the record to accept or to supersede is missing, ambiguous or, to
# accept, not proposed. Nothing is written on exit 1 or 2.
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
set -u
if [ "$#" -lt 2 ]; then
  echo "usage: $0 <decisions-dir> \"<title>\" [--supersedes NNN]" >&2
  exit 2
fi
dir=$1; title=$2; shift 2
setcell() {  # setcell <index> <NNN> <status>: the Status cell of the index line of ADR-NNN
  sed -i.prev -E "s/^(\| \[ADR-$2\][^|]*\|[^|]*\|) [^|]* \|/\1 $3 |/" "$1" && rm -f "$1.prev"
}
record() {  # record <NNN>: the one file of ADR-NNN; exit 1 when there is none or more than one
  local found; found=$(ls "$dir"/ADR-"$1"-*.md 2>/dev/null)
  [ -n "$found" ] || { echo "ADR-$1 not found in $dir; nothing written" >&2; return 1; }
  [ "$(printf '%s\n' "$found" | wc -l)" -eq 1 ] || {
    echo "ADR-$1 names more than one file in $dir; renumber the newer one first; nothing written" >&2; return 1; }
  printf '%s\n' "$found"
}
if [ "$title" = "--accept" ]; then
  [ "$#" -eq 1 ] && [[ "$1" =~ ^[0-9]+$ ]] || { echo "usage: $0 <decisions-dir> --accept NNN" >&2; exit 2; }
  n=$(printf '%03d' "$((10#$1))")
  file=$(record "$n") || exit 1
  grep -q '^status: proposed$' "$file" || { echo "ADR-$n is not proposed: $(grep '^status:' "$file")" >&2; exit 1; }
  # every check before any write: the record it supersedes must exist and still be in force
  sup=$(sed -nE 's/^origin: supersedes ADR-([0-9]{3,}).*/\1/p' "$file" | head -n 1)
  old=""
  if [ -n "$sup" ]; then
    old=$(record "$sup") || exit 1
    grep -q '^status: accepted$' "$old" || {
      echo "ADR-$sup is not in force ($(grep '^status:' "$old")); ADR-$n would leave two decisions accepted:" \
           "write a proposal that supersedes the record in force" >&2; exit 1; }
  fi
  sed -i.prev -E "s/^status: .*/status: accepted/" "$file" && rm -f "$file.prev"
  [ -f "$dir/INDEX.md" ] && setcell "$dir/INDEX.md" "$n" accepted
  if [ -n "$old" ]; then
    sed -i.prev -E "s/^status: .*/status: superseded by ADR-$n/" "$old" && rm -f "$old.prev"
    [ -f "$dir/INDEX.md" ] && setcell "$dir/INDEX.md" "$sup" "superseded by ADR-$n"
  fi
  echo "$file"
  exit 0
fi
sup=""
if [ "$#" -gt 0 ]; then
  [ "$1" = "--supersedes" ] && [ "$#" -eq 2 ] && [[ "$2" =~ ^[0-9]+$ ]] || {
    echo "bad option: $* (expected --supersedes NNN)" >&2; exit 2; }
  sup=$(printf '%03d' "$((10#$2))")
  record "$sup" >/dev/null || exit 1
fi
case "$title" in *$'\xe2\x80\x94'*) echo "title has an em dash; rewrite it" >&2; exit 2 ;; esac
case "$title" in *'|'*|*$'\n'*) echo "title has a pipe or a line break; rewrite it" >&2; exit 2 ;; esac
mkdir -p "$dir" 2>/dev/null || { echo "cannot create folder: $dir" >&2; exit 2; }
quoted=$(printf '%s' "$title" | sed 's/\\/\\\\/g; s/"/\\"/g')   # the title is data: a colon or a # never breaks the YAML

last=$(ls "$dir" 2>/dev/null | sed -nE 's/^ADR-([0-9]{3,})-.*\.md$/\1/p' | sort -n | tail -n 1)
next=$(printf '%03d' "$(( ${last:+10#$last} + 1 ))")
slug=$(printf '%s' "$title" | LC_ALL=C.UTF-8 iconv -f utf-8 -t ascii//TRANSLIT 2>/dev/null | tr '[:upper:]' '[:lower:]' \
  | sed -E 's/[^a-z0-9]+/-/g; s/^-+|-+$//g' | cut -c1-60)
[ -n "$slug" ] || slug="decision"
file="$dir/ADR-$next-$slug.md"
[ -e "$file" ] && { echo "exists: $file" >&2; exit 1; }
today=$(date +%Y-%m-%d)

cat >"$file" <<EOF
---
adr: $next
title: "$quoted"
status: proposed
date: $today
decided_by: []
repos: []
tags: [adr]
origin:
---

# ADR-$next: $title

## Context

## Decision

## Alternatives considered

| Alternative | Why not | Source |
|---|---|---|

## Consequences

- Positive:
- Negative and costs:
- Invariant and guarding test:

## How to reopen
EOF

index="$dir/INDEX.md"
if [ ! -f "$index" ]; then
  printf '# Decision records\n\n| ADR | Title | Status | Date | Repos |\n|---|---|---|---|---|\n' >"$index"
fi
printf '| [ADR-%s](ADR-%s-%s.md) | %s | proposed | %s | |\n' "$next" "$next" "$slug" "$title" "$today" >>"$index"

if [ -n "$sup" ]; then
  # the record in force stays as it is until --accept $next
  sed -i.prev -E "s/^origin:.*$/origin: supersedes ADR-$sup/" "$file" && rm -f "$file.prev"
fi
echo "$file"
