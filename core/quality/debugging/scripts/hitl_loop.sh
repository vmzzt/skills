#!/usr/bin/env bash
# Structured human-in-the-loop reproduction. Last rung of the feedback-loop ladder: use only when a
# person must click, sign in or look at a device.
#
# Usage:
#   hitl_loop.sh <steps-file> [--out <results.env>]
#
# Steps file, one instruction per line:
#   step <text>              show the instruction, wait for Enter
#   ask <KEY> <question>     show the question, store the answer as KEY
#   # comment                ignored
#
# Example steps file:
#   step Open the app on the test device and sign in with the test account (you type the password).
#   ask ERRORED Press Export. Did an error appear? (y/n)
#   ask ERROR_TEXT Copy the error text, or type none.
#
# Output: KEY=VALUE lines (stdout and --out file) for the agent to read. Never ask the person to type a
# secret: sign-in is a "step", not an "ask". Answers are stored verbatim; values are shell-quoted.
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
set -euo pipefail

steps="${1:-}"
out=""
if [[ "${2:-}" == "--out" ]]; then out="${3:-}"; fi
if [[ -z "$steps" || ! -f "$steps" ]]; then
  echo "usage: hitl_loop.sh <steps-file> [--out <results.env>]" >&2
  exit 2
fi
if ! { : </dev/tty; } 2>/dev/null; then
  echo "hitl_loop.sh needs an interactive terminal (a person answers the prompts)" >&2
  exit 2
fi

declare -a keys=()
declare -A answers=()
n=0
while IFS= read -r line || [[ -n "$line" ]]; do
  n=$((n + 1))
  [[ -z "${line// }" || "$line" =~ ^[[:space:]]*# ]] && continue
  kind="${line%% *}"
  rest="${line#* }"
  case "$kind" in
    step)
      printf '\n>>> %s\n' "$rest"
      read -r -p "    [Enter when done] " _ </dev/tty
      ;;
    ask)
      key="${rest%% *}"
      question="${rest#* }"
      if [[ ! "$key" =~ ^[A-Z][A-Z0-9_]*$ ]]; then
        echo "line $n: key must be UPPER_SNAKE_CASE, got '$key'" >&2
        exit 2
      fi
      printf '\n>>> %s\n' "$question"
      read -r -p "    > " answer </dev/tty
      keys+=("$key")
      answers["$key"]="$answer"
      ;;
    *)
      echo "line $n: unknown kind '$kind' (use step or ask)" >&2
      exit 2
      ;;
  esac
done <"$steps"

printf '\n--- captured ---\n'
{
  for k in "${keys[@]}"; do
    printf '%s=%q\n' "$k" "${answers[$k]}"
  done
} | tee ${out:+"$out"}
