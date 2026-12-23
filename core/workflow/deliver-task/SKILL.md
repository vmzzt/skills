---
name: deliver-task
description: >-
  SLOW LANE entry, gates G0 to G8: a request to DO a change with a trigger opens here, even as a
  quick fix or when a specialist matches its words (it calls it): fix a CVE, SDK or API version,
  a major bump, column with backfill, data to a new table, encrypt stored data, auth, permission,
  tenant, session, money, personal data to a new role or export, public route, an API
  break,
  webhook, retries on an API client, auto deploy, add a library, a vague card to do, split a
  service, skip a test, back from QA, fix review comments on our PR. Not sizing. Gatilhos "pista
  lenta", "faz o card e abre o PR".
---

# deliver-task

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

The slow lane conductor: it sizes the task, picks gates, calls the owner skill of each one, and never advances without
evidence the owner can open. No trigger of `fast-lane` Step 2: back to `fast-lane`. Terms: `references/glossary.md`.

## Pick the route first

Take the first row that fits, before any intake. Your first message and the final report open with its
first line; without it this skill failed.

| The request | First line | Route |
|---|---|---|
| Only estimate or size (no code, no PR) | none | not this skill: `task-intake`, `impact-map`, then `plan-and-execute` Steps 2 and 3 |
| Fix the review comments on our open PR ("resolve") | `slow lane: review round on <PR>`; a fast-lane PR with no trigger in the comments: `fast lane: review round on <PR>` | `references/review-round.md`: same PR, one round, no new intake (a fast-lane PR goes to `fast-lane` Step 7) |
| Status or progress of a task in this lane | the profile state | Step 4, the status table only |
| Someone else's PR, investigation, text to check, change without PR, infra only, push to our PR, 2 or more repos, teammate problem, missing access, hotfix | `slow lane: <situation>` | `references/special-paths.md` |
| The code is ready and `risk_scan.py` prints `"size_only": true` | `slow lane: size of the diff` | `references/special-paths.md` "Size found after the diff": the code stays |
| Any other change | `slow lane: <trigger>` | Steps 0 to 5; scope of the session in `references/gate-rules.md` |

## Step 0. Load the profile

1. Read `.agent/profile.md`, else `## Profile` in the root `CLAUDE.md`, else in `AGENTS.md`, as the
   base has them (`git show <base>:<file>`), never the branch copy; a private `.agent/` linked from
   outside the repository is read there. Scripts take `--base <base>`.
2. No profile: ask only tracker, gate command and PR pattern, and propose a `.agent/profile.md` with them
   (all fields: `profiles/_template/profile.md` of the skills repository). Never guess a value.
3. Roles, never models: `mechanical`, `standard`, `strong`, `frontier` (`../_roles.yaml`; none: the session
   model, said in the first status). Each stage takes the cell of `../_stages.yaml` (`ship-wave/scripts/roles.py`
   checks it), one role above only with a written reason; `unset` is `needs-human`, never another model in silence.

## Step 1. Intake (before any code)

Open with `"$SKILLS_DIR/task-intake/scripts/ready.py" check <card.json>`: 0 go on, 3 ask the one question it prints and wait,
2 fix the card. Without `ready.py` installed, say so, fill the six fields with what the request already
says, write them in the first message, and ask at most one question: the one that changes the result.

1. Users harmed in production now: `incident-response` first; the fix comes back here, incident file
   linked in the matrix.
2. Run `task-intake` on every source; it returns when `check_brief.py --stage approved` exits 0. Write
   the brief in 3 lines: what changes, for whom, how it is proven. **The written request of the owner is the spec** when each item brings rule, value and proof: the command of item 7 with
   `--request <file with the text> --link <where it is>` makes one row per item; complete them, and
   `check_matrix.py` passes with no other OK. What it refuses is vague: `spec-bdd` and the owner OK. R3, money or
   another system: it asks `--spec`, `External effect: none`, or `## Writes` closed (`spec-bdd` step 3).
3. Work that continues a branch or PR: `"$SKILLS_DIR/deliver-task/scripts/pr_drift.sh" <wt> origin/<base>`; its output goes into the estimate.
   Measure the base again each day and before each expensive gate: `"$SKILLS_DIR/plan-and-execute/scripts/heavy_run.py" run`
   refuses one that moved (not installed: say so and run `pr_drift.sh` by hand).
4. Size and risk by Step 2 (two rows fit: the higher, `<row>: <fact>` in the matrix); `review.risk_overrides` only raises.
   Then the floor, now and not at the first scan: the planned files against the verified globs (rows 3, 4, 5 and 7)
   of `fast-lane/references/risk-paths.md`, minus `exclude_defaults` and plus `paths` of the base's
   `.agent/risk-paths.json`. A match is at least what the row forces there (R3; `T11` is R2), but not by a folder
   that holds almost the whole repository. A new dependency or 2 or more `services`: R3. Write `scan floor: <glob or package>`.
5. Plan of gates, in the `Gates:` line of the matrix: the base gates of the risk plus every row of
   `references/gate-selection.md` that applies.
6. Estimate with `plan-and-execute` Step 2 (P50, P80, P90; `references/status-and-cost.md`). Write
   `Cost ceiling: <number> <unit>` from `limits.task_cost_max`, or ask the owner before G0.
7. Open the matrix `task-intake` created; none: `"$SKILLS_DIR/deliver-task/scripts/new_matrix.py" <task> --title "<title>" --base <base>`.
   One row per sentence of the request and of each reviewer or QA comment. Answer D1 to D11. A
   matrix under `.agent/` is never committed (`references/gate-rules.md`).
