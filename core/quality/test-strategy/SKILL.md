---
name: test-strategy
description: >-
  Test strategy of a change or a system: picks test types by risk (pyramid or trophy), writes the test
  plan from the diff (scripts/test_plan.py), sets criteria of contract, integration, minimal e2e,
  visual, accessibility, load, chaos, migration and exploratory charters; owns the quarantine of flaky
  tests (owner, expiry) and judges whether a coverage number can be trusted when bugs still escape.
  Not for the tests of one change (tdd). Gatilhos "plano de teste", "estratégia de teste", "teste de
  caos", "quarentena", "a cobertura mente", "coverage is high but bugs escape", "test plan".
---

# test-strategy

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

A test suite is a portfolio of evidence bought with time. Each test type answers one risk. The plan
names the risk, the cheapest type that proves it, the pass criterion and where it runs. A type with no
risk behind it is cost; a risk with no test behind it is a gap written in the report.

Owner of the test plan of a change (written in the spec at G2) and of the suite health (quarantine,
coverage use, time budget). `tdd` owns writing each test (red, green, regression proof, mutation,
property, the cause of one flaky test); `observability` owns performance budgets and the regression
gate; `api-contract` owns the contract rules; `data-evolution` owns the migration rules. This skill
decides which of them a change needs and with which criterion.

Roles: `mechanical` runs `test_plan.py` and `flaky_report.py` and reads summary lines; `standard`
writes the listed tests; `strong` ranks risks, picks the shape and judges a pass criterion.

## Step 0. Inputs

1. Project profile: `stack.adapter` (`../_adapters/<language>/README.md`: commands per test area),
   `environments.local`, `environments.staging`. The quarantine file is `.agent/test-quarantine.json`.
   Suite time budget (defaults in `references/test-types.md`), SLOs, production scale and device matrix:
   House rules of the profile, else ask once.
2. Accepted scenarios (`spec-bdd`) and the impact map (`impact-map`): consumers, data, routes.
3. Risk of the change (`deliver-task`: R0 to R3) and the diff (`git diff --name-only <base>...HEAD`).
4. Existing suite: count and duration per layer from the last CI run (read the summary lines).

## Step 1. Rank the risks before picking tests

Write a table with one row per thing that can go wrong for a user or for the business:

| Risk | Impact (1 to 3) | Likelihood (1 to 3) | Score | Test type | Criterion |
|---|---|---|---|---|---|

- Impact 3: money, data loss or exposure, core flow down. Likelihood 3: new code, complex logic,
  an external dependency, concurrency, a past incident in the same area.
- Score 6 or 9: at least two independent types (example: integration plus e2e, or unit plus chaos).
  Score 3 or 4: one type. Score 1 or 2: existing tests, stated in one line.
- Sources for the rows: the failure table (`distributed-systems`), the error-state table (`spec-bdd`
  step 3), the threat table (`threat-model`), the incidents of the area (`incident-response` records).

### Routes and access: end-to-end tests of the full authorization matrix

Scope: any change to an HTTP route, a guard, a permission, a role, or any code that grants or writes
an access (role assignment, membership, admin flag). For these, end-to-end tests cover every
combination, never a sample:
`actor role | target (self, other, new, existing) | entry path | expected (allowed or denied + code)`.

- Entry paths are every writer of the access, not only the route the task names: HTTP routes,
  importers and batch processors, jobs, generic writers, seeds that run in production. Find them with
  `impact-map` by searching the write calls of the access, and list the ones ruled out with the reason.
- Each row runs end to end against a real database (an in-memory instance is fine), with the real
  repositories and the real policy; doubles only for side collaborators (audit, payment, mail).
  A mocked repository proves the call, not the write.
- Every denied row checks that nothing was written; every allowed row checks the write in the
  database. Run the matrix without the fix (`tdd` step 5 item 5, patch of the guarded files only): each
  row whose expected result the fix changes must fail; a row that already held on the base stays
  green and is labeled `control` in the table, never forced red.
- The result goes in the PR body as the table `ship` asks for, so a reviewer's "does it still allow
  X?" is answered before it is asked.

## Step 2. Shape: pyramid or trophy, decided per component

Pyramid for domain logic (many unit), trophy for glue (most integration), contract first between
teams, plan and policy for infrastructure; the weight follows where the last 20 defects of the area
would have been caught. Suite budget per stage: Step 0 item 1 (pull request at most 10 minutes); a
test over budget moves to a later stage with a reason, never deleted (`references/test-types.md`).

## Step 3. The plan of a change (`scripts/test_plan.py`)

