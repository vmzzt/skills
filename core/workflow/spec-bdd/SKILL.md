---
name: spec-bdd
description: Turns the requirements matrix and impact map into user stories and Given/When/Then scenarios (one acceptance criterion per business rule), each mapped to a test name, a test layer and a finish line, plus the full error-state table, contract, env, deploy order, rollback, out of scope and decisions to confirm; cold-reviews its own draft and records the owner OK before the first commit. Gate G2. A request to review an existing spec goes to review. Gatilhos "escreve a spec", "cenários", "BDD", "critério de aceite", "Dado Quando Então", "write the spec", "acceptance criteria", "given when then".
---

# spec-bdd

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Requirement becomes scenario; scenario becomes test before code. The spec is short, complete and
approved. Code written before the approved spec is rework the owner pays for.

## Step 0. Inputs

Profile (`human_ok`, `records.matrix`, `review.team_rubric`, `knowledge.root`, `knowledge.layout`), the requirements matrix (deliver-task),
the impact map (G1) and the finish line (G0). When the `Gates:` line has `threat-model`, or a row of
`deliver-task/references/gate-selection.md` that names it applies, call it now; its abuse cases become scenarios too.

Called alone, make the missing inputs first:
- No matrix: `"$SKILLS_DIR/deliver-task/scripts/new_matrix.py" <task> --title "<title>" --base <base>`, one
  REQ row per sentence of the request, D1 to D11 answered.
- No impact map: `impact-map` Step 2 for the names the request changes.
- No finish line: each scenario reads `Finish line: none: no finish line yet` and Step 6 runs without
  `--finish-line`.

## Step 1. Approaches (only when there is a real design choice)

Propose 2 or 3 approaches, each with its cost, risk and what it locks in, and lead with your
recommendation and why. Drop features nobody asked for (YAGNI). If a question blocks the choice, ask
one question at a time, multiple choice when possible, with a recommended default; search the code,
the tracker and past records before asking. Domain words: use the project glossary; a fuzzy or
overloaded term (one word, two meanings) is resolved now and written there
(`decision-record/references/glossary.md`). A module interface in question: sketch 2 or 3 radically
different interfaces before choosing (`software-architecture/references/deep-modules.md`). An irreversible choice (schema, index,
idempotency key, cross-repo contract, state machine, external dependency) goes to `decision-record`.

## Step 2. Stories and acceptance criteria

Write `spec.md` next to the matrix (`<task>-spec.md` in a folder that other tasks share, as the default
`.agent/matrix/`) from `references/spec-template.md`. Group related requirements
into a story with an actor, goal and reason. Use the approved brief and the scoped rules from
`domain-knowledge` step 1. Resolve conflicts through `task-intake` before approval.

**One rule, one acceptance criterion (AC), one test.** Put each applicable `R-<module>-<n>` in
the Requirement cell of the matrix. Use the confirmed book id. For a project without a book,
keep sourced rule ids in the matrix. Never invent a decision to fill a gap.

The scenario is the AC. Give it a `Story:` line, an `AC:` line with one rule id and a concrete
outcome, and one distinct named test. Use the same story for related scenarios. If one rule
serves several requirements, list their ids together in the title. Split independent rules.
A technical scenario without a business rule has no `Story:` and no `AC:` line. `AC-` numbers belong
to API contracts. Use the scenario id to refer to the criterion.

```
### S3: rejects expired invitation (REQ-2)
Story: As a team owner I want old links to expire so that access stays time limited.
AC: R-invites-3 Reject an invitation at 7 days of age or later.
Given an invitation created 8 days ago for role "editor"
When the invitee opens the link
Then the page shows "Invitation expired" and no membership is created
Test: tests/invites/accept.spec.ts::"rejects expired invitation" (layer: integration)
Finish line: FL1 step 4
```

Rules:

- One behavior per scenario. Concrete values, not "a valid user". Vocabulary of the code.
- Functional and non-functional (time limit, size limit, rate, accessibility, i18n) both get scenarios.
- Every requirement has at least one scenario; every scenario names its test (`path::name`) and the
  lowest layer that proves it (unit, integration with a real dependency, end to end), and its
  `Finish line: FLn step m` (a step of a finish line that exists) or `none: reason`. Concurrency, indexes and
  uniqueness are not proven with mocks.
