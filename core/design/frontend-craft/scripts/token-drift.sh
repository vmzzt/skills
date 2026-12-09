#!/usr/bin/env bash
# Count raw design values (hex colors, rgb()/hsl(), px sizes) ADDED by a change outside the tokens files.
# A raw value that should be a token is design drift.
#
# Usage: token-drift.sh --base <ref> [--tokens <path>]... [--max 0] [--ext 'css|scss|ts|tsx|js|jsx|vue|svelte|html|xaml|cs|rs|py']
#   --base   merge base or target branch (diff is base...HEAD plus working tree)
#   --tokens path (file or folder) where raw values are allowed; repeatable
#   --max    allowed number of raw values (default 0)
# Untracked files are not in the diff: stage new files (git add -N) before running.
# Exit 0 when count <= max, 1 otherwise, 2 on bad input.
set -uo pipefail
BASE=""; MAX=0; EXT='css|scss|less|ts|tsx|js|jsx|vue|svelte|html|xaml|razor|cshtml'; TOKENS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --base) BASE="$2"; shift 2 ;;
    --tokens) TOKENS+=("$2"); shift 2 ;;
    --max) MAX="$2"; shift 2 ;;
    --ext) EXT="$2"; shift 2 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
[ -n "$BASE" ] || { echo "missing --base" >&2; exit 2; }
MB=$(git merge-base "$BASE" HEAD 2>/dev/null) || { echo "cannot find merge base with $BASE" >&2; exit 2; }

EXCLUDES=()
for t in "${TOKENS[@]+"${TOKENS[@]}"}"; do EXCLUDES+=(":(exclude)$t"); done

PATTERN='#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)|hsla?\([^)]*\)|\b[0-9]+(\.[0-9]+)?px\b'
COUNT=0
while IFS= read -r line; do
  case "$line" in
    "+++ b/"*) FILE="${line#+++ b/}"; continue ;;
    "+++"*|"---"*) continue ;;
    "+"*)
      [[ "$FILE" =~ \.($EXT)$ ]] || continue
      hits=$(printf '%s\n' "${line#+}" | grep -oE "$PATTERN" | grep -vE '^#[0-9]+$' || true)
      [ -n "$hits" ] || continue
      n=$(printf '%s\n' "$hits" | wc -l)
      COUNT=$((COUNT + n))
      echo "$FILE: $(printf '%s' "$hits" | tr '\n' ' ')| ${line:1:100}"
      ;;
  esac
done < <(git diff "$MB" -U0 --no-color -- . "${EXCLUDES[@]+"${EXCLUDES[@]}"}")

echo "raw design values added outside tokens: $COUNT (allowed: $MAX)"
[ "$COUNT" -le "$MAX" ] || { echo "FAIL: replace raw values with tokens, or add the token to the design system first"; exit 1; }
echo "OK"