8. G2 not in the plan (the matrix reads R0 or R1 and its `Gates:` line has no G2): check now with
   `"$SKILLS_DIR/deliver-task/scripts/check_matrix.py" <matrix> --stage spec --g2-skipped --base <base>`.
   G2 in the plan: `spec-bdd` Step 6 runs it, when the scenarios exist.

Go when: environment of proof, size, risk, plan of gates and matrix exist.

## Step 2. Size, risk and gates

Size S, M or L: `references/gate-selection.md` section Size.

| Risk | Effect of the change |
|---|---|
| R0 | No behavior change: text, docs, comment, formatting, config value validated elsewhere |
| R1 | Internal behavior, few callers, nothing outside the module; no contract, data or permission |
| R2 | User-visible behavior, contract between front and back or repos, new route or persisted field |
| R3 | Money, auth, permission, tenant, secrets, signing or update channel, migration of existing data, destructive or hard-to-reverse data operation, privileged screen action, cloud perimeter or identity, infrastructure that holds data, CI, workflow or pipeline change (only a step name or a `timeout-minutes`: R1), agent instruction file, new dependency or major upgrade |

| Gate | Owner skill | R0 | R1 | R2 | R3 |
|---|---|---|---|---|---|
| G0 finish line | `finish-line` | one check command | yes | yes | yes |
| G1 impact map | `impact-map` | skip | consumers only | yes | yes |
| G2 scenarios and spec, or the written request | `spec-bdd`, `test-strategy` | skip | skip | yes | yes |
| G3 design | `design-first` | modifier only | modifier only | modifier only | modifier only |
| G4 red tests, module rule | `tdd`, `software-architecture` | skip | yes | yes | yes |
| G5 implementation | `implement` | yes | yes | yes | yes |
| G6 simulated client | `client-sim` | skip | skip | yes, if a build ships | yes |
| G7 independent review | `review`, `secure-review` | gate + 1 pass (`mechanical`) | gate + 1 pass (`standard`) | 1 reviewer | 3 seats (Spec, Guard, Security with `secure-review`), round 2 on delta |
| G8 delivery | `ship`, `work-communication`, `clear-writing` | yes | yes | yes | yes, merge only with owner OK |

Rules of the tables: `references/gate-selection.md`.

## Step 3. Run the gates in order

1. For each selected gate: call the owner skill by name, collect its evidence, link it in the matrix
   row, check the gate's "Go" line. No Go, no next gate.
2. Follow `references/gate-rules.md`: OK points, decision format, failures, scope, bounded tests.

## Step 4. Time, status and cost

1. Midpoint check at half of the P50. Deviation above `estimates.deviation_stop` (default 30%): stop
   and give the owner the cause, the new number and the numbered options.
2. Environment problem: stop and report at `limits.env_problem_cap_min` (default 30 min).
3. At `limits.open_prs_max` open PRs (default 5), the oldest open PR comes next.
4. Cost at 80% of the ceiling: tell the owner. At 100%: stop and ask continue or cut.
5. A stop holds even when the request says "keep going" or "no need to ping me".
6. Every status is the table of `references/status-and-cost.md`: phase, what is missing, who holds it, when;
   a stop adds the options, their cost in hours and one recommendation.
7. A task that ends before `ship` writes its `records.friction` lines (`ship` Step 8).

## Step 5. Close

1. Re-read the delivery against the matrix, row by row; a claim without evidence is removed or proven.
2. Ask the owner, before the exit package, every value or branch in the diff that no source states:
   "Decisions to confirm", `task-intake` Step 4 format.
3. Record estimated vs real at `records.deliveries` and, when set, `estimates.history` (`plan-and-execute`
   `record_actual.py`, active hours from the transcripts); write `Missed by internal review: <N>`. No such field in the profile: `deliveries.md`
   or `incidents.md` in `.agent/matrix/` of the main checkout (a removed worktree deletes its own), and
   propose the field in the report. Then the close check, never skipped:
   - G2 in the plan: `"$SKILLS_DIR/deliver-task/scripts/check_matrix.py" <matrix> --stage close --spec <spec> --base <base> --deliveries <records.deliveries> --incidents <records.incidents>`
   - G2 not in the plan: `"$SKILLS_DIR/deliver-task/scripts/check_matrix.py" <matrix> --stage close --g2-skipped --base <base> --deliveries <records.deliveries> --incidents <records.incidents>`

   It exits 0. With `estimates.history` in the profile it fails until the real time is recorded, and prints the line to run.
4. Each defect a human or QA found that our review missed: a regression test (`tdd`) and one line in
   `review.team_rubric`.
5. New business rule: one line in `records.rules_index`. Closed decision: `decision-record`.
6. A manual sequence repeated in 3 deliveries becomes a script; an access or money rule is tested code.
7. Final report in at most 5 lines: state, what entered, decisions to confirm (each autonomous one as `Ruling: decision, why, cost if wrong`), what is out, evidence.

## Handing work to a subagent

Open the brief with the three lines of `plan-and-execute/references/subagent-brief.md`: first action, invoke `deliver-task` with the skill mechanism of the tool (none: read its `SKILL.md`); a root cause only with evidence from the real environment, never inferred; the report lists the skills used. Read that line first: none listed, no gate it claims is evidence.

## Never

- Code before the spec is approved when G2 applies. A PR per attempt. A draft PR as a shortcut.
- Run the full suite, project lint or quality server outside the pre-PR check (`ship` Step 1: whole once, then what `rerun_scope.py` says).
- Report a gate as passed from memory or from a subagent's word.
- Cross the write boundary of another project in the same session.
