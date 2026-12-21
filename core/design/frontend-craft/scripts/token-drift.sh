#!/usr/bin/env bash
# Count raw design values (hex colors, rgb(), hsl(), oklch() and the like, px sizes) ADDED by a change outside the tokens files.
# A raw value that should be a token is design drift.
#
# Usage: token-drift.sh --base <ref> [--tokens <path>]... [--max 0] [--ext 'css|scss|ts|tsx|js|jsx|vue|svelte|html|xaml|cs|rs|py']
#   --base   merge base or target branch (diff is base...HEAD plus working tree)
#   --tokens repository-root-relative path (file or folder) where raw values are allowed; repeatable
#   --max    allowed number of raw values (default 0)
# Not counted: a 1 px border and the condition of @media, @container and @custom-media (var() does not work there).
# Untracked files are not in the diff: exit 2 names them; run git add -N on them and measure again.
# Exit 0 when count <= max, 1 otherwise, 2 on bad input.
set -uo pipefail
BASE=""; MAX=0; EXT='css|scss|less|ts|tsx|js|jsx|vue|svelte|html|xaml|razor|cshtml'; TOKENS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --base|--tokens|--max|--ext)
      [ "$#" -gt 1 ] && [ -n "$2" ] || { echo "missing value for $1" >&2; exit 2; }
      ;;
  esac
  case "$1" in
    --base) BASE="$2"; shift 2 ;;
    --tokens) TOKENS+=("$2"); shift 2 ;;
    --max) MAX="$2"; shift 2 ;;
    --ext) EXT="$2"; shift 2 ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
[ -n "$BASE" ] || { echo "missing --base" >&2; exit 2; }
[[ "$MAX" =~ ^[0-9]+$ ]] || { echo "--max must be a nonnegative integer" >&2; exit 2; }
git_vars=$(git rev-parse --local-env-vars) || exit 2
for var in $git_vars; do unset "$var"; done
root=$(git rev-parse --show-toplevel) || exit 2
cd "$root" || exit 2
base_sha=$(git --no-replace-objects rev-parse --verify --end-of-options "$BASE^{commit}" 2>/dev/null) ||
  { echo "token-drift: invalid base" >&2; exit 2; }
MB=$(git --no-replace-objects merge-base "$base_sha" HEAD 2>/dev/null) || { echo "cannot find merge base with $BASE" >&2; exit 2; }

# Ignore index flags only by refusing the verdict. Git's worktree diff can omit their paths.
if ! git ls-files -v -z | {
  hidden=0
  while IFS= read -r -d '' entry; do
    case "$entry" in 'S '*|[a-z]' '*) hidden=1 ;; esac
  done
  [ "$hidden" -eq 0 ]
}; then
  echo "token-drift: could not verify index paths (assume-unchanged or skip-worktree)" >&2
  exit 2
fi

EXCLUDES=()
for t in "${TOKENS[@]+"${TOKENS[@]}"}"; do EXCLUDES+=(":(top,exclude,literal)$t"); done

others=$(git ls-files --others --exclude-standard -- . "${EXCLUDES[@]}") || { echo "token-drift: git ls-files failed" >&2; exit 2; }
others=$(grep -E "\.($EXT)\"?$" <<<"$others")
[ -z "$others" ] || { printf 'token-drift: new files are not measured yet; run git add -N on each and run again (ignore or remove what is not part of the change):\n%s\n' "$others" >&2; exit 2; }

PATTERN='#[0-9a-fA-F]{3,8}\b|(rgba?|hsla?|\bhwb)\([^)]*\)|\b(ok)?(lab|lch)\((from |var\(|[0-9.])[^)]*\)|\bcolor\([a-z][a-z0-9-]* [^)]*\)|\b[0-9]+(\.[0-9]+)?px\b'
SIDE='(-?(top|right|bottom|left|block|inline)(-?(start|end))?)?(-?width)?'
ALLOWED="s/@(media|container|custom-media)[^{;]*//g; s/(\bborder$SIDE[\"']?: *[\"'\`]?)1px\b/\1/Ig"
# an all-digit #123 is a color in a stylesheet, in a "property: value;" or inside quotes, an issue number anywhere else
DECLARATION='(^|[{;[:space:]])[a-z-]+: *[^;:]*#[0-9]{3,8}[^;:]*;'
ISSUE="s/(^|[^\"'\`])#[0-9]+\b/\1/g"
patch=$(git --no-replace-objects -c core.fsmonitor=false diff \
  --no-relative --no-renames --no-textconv --no-ext-diff --text --no-color --src-prefix=a/ --dst-prefix=b/ -U0 "$MB" -- . "${EXCLUDES[@]}") ||
  { echo "token-drift: git diff failed" >&2; exit 2; }

COUNT=0
FILE=""; in_hunk=0
while IFS= read -r line; do
  case "$line" in
    "diff --git "*) FILE=""; in_hunk=0 ;;
    "@@"*) in_hunk=1 ;;
    "+"*)
      if [ "$in_hunk" = 0 ]; then
        [[ "$line" == "+++ "* ]] && FILE="${line#+++ }"
        continue
      fi
      [[ "${FILE%$'\t'}" =~ \.($EXT)\"?$ ]] || continue
      drop="$ISSUE"
      [[ "${FILE%$'\t'}" =~ \.(css|scss|less)\"?$ || "${line#+}" =~ $DECLARATION ]] && drop='s#/\*[^*]*\*/##g; s#(^|[[:space:]])//.*##; s#^[[:space:]]*\*[^{;]*$##'
      clean=$(printf '%s\n' "${line#+}" | sed -E "$ALLOWED; $drop") || { echo "token-drift: sed failed; nothing was measured" >&2; exit 2; }
      hits=$(printf '%s\n' "$clean" | grep -oE "$PATTERN" || true)
      [ -n "$hits" ] || continue
      n=$(printf '%s\n' "$hits" | wc -l)
      COUNT=$((COUNT + n))
      echo "$FILE: $(printf '%s' "$hits" | tr '\n' ' ')| ${line:1:100}"
      ;;
  esac
done <<<"$patch"

echo "raw design values added outside tokens: $COUNT (allowed: $MAX)"
[ "$COUNT" -le "$MAX" ] || { echo "FAIL: replace raw values with tokens, or add the token to the design system first"; exit 1; }
echo "OK"
