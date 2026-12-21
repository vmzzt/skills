#!/usr/bin/env bash
# Pre-merge check for an agent tool without Claude Code hooks (Codex and others): run it before every
# `gh pr merge` and merge only on exit 0.
#   1. review seat: the PR has an approved GitHub review, or a comment that starts with APROVADO and
#      carries the seat line of a reviewer transcript that invoked review and did not open the PR
#      (harness/guard.py --check-merge, the same rule the Claude Code hook applies)
#   2. adherence claim: the PR body has "Lane: <lane>[, risk Rn]" and a "Skills used:" line that covers
#      the author chain of that lane (tools/brief.py --check-report; review seats belong to the reviewer).
#      An agent tool with no Skill mechanism leaves no transcript the benchmark reads, so its claim in the
#      PR body is what is checked here; the review seat is the proof from outside the author.
#
# Usage: tools/pre-merge-adherence.sh PR [-R OWNER/REPO]
# Exit 0 both checks pass; 1 refused (reasons printed); 2 usage error or gh failure.
# Environment: SKILLS_GH (gh command), SKILLS_TRANSCRIPTS_DIR (see harness/guard.py).
set -uo pipefail
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
usage() { echo "usage: $(basename "$0") PR [-R OWNER/REPO]" >&2; exit 2; }
[ "$#" = 1 ] || { [ "$#" = 3 ] && { [ "$2" = -R ] || [ "$2" = --repo ]; }; } || usage
case "$1" in -*|"") usage ;; esac
here="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
gh="${SKILLS_GH:-gh}"
repo_args=(); [ "$#" = 3 ] && repo_args=(-R "$3")

failed=0
seat="$(python3 -I "$here/../harness/guard.py" --check-merge "$@")"; rc=$?
echo "review seat: $seat"
[ $rc = 2 ] && exit 2
[ $rc = 0 ] || failed=1

json="$("$gh" pr view "$1" --json body "${repo_args[@]}")" || { echo "pre-merge: gh could not read the PR body" >&2; exit 2; }
body="$(printf '%s' "$json" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["body"])')" ||
  { echo "pre-merge: the PR body from gh is not JSON" >&2; exit 2; }
claim="$(printf '%s\n' "$body" | python3 -I "$here/brief.py" --check-report -)"; rc=$?
echo "adherence claim: $claim"
[ $rc = 2 ] && exit 2
[ $rc = 0 ] || failed=1

[ $failed = 0 ] && { echo "pre-merge: ok"; exit 0; }
echo "pre-merge: REFUSED"; exit 1
