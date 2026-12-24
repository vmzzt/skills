#!/usr/bin/env bash
# Repository gate: run before every commit (CI runs the same). Exit 0 only when every check passed.
#   lint           tools/lint-skills.py --strict (frontmatter, ids, steps, references, $SKILLS_DIR,
#                  translations, third party, hygiene H1 to H8), also with the fallback YAML parser
#   twins          copied files identical (tools/check-twins.py)
#   behavior       evals/<skill>/behavior.md format (no model call) and the rejudge logic (fake judge)
#   catalog        every SKILL.md has name and description, no duplicate names
#   harness        harness/tests/test_*.py (the optional Claude Code hooks: guard, prompt log, original requests, skill gates)
#   merge tool     tools/test-merge-pr.py (fake gh)
#   brief          tools/test-brief.py (subagent brief generator and check)
#   adapters       adapters/tests/test_adapters.py (module rule helpers of the language adapters)
#   templates      templates/tests/test_templates.py (CI workflow and pre-commit config)
#   adherence      tools/test-skill-adherence.py (real-work benchmark of skill adherence)
#   scripts        tools/test-scripts.py (every kept core script, the walkthrough) and core/*/*/tests
#   doctor         tools/test-doctor.py (the health command and the built-in override; fake home, repo and PATH)
#   install        tools/test-install.sh (throwaway folders, never the real HOME)
#   gitleaks       secrets in the working tree, when gitleaks is installed (not installed = said so)
# Every check runs with no git identity and no global git config, as in CI.
#
# Usage: tools/verify.sh              every check
#        tools/verify.sh --changed [BASE]
#                                     only the checks the change touches: files changed against BASE
#                                     (default: merge base with origin/main, else HEAD) plus untracked
#                                     files. Lint, twins and gitleaks always run (seconds). With no
#                                     commit to compare (new repository), every check runs. A git
#                                     command that fails stops with exit 2, never a smaller set.
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
changed=0; base=""
if [ "${1:-}" = "--changed" ]; then changed=1; base="${2:-}"; [ "$#" -le 2 ] || set -- bad
elif [ "$#" -gt 0 ]; then set -- bad; fi
[ "${1:-}" != bad ] || { echo "usage: $(basename "$0") [--changed [BASE]]   (see --help)" >&2; exit 2; }
set -uo pipefail
# a check that calls verify.sh again (a tree with no git metadata runs every check) never loops
[ -z "${SKILLS_VERIFY_ACTIVE:-}" ] || { echo "verify.sh is already running in this process tree; a check called it again" >&2; exit 2; }
export SKILLS_VERIFY_ACTIVE=1
cd "$(dirname "$0")/.."
start=$(date +%s)
failed=0
# the checks write to a temp folder of this run, removed at the end: many tests keep their throwaway
# repositories, and a machine that runs the gate all day would run out of inodes in /tmp
tmp="$(mktemp -d)" || exit 2
trap 'chmod -R u+rwX "$tmp" 2>/dev/null; rm -rf "$tmp"' EXIT
export TMPDIR="$tmp"; log="$tmp/verify.log"
step() { local name="$1"; shift; local t0=$(date +%s)
  if "$@" >"$log" 2>&1; then echo "ok   $name ($(( $(date +%s) - t0 )) s)"; else echo "FAIL $name"; tail -25 "$log"; failed=1; fi; }

# which areas the change touches (all of them unless --changed found a base to compare)
want() { return 0; }
if [ $changed = 1 ]; then
  [ -n "$base" ] || base="$(git merge-base HEAD origin/main 2>/dev/null || git rev-parse -q --verify HEAD 2>/dev/null || true)"
  if [ -n "$base" ] && git rev-parse -q --verify "$base^{commit}" >/dev/null; then
    # each git command is checked on its own: a failed read never shrinks the set of checks
    changed_files="$(git diff --name-only "$base")" ||
      { echo "verify --changed: git diff against ${base:0:12} failed; fix it or run verify.sh with no argument" >&2; exit 2; }
    new_files="$(git ls-files --others --exclude-standard)" ||
      { echo "verify --changed: git ls-files failed; fix it or run verify.sh with no argument" >&2; exit 2; }
    files="$(printf '%s\n%s\n' "$changed_files" "$new_files" | grep . | sort -u)"
    echo "verify --changed: $(grep -c . <<<"$files") file(s) against ${base:0:12}"
    want() { grep -Eq "$1" <<<"$files"; }
  else
    echo "verify --changed: no commit to compare; every check runs"
  fi
fi

# the checks run with no git identity and no global or system git config, like a CI runner: a test that
# commits in a throwaway repo must set its own identity (CONTRIBUTING). useConfigOnly stops git from
# guessing a name from the host, so a missing identity fails here and not only in CI.
unset GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL EMAIL
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=user.useConfigOnly GIT_CONFIG_VALUE_0=true

step "lint" python3 -I tools/lint-skills.py --quiet --strict
step "lint with the fallback YAML parser" env SKILLS_LINT_NO_PYYAML=1 python3 -I tools/lint-skills.py --quiet --strict --only core,profiles
step "twins" python3 -I tools/check-twins.py
want '^(tools/(profile-tighten|test-profile-tighten|lint-skills)|profiles/)' && step "profile tighten" python3 -I tools/test-profile-tighten.py
want '^(tools/(vigilance-(score|run|table)|test-vigilance-(score|run|table))|evals/(VIGILANCE|vigilance-))' && step "vigilance score, runner (fake model) and block from the answers" bash -c 'python3 -I tools/test-vigilance-score.py && python3 -I tools/test-vigilance-run.py && python3 -I tools/test-vigilance-table.py'
want '^tools/(skill-adherence|test-skill-adherence)' && step "skill adherence benchmark (synthetic transcripts)" python3 -I tools/test-skill-adherence.py
if want '^(evals/|tools/behavior-eval|tools/test-behavior-eval|tools/(jev|eval_support|markdown_fences)|core/.*/SKILL\.md)'; then
  step "behavior cases (format, no model call)" python3 -I tools/behavior-eval.py --check
  step "behavior judge rejudge (fake judge)" python3 -I tools/test-behavior-eval.py
