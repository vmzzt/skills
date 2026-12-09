#!/usr/bin/env bash
# Create the next decision record ADR-NNN-<slug>.md in a folder and append its line to INDEX.md.
#
# Usage: new_record.sh <decisions-dir> "<title>" [--supersedes NNN]
# Prints the path of the new file. Exit 2 on usage error, 1 if the target exists.
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
set -u
if [ "$#" -lt 2 ]; then
  echo "usage: $0 <decisions-dir> \"<title>\" [--supersedes NNN]" >&2
  exit 2
fi
dir=$1; title=$2; shift 2
sup=""
if [ "$#" -gt 0 ]; then
  [ "$1" = "--supersedes" ] && [ "$#" -eq 2 ] || { echo "bad option: $*" >&2; exit 2; }
  sup=$(printf '%03d' "$((10#$2))")
fi
case "$title" in *$'\xe2\x80\x94'*) echo "title has an em dash; rewrite it" >&2; exit 2 ;; esac
mkdir -p "$dir"

last=$(ls "$dir" 2>/dev/null | sed -nE 's/^ADR-([0-9]{3,})-.*\.md$/\1/p' | sort -n | tail -n 1)
next=$(printf '%03d' "$(( ${last:+10#$last} + 1 ))")
slug=$(printf '%s' "$title" | iconv -f utf-8 -t ascii//TRANSLIT 2>/dev/null | tr '[:upper:]' '[:lower:]' \
  | sed -E 's/[^a-z0-9]+/-/g; s/^-+|-+$//g' | cut -c1-60)
[ -n "$slug" ] || slug="decision"
file="$dir/ADR-$next-$slug.md"
[ -e "$file" ] && { echo "exists: $file" >&2; exit 1; }
today=$(date +%Y-%m-%d)

cat >"$file" <<EOF
---
adr: $next
title: $title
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
  old=$(ls "$dir"/ADR-"$sup"-*.md 2>/dev/null | head -n 1)
  if [ -z "$old" ]; then
    echo "warning: ADR-$sup not found; supersede link not written" >&2
  else
    sed -i.prev -E "s/^status: .*/status: superseded by ADR-$next/" "$old" && rm -f "$old.prev"
    sed -i.prev -E "s/^origin:.*$/origin: supersedes ADR-$sup/" "$file" && rm -f "$file.prev"
    sed -i.prev -E "s/^(\| \[ADR-$sup\][^|]*\|[^|]*\|) [^|]* \|/\1 superseded by ADR-$next |/" "$index" && rm -f "$index.prev"
  fi
fi
echo "$file"
