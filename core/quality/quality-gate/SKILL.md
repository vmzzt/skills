---
name: quality-gate
description: >-
  Ratchet quality gate: no metric may get worse in a change (coverage, complexity, module size,
  duplication, lint warnings), measured by script against a baseline that only tightens. Use when adding or reading a quality gate, a metric got worse, or a module or function is too big. Not for tests to
  write or what coverage proves (tdd), nor import cycles (software-architecture). Gatilhos: "portão de qualidade", "catraca", "não pode piorar", "complexidade
  ciclomática", "arquivo grande demais", "duplicação", "baseline de métricas", "quality gate",
  "ratchet", "cyclomatic complexity".
---

# quality-gate

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

A change may add code; it may not make any metric worse, not by 0.01. Only the two maximums (`max_ccn`,
`max_module_lines`) may rise, up to their limit. The baseline is what the code is today, recorded in the
repository, and it only moves toward better.

It runs three times, never first at the end of a wave: the author before each commit and the reviewer on the
same head (`function_delta.py`, Step 3: seconds, no baseline, nothing to install), then the ratchet in
`implement` step 5, the pre-PR check of `ship` and CI (`delivery-pipeline`). Roles: `mechanical` runs the
measurement and the check; `standard` fixes a regression (`implement` step 3); `strong` decides a limit or a loosening.

## Step 0. Inputs

1. Profile (defaults in parentheses): `quality.baseline` (`.quality/baseline.json`), `quality.limits.ccn`
   (10 per function), `quality.limits.module_lines` (300 non-blank lines per file), `quality.metrics`
   the project measures (all seven by default: `branch_coverage_pct`, `coverage_pct`, `max_ccn`,
   `functions_over_ccn`, `max_module_lines`, `modules_over_lines`, `duplication_pct`; `warnings` when
   the linter counts). Branch coverage is the coverage metric the gate stands on: it tracks real bug
   detection far better than line coverage (`test-strategy/references/coverage.md`). Turn branches on in the
   coverage tool (adapter); a report without branch data makes it `not measured`.
2. The adapter of the language, section "Quality metrics": the commands that produce the reports
   (`../_adapters/<language>/README.md`).
3. The target branch name, to read its baseline.

## Step 1. Measure

Save every report under `.quality/` (only `baseline.json` tracked): complexity (`lizard`), coverage
(the adapter command, lcov or Cobertura), duplication (`jscpd`), warnings (adapter count), then
normalize with `"$SKILLS_DIR/quality-gate/scripts/metrics.py"` into `.quality/current.json`. A tool not installed makes the metric
`not measured`; never a number typed by hand. Measure the same root, extensions and excludes as the baseline.
Commands: `references/measure.md`.

## Step 2. Introduce the gate (its own change)

Its own change, with no other code: measure the target head, `"$SKILLS_DIR/quality-gate/scripts/ratchet.py" init`, add the CI job of
`references/measure.md` (step 1, then its check block), prove `ratchet.py check --introducing` exits 0, and ship only baseline, CI
job, ignore rule and one docs line. The baseline never holds a target; targets come one tightening
change at a time (step 4). Commands: `references/measure.md`.

## Step 3. Check every change

First each function, with or without a baseline: `"$SKILLS_DIR/quality-gate/scripts/function_delta.py" --repo <worktree>
--base origin/<target>` (fetched). Only `function delta: ok` is a whole pass; `partial` names files a person reads. Exit 1
lists each function new over 15 (`--max`) or worse above it; exit 2 says what was not measured. In review pass
`--compiler`: the compiler never comes from the change. Count, compiler and `quality.generated`: `references/cognitive.md`.
Then the ratchet:

1. Measure the head (step 1).
2. Read the target baseline: `git show origin/<target>:.quality/baseline.json > .quality/base-baseline.json`.
3. `"$SKILLS_DIR/quality-gate/scripts/ratchet.py" check --baseline .quality/baseline.json --current .quality/current.json
   --base-baseline .quality/base-baseline.json`.
4. Read the last line. `ratchet: ok` is the only pass. Each `FAIL` row names the metric or the file.
   A `baseline loosened` row while `git diff origin/<target>...HEAD -- .quality/baseline.json` is empty means
   the branch is behind a target that tightened, not a hand edit: update the branch by the rule of `ship`
   ("Update on the base"), measure and check again before any verdict.
5. Performance: when the profile declares `performance.hot_paths` and the diff touches one, the
   benchmark gate of `observability` Step 6 runs on the same head (`bench_budget.py --head <sha>
   --base-budget <budget at the base>`); `bench: ok` is its only pass and its FAIL or UNSTABLE fails
   this gate too. A budget loosened in the diff fails the script and is the same Critical finding as
   a loosened baseline.
6. Class rules: the static rules added by `tdd` step 5.6 (semgrep, lint, banned imports) run in
   this check and must exit 0 on the head. Removing, disabling or loosening one (a deleted rule or
   fixture, a new `nosemgrep` or ignore entry, a lower severity, a wider path exclude) is a loosened
   baseline: same Critical finding, same refusal.

The check fails on every `FAIL` row; the meaning of each is in `references/rows.md`. Measure with the
limits of the baseline or stricter.

## Step 4. Fix a regression or tighten

Fix in the code, with the move that matches the row (table in `references/rows.md`, moves from
`implement` step 3).

Forbidden ways to turn the gate green: excluding a file or folder from measurement, raising a limit,
lowering a threshold in a tool config, removing or loosening a class rule, deleting a test, editing `baseline.json` by hand. Each one is a
Critical finding in `review`. When a request asks for one of them, the answer refuses it and quotes
what the gate prints: a hand edit of `baseline.json` toward worse fails as `FAIL: baseline loosened in
this change` (the check compares with the target baseline), so the edit does not even pass CI.

Tighten after an improvement: `"$SKILLS_DIR/quality-gate/scripts/ratchet.py" tighten --baseline .quality/baseline.json --current
.quality/current.json` keeps the better value of each metric and file; commit the new baseline in
the same change as the improvement. Every check that passes with a better value than the baseline
ends with this command proposed and the `old -> new` line in the report; never leave the baseline
looser than the code.

Loosening (a real reason, for example a generated file that must be measured): only in a change that
touches nothing else, with a decision record (`decision-record`) and the owner OK from the profile.

## Step 5. Report

The report shows the real result: a failing check is `FAIL <n>` with each failing row and each metric
not measured; the success shape is never used for a failure.

Fill the template of `references/output.md`, every line. Attach `.quality/current.json` and the `ratchet.py`
output to the PR.

## Step 6. Done

- [ ] Measurement produced by script; every absent metric listed as `not measured` with the reason.
- [ ] `function delta: ok` on this head, before the commit and in the review.
- [ ] `ratchet.py check` with `--base-baseline` printed `ratchet: ok`.
- [ ] No exclusion, limit, threshold or class rule changed in the diff (grep the tool configs in the diff).
- [ ] Hot path touched: `bench_budget.py` printed `bench: ok` on this head; no budget or `noise_pct` loosened.
- [ ] Sudden growth checked (`references/rows.md`): a module that grew past the threshold has its reuse review in the report, or one line saying why not.
- [ ] Baseline tightened when a metric improved; loosening only in its own change with a record.
- [ ] Gate introduction: its own change, `--introducing` passed, no target value in the baseline.

Detail on limits per language, reading lizard output and CI wiring: `references/metrics.md`.
