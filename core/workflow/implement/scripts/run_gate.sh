#!/usr/bin/env bash
# Run one gate command, keep the full log, print the real exit code and the tail.
# Never masks the exit code behind a pipe.
#
# Usage: run_gate.sh <log-dir> <label> -- <command> [args...]
# Exit:  the exit code of <command> (2 on usage error).
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
set -u
if [ "$#" -lt 4 ] || [ "$3" != "--" ]; then
  echo "usage: $0 <log-dir> <label> -- <command> [args...]" >&2
  exit 2
fi
logdir=$1; label=$2; shift 3
mkdir -p "$logdir"
log="$logdir/$label.log"
start=$(date +%s)
{
  echo "# $(date '+%Y-%m-%d %H:%M:%S %z') $label"
  echo "# cwd: $(pwd)"
  echo "# cmd: $*"
} >"$log"
"$@" >>"$log" 2>&1
code=$?
end=$(date +%s)
echo "# exit=$code seconds=$((end - start))" >>"$log"
if [ "$code" -ne 0 ]; then
  echo "---- $label: last 15 lines ----"
  tail -n 16 "$log" | head -n 15
fi
last=$(grep -v '^# exit=' "$log" | grep -v '^[[:space:]]*$' | tail -n 1)
echo "$label exit=$code seconds=$((end - start)) log=$log"
echo "$label last line: $last"
exit "$code"
