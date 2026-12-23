---
name: tdd
description: >-
  Tests of one change, with mutation and property-based testing: picks the layer, writes failing
  tests first with expected values from the source of truth (never the code), proves each regression
  test fails without the fix, fixes a flaky cause, synthetic fixtures, triages surviving mutants.
  Use for the tests of a change, the coverage of a module, or to close a fix. Whether a coverage
  number lies is test-strategy. Gatilhos: "que teste escrevo", "prova que pega a regressão", "teste
  intermitente", "cobertura do módulo", "mutantes sobreviveram", "TDD", "flaky", "regression test".
---

# tdd

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

A test is evidence, not ceremony. A test counts only when it (1) fails for the reason of the rule when
the rule breaks, (2) passes deterministically, (3) reads like the rule it guards.
Owner of gate G4 (red tests before code) and of the mutation check of G7 for R3 changes. Called by `implement`, `debugging`, `review` and `deliver-task`.

## Step 0. Inputs

1. Read the project profile: `.agent/profile.md`; else the `## Profile` section of the root agent
   instructions file (`AGENTS.md` or equivalent); else ask the minimum (stack, gate command) and
   propose creating the profile.
2. Open `../_adapters/<language>/README.md` for the commands: test by area, full suite, mutation, coverage.
3. Take the accepted scenarios from `spec-bdd`. No scenarios: write them first (step 1).

Roles: `mechanical` runs suites and reads the summary line; `standard` writes tests already listed;
`strong` picks layers for critical rules and judges whether a red test fails for the right reason.

## Step 1. Scenario first (Given/When/Then)

Each functional requirement becomes one or more scenarios:

```
Scenario: <rule in one sentence, domain vocabulary>
  Given <state that matters, nothing else>
  When  <one action by one actor>
  Then  <observable outcome: status, event, stored record, message>
```

- One scenario, one test. The test name is the scenario sentence.
- For each business AC in `spec-bdd`, keep its `R-<module>-<n>`, scenario id and exact
  `path::name` together in the matrix. Write the named test with an assertion on the AC outcome.
  Save its failing assertion before implementation and its passing result after Step 3.
  A parametrized case needs its own runnable name. Never count one test for two rules.
- Tables of cases (state machines, error handling) become one parametrized test with one row per case.

**Expected values from the source of truth** (method: `references/expected-values.md`). The expected value of each
assertion comes from the requirement, contract, documentation, confirmed business rule, behavior the
user reported or approved design, never from the implementation under test, which may hold the bug.

- Write the source next to each assertion (link or `file:line`, or the scenario id in the name).
- Never change an expected value to make a test pass; a red test against a sourced value is a
  possible bug (step 3).
