#!/usr/bin/env bash
# Run one gate command, keep the full log, print the real exit code and the tail.
# Never masks the exit code behind a pipe.
#
# Usage: run_gate.sh <log-dir> <label> -- <command> [args...]
#        <command> is one program: a shell line (&&, |, ;, VAR=x) goes as bash -eo pipefail -c '<line>'.
# Exit:  the exit code of <command> (2 on usage error or a log that cannot be written: nothing ran).
# Last line: `Active item: <id> <title>`, the item marked `- [>]` in QUEUE.md (or $QUEUE_FILE), when there is one.
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
set -u
if [ "$#" -lt 4 ] || [ "$3" != "--" ]; then
  echo "usage: $0 <log-dir> <label> -- <command> [args...]" >&2
  exit 2
fi
logdir=$1; label=$2; shift 3
log="$logdir/$label.log"
if ! { mkdir -p "$logdir" && : >"$log"; } 2>/dev/null; then
  echo "$0: cannot write $log; the command did not run" >&2
  exit 2
fi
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
# Re-anchor after a compaction: the marked item of the queue is the LAST line printed.
queue=${QUEUE_FILE:-QUEUE.md}
if [ -r "$queue" ]; then
  active=$(grep -m1 -E '^[-*] \[>\] ' "$queue" | sed -E 's/^[-*] \[>\] //')
  [ -n "$active" ] && echo "Active item: $active"
fi
exit "$code"