- Every consumer from the impact map that can break has a scenario or is listed as `not covered: reason`.
- Abuse cases from `threat-model` are scenarios with the expected refusal.
- A bug fix starts with the scenario that reproduces the reported symptom exactly.

## Step 3. Error-state table and writes table

Before any error handling or stateful flow exists, the error-state table is complete and each row has a test:

| State | Input | Expected | Test |
|---|---|---|---|

Mandatory rows (missing data, malformed response, transient vs definitive errors, 202 accepted, concurrency, replay, order, tabs, leaving mid-flow): `references/error-states.md`. Transient is only network failure, 408, 429 and 5xx.

Every spec says under the title `External effect: none`, or the name of each effect: money that moves, a document
with legal value, a message out, a write in a system that is not ours. With an effect, **the writes table** closes
before the code: the `## Writes` section, one row per write or call in the order they happen, each with the final
state and the test of seven paths, the cancel that arrives midway among them, and the rows of the undo. Its fields
table says who else reads each stored field; a changed meaning is a decision row, with the reason for no new field.
Copy the example of `references/writes-table.md` and change it.

## Step 4. The rest of the spec

Sections, all present (write "None" when empty, with one line why):

1. Changes per file (from the impact map "After").
2. Tests that are born (scenario id, test path, layer), including "no guard" rules from G1.
3. Contract changes, field by field, and who consumes each.
4. Env and config per environment.
5. Migration and data: backfill idempotent (re-runnable without duplicating), deploy order.
6. Rollout and rollback written now: revert, feature flag off, or reversible migration. Risky or
   partial change ships behind a flag that turns on only after proof in the QA environment.
7. Observability: each new failure path has a structured log plus a metric or alert.
8. Out of scope, with where each item goes.
9. Decisions to confirm: context, options, recommendation. Never "decision 3?" alone.

## Step 5. Cold review sized to the task

A cold review is a read by an agent or person with no context of the task: no chat, no author summary,
only the files. It finds what the author fills in from memory.

S: none. M: one `strong` reviewer with no prior context reads only matrix and spec and lists gaps,
contradictions, untestable sentences. L: full cold review (structure, comprehension, implementation
readiness) of matrix and spec.

The reviewer receives the files, never your summary of them. Readers, personas, finding format and
synthesis: `references/cold-review.md`. Fix the gaps; a blocking question with no answer stops
approval.

## Step 6. Owner OK

Write each scenario id in the `Scenario(s)` cell of its REQ row, then run `"$SKILLS_DIR/spec-bdd/scripts/check_spec.py" spec.md --matrix <matrix> --base <base> --finish-line <finish line file>`, then
`"$SKILLS_DIR/deliver-task/scripts/check_matrix.py" <matrix> --stage spec --base <base>` (add `--money` when
money moves). Both must exit 0 before the owner sees the spec. Exit 3 of `check_spec.py` is one question: the
spec has no `External effect:` line. Answer it from the sources, never with `none` to pass; ask the owner only when
they are silent. A spec approved before the line existed passes with a note: the next delta adds it.
Send the owner: state `awaiting owner OK`, the spec, the estimate as numbers per gate in 30 min steps in this same message
(`G4 1.5 h, G5 2 h, waiting on others 1 h`), and the decisions to confirm. With the OK, write
`Spec approved by owner at: dd/mm hh:mm sha256:<digest>` on its own line of the matrix, the digest from
`"$SKILLS_DIR/deliver-task/scripts/check_matrix.py" <matrix> --digest --spec spec.md` (the requirement
rows and the whole spec); a later change of a requirement or of the spec makes the OK stale. Keep one
approval line; a new OK replaces the old line. No OK: register and take the next task.

A change asked after the OK (a new column, field or limit) is a delta through this skill, never an
edit of the approved spec: a new scenario per changed rule in the Step 2 format (concrete values,
named test `path::name`, layer), the Step 4 contract rows with the consumers that can break, the
Step 5 review for the size, and a new owner OK sent as above.
Size M and L continue in `plan-and-execute` (tasks, fronts, agent hours) before G4.

## Never

- A business rule without a sourced id or an AC without a distinct test.
- Change the spec after approval without a new OK; the delta goes back through this skill.
