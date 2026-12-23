#!/usr/bin/env bash
# Find the commit that introduced a bug, using tags as known-good candidates.
# Runs in a temporary detached worktree; the current checkout is never touched.
#
# Usage: bisect-tags.sh --test "<cmd>" [--bad <ref>] [--good <ref>] [--pattern 'v*'] [--max-tags 20]
#   --test    command run at the worktree root; exit 0 = good, 1-124 = bad, 125 = skip (cannot test);
#             126 and 127 (command not executable or not found) never observe the bug: skip.
#             The worktree is reset to the commit after each run (tracked and untracked, not ignored files)
#   --bad     ref where the bug exists (default HEAD)
#   --good    ref known good; if absent, tags matching --pattern are tried from newest to oldest
#   --pattern tag glob (default '*'); --max-tags how many tags to try (default 20)
# Output: tag table, first bad commit, bisect log path, and the command to remove the worktree.
# Both ends are run first: the test must fail (1-124) at --bad and pass at --good, else ABORT.
# Exit 0 only when git bisect converged on one commit; 1 when it did not (only skipped commits left).
set -uo pipefail
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE   # set inside a git hook: they would aim the reset at the caller's index
TEST_CMD=""; BAD="HEAD"; GOOD=""; PATTERN="*"; MAX=20
while [ $# -gt 0 ]; do
  case "$1" in --test|--bad|--good|--pattern|--max-tags) [ $# -ge 2 ] || { echo "missing value for $1" >&2; exit 2; } ;; esac
  case "$1" in
    --test) TEST_CMD="$2"; shift 2 ;;
    --bad) BAD="$2"; shift 2 ;;
    --good) GOOD="$2"; shift 2 ;;
    --pattern) PATTERN="$2"; shift 2 ;;
    --max-tags) MAX="$2"; shift 2 ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
[ -n "$TEST_CMD" ] || { echo "missing --test" >&2; exit 2; }
case "$MAX" in ''|*[!0-9]*|0) echo "--max-tags must be a positive integer: $MAX" >&2; exit 2 ;; esac
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || { echo "not a git work tree" >&2; exit 2; }
BAD_SHA=$(git rev-parse --verify "$BAD^{commit}") || exit 2

WT="$(mktemp -d)" || { echo "no temporary folder for the worktree (TMPDIR=${TMPDIR:-})" >&2; exit 2; }
WT="$WT/bisect"
git worktree add --quiet --detach "$WT" "$BAD_SHA" || exit 2
LOG="$(dirname "$WT")/runs.log"
echo "worktree: $WT"
# Every exit path, including the aborts, tells how to remove the throwaway worktree (removal is a
# separate command the caller runs after reading the path).
trap 'echo "remove the worktree when done: git worktree remove --force $WT"' EXIT

# the test as git bisect runs it: 126 or 127 mean the command could not run, so "cannot test" (125). A run
# that rewrote a lockfile or left a file behind would block the next checkout, so the tree is reset
export TEST_CMD
RUN_TEST='bash -c "$TEST_CMD"; rc=$?; git reset --quiet --hard; git clean -fdq; if [ "$rc" = 126 ] || [ "$rc" = 127 ]; then exit 125; fi; exit "$rc"'
run_at() { # $1 ref -> exit code of the test at that ref (125 when the ref cannot be checked out)
  echo "== $1" >>"$LOG"
  git -C "$WT" checkout --quiet --detach "$1" >>"$LOG" 2>&1 || { echo 125; return; }
  ( cd "$WT" && bash -c "$RUN_TEST" ) >>"$LOG" 2>&1
  echo $?
}

code=$(run_at "$BAD_SHA")
echo "bad  $BAD ($BAD_SHA): exit $code; last lines of its output (is this the reported symptom?):"
grep . "$LOG" | tail -n 15 | sed 's/^/  | /'
if [ "$code" = 0 ]; then echo "ABORT: test passes at --bad; the bug is not reproduced by this command."; exit 1; fi
if [ "$code" = 125 ] || [ "$code" -gt 127 ]; then
  echo "ABORT: test cannot run at --bad (exit $code); the bug must be observed there, never assumed."; exit 1
fi

if [ -z "$GOOD" ]; then
  echo; echo "| tag | exit | verdict |"; echo "|---|---|---|"
  n=0
  for t in $(git tag --merged "$BAD_SHA" --sort=-v:refname -l "$PATTERN"); do
    n=$((n+1)); [ "$n" -le "$MAX" ] || break
    c=$(run_at "$t")
    case "$c" in 0) v=good ;; 125) v=skip ;; *) v=bad ;; esac
    echo "| $t | $c | $v |"
    if [ "$c" = 0 ]; then GOOD="$t"; break; fi
  done
  [ -n "$GOOD" ] || { echo "No good tag found in the last $MAX tags. Read the output of the runs first: a test file or module"
    echo "missing at the old commits reads as bad everywhere. Else widen --max-tags or pass --good <ref>."
    echo "test output: $LOG"; exit 1; }
fi
GOOD_SHA=$(git rev-parse --verify "$GOOD^{commit}") || exit 2
gcode=$(run_at "$GOOD_SHA")  # an explicit --good is run too: both ends are observed, never assumed
echo; echo "good $GOOD ($GOOD_SHA): exit $gcode"
if [ "$gcode" != 0 ]; then echo "ABORT: test does not pass at --good (exit $gcode); pick a ref where it passes."; exit 1; fi

cd "$WT" || exit 2
git bisect start "$BAD_SHA" "$GOOD_SHA" >/dev/null || { echo "bisect start failed"; exit 2; }
git bisect run bash -c "$RUN_TEST" >"$LOG.run" 2>&1; run_rc=$?
cat "$LOG.run" >>"$LOG"
# A first bad commit exists only when git converged: exit 0 and "is the first bad commit". Only skipped
# candidates left (exit 125 = cannot test) or an error is inconclusive, never the --bad ref read back.
FIRST=""
if [ "$run_rc" = 0 ] && grep -Eq "is the first '?bad'? commit" "$LOG.run"; then
  FIRST=$(git rev-parse --verify --quiet refs/bisect/bad)
fi
git bisect log > "$(dirname "$WT")/bisect.log"
git bisect reset >/dev/null 2>&1
echo
if [ -n "$FIRST" ]; then
  echo "first bad commit: $(git log -1 --format='%h %s (%ad)' --date=short "$FIRST")"
  echo "tags containing it: $(git tag --contains "$FIRST" -l "$PATTERN" --sort=v:refname | head -n 3 | tr '\n' ' ')"
else
  echo "bisect did not converge (only skipped commits left, or an error); no first bad commit; see $LOG"
  # the skipped candidates, or else the end of what git bisect said (the error)
  grep -A20 "only 'skip'ped commits left" "$LOG.run" | head -n 12 || { echo "git bisect run exit $run_rc:"; tail -n 12 "$LOG.run"; }
  echo "bisect log: $(dirname "$WT")/bisect.log | test output: $LOG"
  exit 1
fi
echo "bisect log: $(dirname "$WT")/bisect.log | test output: $LOG"
