#!/usr/bin/env bash
# Run a test command N times and report how many runs failed.
# Usage: flaky.sh [-n 10] [-t 600] -- <test command ...>
#   -n  number of runs (default 10)
#   -t  timeout per run in seconds (default 600)
# Exit 0 only if all runs pass. Every run log stays in a temp dir; failed ones are printed.
set -uo pipefail
N=10; T=600
while [ $# -gt 0 ]; do
  case "$1" in
    -n) N="$2"; shift 2 ;;
    -t) T="$2"; shift 2 ;;
    --) shift; break ;;
    -h|--help) sed -n '2,6p' "$0"; exit 0 ;;
    *) break ;;
  esac
done
[ $# -gt 0 ] || { echo "missing test command after --" >&2; exit 2; }
case "$N" in ''|*[!0-9]*) echo "-n must be a positive integer: $N" >&2; exit 2 ;; esac
case "$T" in ''|*[!0-9]*) echo "-t must be a positive integer (seconds): $T" >&2; exit 2 ;; esac
[ "$N" -ge 1 ] || { echo "-n must be at least 1" >&2; exit 2; }

LOG_DIR="$(mktemp -d)"; FAILED=0
for i in $(seq 1 "$N"); do
  timeout "$T" "$@" >"$LOG_DIR/run-$i.log" 2>&1; rc=$?
  if [ "$rc" -ne 0 ]; then
    FAILED=$((FAILED+1)); echo "run $i failed (exit $rc): $LOG_DIR/run-$i.log"
  fi
done
PASSED=$((N-FAILED))
echo "$PASSED/$N passed"
[ "$FAILED" -eq 0 ] && exit 0
if [ "$FAILED" -eq "$N" ]; then
  echo "FAILING: $N/$N failed. Not flaky: the test is red every run; debug it, do not count it as intermittent."
else
  echo "FLAKY: $FAILED/$N failed. Find the cause; never add retry or skip."
fi
exit 1