```bash
D="$(mktemp -d)"   # never a fixed /tmp name: two agents would plan from the same file
git diff --name-only origin/main...HEAD > "$D/changed.txt"   # No diff yet (G2): write in the file the paths of the spec section Changes per file.
git show origin/main:.agent/test-rules.json > "$D/base-rules.json"   # the rules of the target branch; none: use --base-rules none
"$SKILLS_DIR/test-strategy/scripts/test_plan.py" --files "$D/changed.txt" --risk R2 --base-rules "$D/base-rules.json" [--rules .agent/test-rules.json] [--strict]
```

The script maps each changed path to an area (migration, contract, route, UI, i18n, job or consumer,
repository, external client, auth, dependency, CI, infra, mobile, tests, docs) and prints the test
types each area requires, with the owner skill. The rules file of the house (`--rules`) adds areas and tests,
never removes a default test type; the rules of the target branch (`--base-rules`, `none` when it has
no rules file) keep their areas and tests whatever the change does to its own copy. `--strict` exits 1 when a source file matched no area: classify it by hand.

Then the `strong` role adjusts the plan with step 1 and writes it in the spec:
`<scenario or risk> | <test type> | <layer and file> | <criterion> | <stage>`. A type the script
listed and the plan drops needs one line of reason.

## Step 4. Criteria per test type (detail: `references/test-types.md`)

Required when and pass criterion of each type (contract, integration, e2e, visual, accessibility, load, chaos, migration, DR drill, exploratory, i18n, mobile, security): table in `references/test-types.md`.

E2E stability rules (selectors by role or test id, no fixed sleep, own data per test, no retries in the gate, third parties stubbed except one staging smoke): `references/test-types.md`; each is checked in review.

## Step 5. Test data

Synthetic data from factories (`tdd` step 7); isolation per test (rollback, schema per worker or
unique prefix); load volume generated at the production scale of Step 0; a clean environment
after the run; every test process capped in memory and time. Detail: `references/test-data.md`. Running on a box other
agents share (own worktree, `XDG_RUNTIME_DIR` for `systemd-run --user`, one build directory per
worktree): checklist in `references/shared-environment.md`.

## Step 6. Suite quarantine with an expiry (`scripts/flaky_report.py`)

Detect by rerunning the same commit at least 5 times with JUnit XML and
`"$SKILLS_DIR/test-strategy/scripts/flaky_report.py" analyze --runs runs.json` (each run: the id its
executor gave, the commit it ran, its report). The owner of the suite approves each entry in the
pull request that adds it; an agent proposes it, never merges on it. An entry has test id, owner, tracker item, cause hypothesis,
added date and expiry at most 14 days later; the test still runs in a non-blocking job, never
deleted, skipped or retried in the gate. The gate runs `flaky_report.py check <quarantine.json>
--today <yyyy-mm-dd> --previous <the file of the target branch>` (`--first` only in the change that adds the
file). No file here nor on the target branch: nothing to check, never create one for this. An expired entry means fix the cause now or delete the
test with the owner OK, never a new expiry (a moved date fails as `renewed`). A test
that fails every time is a defect, except a red test waiting for the owner to decide its expected value
(`tdd` step 3 item 5; cause `question:`). Steps: `references/quarantine.md`.

## Step 7. Coverage that means something (detail: `references/coverage.md`)

- Measure changed-line coverage of the change, not only the global percentage. The gate reads
  branch coverage, not line coverage; a changed compound condition (money, auth, eligibility) also
  gets an MC/DC table in review: each condition shown to change the decision on its own.
- The number of tests is not a metric: never a target, never progress. Mutation score is reported
  raw, or labeled normalized with its formula (`tdd` step 8).
- Expected values come from the source of truth, never from the code (`tdd` step 1); count the
  characterization tests apart, they lock behavior and do not validate it.
- A risky line (row of step 1 with score 6 or 9) without a test that fails when the line is wrong is
  a gap, whatever the percentage says. Mutation on changed files proves it (`tdd` step 8).
- The global number is a ratchet (`quality-gate`): it never drops, it is never a goal by itself.
- Vanity signals that fail review: tests without assertions, snapshot of a whole page to raise
  coverage, exclusions added in the same change, getters and generated code counted as progress.

## Step 8. Where each type runs

Local runs unit and integration of the area; PR runs static, unit, integration, contract, e2e smoke, axe; trunk or nightly the full e2e, visual, load, quarantine; staging soak, spike, chaos, migration rehearsal; scheduled DR drills. Budgets per stage: `references/test-types.md`.

## Step 9. Output

Fill the template of `references/output.md`, every line.

Definition of done of this skill: every risk with score 6 or 9 has two test types with a criterion;
the plan is in the spec; `flaky_report.py check` exits 0 or there is no quarantine file; what could not run is written as "not
covered", never as "ok". Sources: `references/sources.md`.
