# Mutation testing

Method loaded on demand by `tdd` (step 8).

Coverage says a line ran. Mutation says a test fails when the line is wrong. A surviving mutant on a
line the change touched is a test that is missing or a line that does nothing. Owner of item 7 of
the `tdd` definition of done. Called by `tdd` and by `review` (asks for the mutation table;
`deliver-task` adds it to G7 for R3 changes).

## 0. Inputs

1. Project profile and `../_adapters/<language>/README.md`, section "Mutation": tool, config file,
   command scoped to files, report format.
2. Changed files: `git diff --name-only <merge-base>...HEAD`, production code only (no tests, no
   generated code, no migrations, no fixtures).
3. The test command of the area and its duration on this machine.

The repo has no mutation tool: do not install one inside a feature change. Do the manual mutation of
`tdd` step 5 (revert the fix, see red) for every fix, and open a follow-up task to add the tool.

Roles: `mechanical` runs the campaign and extracts survivors; `standard` writes the missing tests;
`strong` decides equivalence and accepted risk.

## 1. Scope

- Only the changed production files, and inside them, when the tool allows, only the changed lines.
- Exclude: logging statements, generated code, configuration constants, debug-only paths.
- Test command: only the tests that exercise those files (the tool's per-mutant test selection or
  the area command). Never the full suite per mutant.
- A clean baseline first: the scoped test command is green and deterministic (`tdd/scripts/flaky.sh`).
  A flaky test turns mutants into noise.

## 2. Estimate before running

```
"$SKILLS_DIR/tdd/scripts/mutation_budget.py" --mutants <n> --test-seconds <s> --budget-min <m> [--workers <w>] [--files <k>]
```

It prints the worst-case time and the strategy:

| Worst case vs budget | Strategy |
|---|---|
| fits | run everything in scope |
| up to 4x | per-file runs, highest-risk files first (money, auth, parsing, state) |
| above 4x | two phases: high-severity operators only (conditionals, boundaries, return values, removed calls), then the rest on the files that scored worst |
| above 20x | sample: a fixed random subset with the seed recorded; say "sampled" in the report |

Workers come from the machine rule in the profile (memory and other agents running). Timeouts: the
tool's factor over the baseline duration (default 2x to 3x the scoped test time); a timeout is
inconclusive, never "killed".

## 3. Run

Run the campaign in the background with a PID and an end condition written down, output to a file
outside the repo. Read the summary at the end: killed, survived, timeout, no coverage, errors.
Errors in the run (tool crash, compile error of a mutant) are reported, not counted as killed.

## 4. Triage every survivor on a changed line

| Class | Meaning | Action |
|---|---|---|
| Missing test | a behavior change that no test notices | write the test that kills it (`tdd`), rerun only that mutant |
| Weak assertion | a test runs the line but asserts too little | strengthen the assertion; never assert on the mock alone |
| Equivalent | the mutant cannot change observable behavior | one line why (for example: `>=` vs `>` where both bounds are unreachable); keep in the report |
| Dead code | the line has no effect at all | remove the line in this change, with a test of the behavior around it |
| Accepted risk | a real gap left on purpose | needs `strong` judgment and owner OK; goes to "Out of PR" with a tracker item |
| No coverage | no test reaches the line | a missing test unless the line is out of scope |

Survivors on lines the change did not touch go to a follow-up list, not into this change.

## 5. Report

```
Mutation: <tool> <version> | scope: <k files, changed lines only?> | strategy: <full|per-file|two-phase|sampled seed=N>
Killed <a> | Survived <b> | Timeout <c> | No coverage <d> | Errors <e> | Score on changed lines <a/(a+b)>
Survivors:
| file:line | operator | class | action or reason |
Not covered: <files or operators not run, and why>
```

A score is reported only for what ran. Never compare a sampled or partial score with a full one.

## 6. Done

- [ ] Baseline green and not flaky; scope limited to changed production files.
- [ ] Estimate printed and strategy chosen before running.
- [ ] Every survivor on a changed line classified; missing tests written and the mutant rerun killed.
- [ ] Equivalent and accepted-risk survivors have a written reason; accepted risk has owner OK.
- [ ] Report pasted with the summary line; partial runs labeled.

Operator catalog and equivalence examples: `references/mutation-operators.md`.

## Mutation testing (method: `references/mutation.md`)

Coverage says a line ran; mutation says a test fails when the line is wrong.

1. Adapter has a mutation tool and the repo has it: scope to the changed production files (changed
   lines when the tool allows), with a green, non-flaky baseline of the area tests.
2. Estimate before running: `"$SKILLS_DIR/tdd/scripts/mutation_budget.py" --mutants <n> --test-seconds <s>
   --budget-min <m> [--workers <w>]` prints worst case and strategy (full, per-file, two-phase,
   sampled with recorded seed). Pick the strategy before starting the run.
3. Triage every survivor on a changed line: missing test (write it, rerun that mutant until killed),
   weak assertion, equivalent (one line why), dead code (remove), accepted risk (owner OK, tracker
   item). Timeouts are inconclusive, never "killed". Survivors on untouched lines go to a follow-up.
4. Repo without the tool: never install it inside the feature change; open a follow-up task. The
   manual mutation of step 5 (revert the fix, see red) is always mandatory.
5. Report with the summary line; a sampled or partial score is labeled and never compared with a full one.
   Operator catalog and equivalence examples: `references/mutation-operators.md`.