fi
if want '^(evals/|tools/trigger-eval|tools/test-trigger-eval|tools/(jev|eval_support|markdown_fences)|core/.*/SKILL\.md)'; then
  step "trigger eval (fake judge, no model call)" python3 -I tools/test-trigger-eval.py
fi
if want '(SKILL\.md$|^tools/generate-catalog)'; then
  step "catalog" python3 -I tools/generate-catalog.py; rm -f CATALOG.md
fi
want '^harness/' && step "harness: guard hook (block and pass cases)" python3 -I harness/tests/test_guard.py
want '^harness/' && step "harness: prompt log hook" python3 -I harness/tests/test_prompt_log.py
want '^harness/' && step "harness: original requests hook (made-up conversations)" python3 -I harness/tests/test_original_requests.py
want '^(harness/|tools/skill-adherence|core/workflow/task-intake/scripts/ready)' && step "harness: skill gates" bash -c 'for t in shell_words entry_gate steps exit_gate merge_gate skill_reminder promise; do python3 -I "harness/tests/test_$t.py" || exit 1; done'
want '^(harness/|tools/(merge-pr|test-merge-pr))' && step "merge tool (fake gh)" python3 -I tools/test-merge-pr.py
want '^(tools/(brief|test-brief|skill-adherence)|core/workflow/task-intake/scripts/ready)' && step "subagent brief generator" python3 -I tools/test-brief.py
want '^adapters/' && step "adapters: module rule helpers (Python, TypeScript)" python3 -I adapters/tests/test_adapters.py
want '^templates/' && step "templates: CI workflow and pre-commit" python3 -I templates/tests/test_templates.py
if want '^(core/[^/]+/[^/]+/(scripts|tests|references)/|profiles/example/|tools/test-scripts|tools/generate-agents|tools/(lint-skills|markdown_fences)|install/roles)'; then
  step "core scripts and walkthrough" python3 -I tools/test-scripts.py
fi
skill_tests() {  # core/*/*/tests/test_*.py of the skills the change touches, each run alone
  local f rc=0 n=0 skill
  for f in core/*/*/tests/test_*.py; do
    skill="${f%/tests/*}"
    if [ "$f" = core/security/secure-review/tests/test_skill_size.py ]; then want 'SKILL\.md$' || continue  # every SKILL.md
    else want "^$skill/" || continue; fi
    n=$((n+1)); python3 -I "$f" >"$log.t" 2>&1 || { echo "FAIL $f"; tail -15 "$log.t"; rc=1; }
  done
  echo "$n test files"; return $rc
}
step "skill tests (core/*/*/tests)" skill_tests
want '^(install/|tools/(doctor|builtin-override|skill-listing|test-doctor|eval_support))' && step "doctor and built-in override (fake home, fake repo, fake claude)" python3 -I tools/test-doctor.py
want '^(install/|core/|harness/[a-z_]+\.py|adapters/|profiles/|tools/test-install)' && step "install (throwaway folders)" bash tools/test-install.sh
if command -v gitleaks >/dev/null; then
  step "gitleaks" gitleaks dir . --no-banner --redact
else
  echo "warn gitleaks not installed; secret scan NOT run"
fi
# listing: tools/test-skill-listing.py (synthetic transcripts, tier and settings files, a fake CLI; no model call).
# trigger-eval.py reads a listing with the same reader, so with --changed a change of the reader runs its test too.
if want '^tools/(skill-listing|test-skill-listing|eval_support)'; then
  step "skill listing: check, plan, apply (fake CLI)" python3 -I tools/test-skill-listing.py
  [ $changed = 0 ] || step "trigger eval on the listing reader" python3 -I tools/test-trigger-eval.py
fi
# the change itself, not the tree (tools/check-change.py): eval record of a changed description, commit
# subjects, AI marks, START.md link of the fast-lane triggers. CI without its base fails, never skips.
want '^(tools/(check-change|test-check-change|lint-skills)|core/workflow/ship/scripts/(ai_marks|ship_check)|core/workflow/fast-lane/SKILL|START\.md)' && step "change rules: tests" python3 -I tools/test-check-change.py
if [ -n "${CI:-}" ] || git rev-parse -q --verify "origin/main^{commit}" >/dev/null 2>&1; then
  step "change rules" python3 -I tools/check-change.py
else
  echo "warn no origin/main to compare with; change rules NOT run"
fi
# the results block of evals/PROSE-AUDIT.md is printed from the runs, never typed
want '^(tools/(prose-audit-table|test-prose-audit-table)|evals/(PROSE-AUDIT|prose-audit-runs))' && step "prose audit: block from the runs" python3 -I tools/test-prose-audit-table.py
# replay benchmark: tools/replay-bench.py on a synthetic project with a fake agent (no model call, no network)
want '^tools/(replay-bench|test-replay-bench|skill-adherence|eval_support)' && step "replay benchmark (synthetic project, fake agent)" python3 -I tools/test-replay-bench.py
echo "time: $(( $(date +%s) - start )) s"
[ $failed = 0 ] && echo "verify: ok" || { echo "verify: FAILED"; exit 1; }