- No source: the test is a **characterization test** (locks today's behavior, does not validate it),
  marked as such and counted apart in the report; it never closes a requirement or a bug.
- A test that passes with the bug and fails with the fix protects the bug: expected copied from the
  current output, recalculated by the same logic, or a snapshot accepted without review. Fail review.

Prompt for an agent that writes or generates tests (fill and send as is):

```
Write tests for <unit> from this source of truth: <requirement, contract, invariants, examples>.
The implementation may have defects: read it only to find the seam and the inputs, never to decide
an expected value. Cover the rule, its boundaries, empty and invalid input and each error case.
Next to every assertion, cite its source (link or file:line). Where no source decides the value,
name the test "characterization" and say why. Never change an expected value to make a test pass:
report a failing test as a possible bug with input, actual and expected.
```

## Step 2. Pick the layer: the lowest one that proves the rule

Rules per kind of change (pure transformation, external collaborator, concurrency and indexes, cross-repo contract, route with guard, multi-role route, invariant, auth gate, OS resource, hot path, UI), details and examples per layer: `references/layers.md`.

## Step 3. Red, green, refactor

1. **Red.** Write one test. Run only it. It must fail with a message that describes the wrong
   behavior ("order was charged twice"), never with an import error, `TypeError` or missing symbol.
   A red for the wrong reason is not red: fix the test scaffold and run again.
2. **Green.** Write the minimum code that makes it pass. Run the area, not the whole suite.
3. **Refactor** under green. Behavior does not change; tests do not change.
4. Repeat in **vertical slices**: one test, its code, next test. Never all tests first and all code
   later: that tests imagined behavior.
5. **A test of behavior the code already claims to implement that fails is a possible bug**, not a
   broken test (a generated test, or a test added to existing code; never the planned red of a new
   scenario in item 1). Before deleting it or changing its expected value, triage it against its
   source: source agrees, it is a bug (step 5); source disagrees, fix the expected value to the
   source; no source, ask the owner and put the test in the quarantine of `test-strategy` step 6
   (cause `question:`, owner, expiry), never a bare skip (`references/expected-values.md` section 4).

Test at the seam (public route, use case, port), listed in the plan. Anti-patterns that fail review
(tautological, coupled to implementation, weakened to pass, vacuous property): `references/layers.md`.

## Step 4. Error handling starts from a state table

Before coding any error path, the error-state table exists and each row has one test (parametrized
when rows share a shape). The table and its mandatory rows have ONE source: `spec-bdd` step 3
(missing data, malformed or unconfirmed `200`, transient = network, 408, 429, 5xx only, definitive
errors win over cached data, `202` re-enable rule, concurrency, replay, out of order, leave and come
back). Here, two test-specific rules on top:

- Out-of-scope status is per route: read the real code of EACH route before writing the test.
- The lock of an accepted action lives in the cache, not in the component: the test leaves the screen
  and comes back before the re-read and asserts the action is still locked.

## Step 5. Every bug becomes a test

Applies to bugs, CI errors, merge conflicts and review findings. No permission needed: it is the rule.

1. **Describe the symptom exactly** in one sentence: what, where, in which state (theme, size, role,
   data). If it came as a screenshot, the test measures that exact pair, not a neighbor symptom.
2. **Root cause** with `debugging`. Symptom fixes are not accepted.
3. **Write the test** at the lowest layer that reaches the root cause. Run it: red, for the reason
   of the rule. Save the output line.
4. **Fix at the source.** Run the test: green.
5. **Prove the regression**: revert only the fix, run the test and see red, restore and see green.
   Patch from `git status`, at `P="$(git rev-parse --git-path fix.patch)"` (one per worktree, never a fixed
   `/tmp` name: another agent overwrites it): `git add -N <new fix files>`, then `git diff HEAD -- <fix files> > "$P"`
   (new, staged and unstaged); `git apply --stat "$P"` lists every fix file, else stop. Then
   `git apply -R "$P"`, run, `git apply "$P"`, run;
   paste both lines (commands: `references/tools.md`). Only an assertion failure with the message of
   the rule counts; any other exception (`AttributeError`, `TypeError`, `ImportError`) or a build
   error is `red for another reason` and proves nothing, unless the bug is that crash. The patch holds
   fix files only (a new fix file too), never the test file.
   A fix with N parts: one patch per part, one row per part in the table `reverted part | how it fails`.
6. **Guard the class** when the bug class is broad (line endings, missing i18n key, unescaped input):
   a static rule that blocks the construct at write time (semgrep rule, lint rule or banned import
   or API) with a positive and a negative fixture, wired where the gate already runs. A class the
   syntax tree cannot see gets one test that scans the whole class instead. Method:
   `references/class-rule.md`. A class that happened twice goes up the ladder
   architecture, types, check, test, docs last, with a rule and what enforces it table:
   `references/correction-ladder.md`.
7. **Report one line per bug:** cause | fix | test | proof that it fails without the fix; and per
   class `class | rule | fixture` (or `class | scan test | reason no rule fits`).

A test that passes with and without the fix is not a regression test. Rewrite or delete it.
A test that builds the "expected" exception proves the hypothesis, not the bug. OS, pipe, network
and permission fixes close only on the real resource or on the target machine.

Template and partial-revert technique: `references/revert-proof.md`.

## Step 6. Flaky tests

Wait for a state, never for a clock. A fix of a flaky test counts only with the cause proved (catalog in
`references/flaky.md`) and N rounds green under load (no `heavy_run.py`: one at a time):
`"$SKILLS_DIR/plan-and-execute/scripts/heavy_run.py" run --name flaky-<test> --repo <wt> --base origin/<base> -- "$SKILLS_DIR/tdd/scripts/area_test.py" run --files <test file> --report <report> --repeat 30 --load -- <test command>`.
It stops at the first red round with its seed.
Never retry in the runner, `skip`, or raise a timeout without a cause. The bare rate of a command that writes
no report: `"$SKILLS_DIR/tdd/scripts/flaky.sh" -n 10 -- <cmd>`. Many flaky tests: quarantine by `test-strategy` step 6.

## Step 7. Fixtures without personal data

Synthetic only (fake identifiers with valid checksum, e-mails on `example.test`, reserved phone
ranges, `test-` tokens marked for the scanner); never a real document, e-mail, phone, token or card,
nor data copied from production; a new sensitive field enters the log mask in the same change with
its test (`references/layers.md`).

## Step 8. Mutation testing (method: `references/mutation.md`)

Scope to the changed production files with a green, non-flaky baseline; estimate with
`"$SKILLS_DIR/tdd/scripts/mutation_budget.py"` before running; triage every survivor on a changed line (missing test, weak
assertion, equivalent with a reason, dead code, accepted risk with owner OK). Timeouts are
inconclusive. Report the raw score (killed over every mutant generated in scope minus errors;
timeouts and no coverage count as not killed); a normalized score is labeled with its formula. No tool in the
repo: a follow-up task, and the manual mutation of step 5. Steps and report rules:
`references/mutation.md`. R2 and R3 changes in a module with a history of fixes add 3 to 5
realistic mutants built from past bugs (`"$SKILLS_DIR/tdd/scripts/fix_history.py"` lists the
candidate fixes): `references/historical-mutation.md`.

## Step 9. Property-based testing (method: `references/property-testing.md`)

Only when the property library is already a dependency. Pick the strongest property grounded in a
source (round trip or an independently computed expected value, idempotence, invariant, shape), generate the domain by construction,
fix or print the seed, and treat a failure as a claim to reproduce and classify. Steps:
`references/property-testing.md`.

## Step 10. Run discipline

During work only the tests of the touched area, through
`"$SKILLS_DIR/tdd/scripts/area_test.py" run --files <test files> --report <junit.xml|jest.json> -- <test command>`.
It appends the files. No `--files`: refused (all tests need `--all "<reason>"`).
It fails a false green (no test ran, a suite did not run, a lost exit code, the files of the report not exactly
the ones you named) and a case over the ceiling (`--max-case-s`, else `limits.test_case_max_s`, else 5 s) in a file new or
changed since the merge-base (`--base`). No report, no green: `--help` names the option per runner. A runner with
none stays out of the script: run one target at a time (`cargo test --test <name>`, `python3 <file>`) and read a
count above 0. A report with no paths: `--report-has-no-paths "<why>"`. The full suite runs once, at the gate,
and again only when `ship` Step 1 says so. Read the summary line; installed dependencies match the lockfile; test processes capped in
memory and time, workers by the profile rule (else 4 with 8 GB free, 2 below), never two heavy suites at once.

## Step 11. Definition of done (G4 and test part of G7)

Checks 1 to 11 (rule at lowest layer, class rule or reason, regression proof per part, no flaky, synthetic fixtures, state table, real resource, mutation, summary lines read, property or reason, expected values sourced with characterization tests listed): table with the evidence of each in `references/layers.md`.

What could not be run goes to the report as "not covered", never as "ok".
