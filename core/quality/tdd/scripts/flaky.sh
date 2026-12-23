#!/usr/bin/env bash
# Run a test command N times and report how many runs failed.
# Usage: flaky.sh [-n 10] [-t 600] -- <test command ...>
#   -n  number of runs (default 10)
#   -t  timeout per run in seconds (default 600)
# Exit 2 when the command cannot run (not found, not executable): that is no rate.
# Exit 0 only if all runs pass. Every run log stays in a temp dir; failed ones are printed.
set -uo pipefail
N=10; T=600
while [ $# -gt 0 ]; do
  case "$1" in -n|-t) [ $# -ge 2 ] || { echo "missing value for $1" >&2; exit 2; } ;; esac
  case "$1" in
    -n) N="$2"; shift 2 ;;
    -t) T="$2"; shift 2 ;;
    --) shift; break ;;
    -h|--help) sed -n '2,7p' "$0"; exit 0 ;;
    -*) echo "unknown option: $1" >&2; exit 2 ;;
    *) break ;;
  esac
done
[ $# -gt 0 ] || { echo "missing test command after --" >&2; exit 2; }
case "$N" in ''|*[!0-9]*) echo "-n must be a positive integer: $N" >&2; exit 2 ;; esac
case "$T" in ''|*[!0-9]*) echo "-t must be a positive integer (seconds): $T" >&2; exit 2 ;; esac
[ "$N" -ge 1 ] || { echo "-n must be at least 1" >&2; exit 2; }

LOG_DIR="$(mktemp -d)" || { echo "no temporary folder for the logs (TMPDIR=${TMPDIR:-})" >&2; exit 2; }
FAILED=0
for i in $(seq 1 "$N"); do
  timeout "$T" "$@" >"$LOG_DIR/run-$i.log" 2>&1; rc=$?
  if [ "$i" -eq 1 ] && { [ "$rc" -eq 126 ] || [ "$rc" -eq 127 ]; }; then
    echo "command could not run (exit $rc): $*" >&2; tail -n 3 "$LOG_DIR/run-1.log" >&2; exit 2
  fi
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
