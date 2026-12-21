---
name: finish-line
description: Defines the finish line of a task as a verifiable goal outside the code (installed app, staging route, clicked screen, CLI on the real machine), writes it as an executable script before the first commit, and runs the build-fix loop against it with a ceiling of rounds and cost, a stop rule, and proof sent to the owner. Gate G0. Gatilhos "linha de chegada", "como provo que funciona", "roda até passar", "prova no ambiente real", "definition of done", "finish line", "loop until it works", "prove it in staging".
---

# finish-line

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

"Green suite" is not a finish line. A finish line is a state of the real world that a script can
observe: the app installed and the screen showing X, the staging route answering Y, the CLI on the
target machine printing Z. It is written before the first commit and the work loops until it passes,
inside a ceiling.

## Step 0. Load the profile

Read `finish_line.default`, `finish_line.driver`, `finish_line.max_rounds`, `finish_line.max_cost`,
`finish_line.owner_channel`, `environments.local`, `environments.staging` (where the build runs),
`environments.distribution` and `environments.test_accounts_env` (test accounts by env var name).

## Step 1. Write the finish line (G0)

Create `finish-line.md` next to the matrix (`<task>-finish-line.md` in a folder that other tasks share, as
the default `.agent/matrix/`) from `references/finish-line-template.md`. Every
functional requirement maps to at least one finish line (one may cover several); the task finish line is
the set of them. Each one has:

1. **Goal**: one sentence about an observable state outside the code, in the target environment.
   Bad: "tests pass", "endpoint implemented". Good: "on staging, a user of role X uploads a 10 MB file
   and sees it listed with status 'processed' within 30 s".
2. **Environment**: where it runs (local full stack, staging, installed build, device) and which build
   id or commit it runs against. No distribution path yet (`environments.distribution` empty, no
   staging, no installer): building it is the FIRST task of the plan, before the feature code, so
   every round of the loop runs on a distributed build (`delivery-pipeline`).
3. **Script**: path of an executable script (Playwright, CDP, CLI, HTTP API, device automation) that
   exits 0 only when the goal holds. Recipes in `references/drivers.md`.
4. **Pass criterion**: the exact assertion, with the value the user would see. A bug reported with a
   screenshot: the assertion reproduces the exact state of that screenshot, not a nearby symptom.
5. **Positive control** (a known-bad case the check must catch): a run or a fixture where the check
   must fail (or must find the known event).
   A check that can never fail proves nothing. Never suppress errors in the check command.
6. **Evidence**: what the script saves per step (screenshot, video, response body, log excerpt) and where.
7. **Ceilings**: write max rounds (a number) and max cost (a number with a unit: minutes, tokens or
   money) copied from `finish_line.max_rounds` and `finish_line.max_cost`, or tighter. A profile
   without them: ask the owner before round 1.
8. **Owner channel** (owner: see `deliver-task/references/glossary.md`): how the proof reaches the owner.

Proof budget: one table `claim | owner of the proof | smallest evidence`, each claim once; state the
owner cannot show is made visible by a verification affordance (`references/evidence.md`).

Run the script once before any code change. It must fail for the reason the task exists. If it passes
already, the task is wrong or the script is: stop and find out which.

Go when: script on the task branch at the path of its `Script:` line, first run red for the right reason, positive control shown.

## Step 2. The loop

Each round: build, distribute to the environment, run the script, record the round in the ledger
with `"$SKILLS_DIR/finish-line/scripts/loop_ledger.py" <ledger.json>` (`init --max-rounds N --max-cost C --cost-unit min` once, then
`record --build <id> --result fail|pass --cost <n> --signature "<first failing assertion>" --evidence <path>`
per round, then `status`). On a box other agents share, set the environment first: own worktree,
`XDG_RUNTIME_DIR`, one build directory per worktree (`test-strategy/references/shared-environment.md`).

The verdict of a round is not the builder's. Before `record`, an evaluator agent that did not write the
code (role `standard`) reads the evidence of the round against the pass criterion. Then ONE `record` per round:

- script exit 0 and the evaluator agrees: `--result pass --note "evaluator: agree"`;
- script exit 0 and the evaluator disagrees: `--result fail --signature "disagree: <assertion>"`, a script
  bug (below): the script gains that assertion;
- script exit not 0: `--result fail` with its first failing assertion.

`record` and `status` print the decision and exit with its code; only 2 is an error (usage, bad ledger). A
code from 10 to 40 means the round was recorded: never record it again. Obey the decision:

| Decision | Meaning | Action |
|---|---|---|
| 0 `CONTINUE` | below ceilings, progress being made | classify the failure (below), fix, next round |
| 10 `PASS` | passed on the build that will ship, with no earlier fail on the same build | go to Step 3 |
| 40 `FLAKY` | same build both passed and failed | not a pass; treat as a bug with `debugging` and `tdd` |
| 30 `STUCK` | the same failure signature 3 rounds in a row | stop; escalate the model role one step with a written reason, or ask the owner |
| 20 `CEILING` | max rounds or max cost reached | stop; report state, ledger and best evidence to the owner |

Classify each failure before touching anything:

- **Product bug**: `debugging` for root cause, then `tdd` writes the failing test, then `implement` fixes.
  Every bug becomes a test; the finish-line script alone is not the regression guard.
- **Script bug**: fix the script only with the diff shown and the reason written in the ledger.
  Never weaken an assertion, widen a timeout to hide slowness, or skip a step to get a pass. Then commit
  the fix and build from that commit, for a new build id: a pass and a fail on one id read as `FLAKY`. So
  the script lives in the repository, never outside git.
- **Environment problem**: at most `limits.env_problem_cap_min` minutes, then stop and report.

Rules of the loop:

- One code state, one run. Do not rerun the same script on the same build hoping for green.
- Fix all failures seen in a round together; one failure often hides the next, so the script runs the
  whole journey to the end, collecting every failure, not stopping at the first (a journey script runs
  with `"$SKILLS_DIR/client-sim/scripts/run_journey.py" --all`; `"stop_on_fail": true` only on a step whose failure
  makes the rest meaningless, such as login).
- The loop never edits the goal. Changing the goal is a spec change: back to `spec-bdd` and owner OK.

## Step 3. Proof to the owner

On `PASS`: send through `finish_line.owner_channel` one message with the state, the build id, the
environment, and the evidence (screenshot or short video per finish line). Then write the evidence
links in the matrix rows. On `CEILING` or `STUCK`: stop. No new round and no
deploy-and-rerun until the owner decides. Send the same message through `finish_line.owner_channel`
(name the channel and its address) with the state, what failed, the ledger summary, and the decision
you need.

## Claims need fresh evidence

Before any word of success ("done", "fixed", "passing", "works"), run the command that proves it in
this state of the code and read its output. "Should work", "probably" or a satisfied tone without that
output is a false claim.

Table of claims and the evidence each needs: `references/evidence.md`.

Server barrier: the profile gate and the secret scan (gitleaks) run in pre-commit and again in CI as
a required status check on a protected branch. "Done" means that check is green there, not that a
local hook passed. Never skip a hook (`--no-verify`, `-n`); an override needs the owner OK and is
cited in the next report.

## Never

- Declare the finish line met from a test suite, a subagent report, or a run on a different build.
- Count a check that has no positive control.
- Leave harness scripts or test binaries on the owner's machine after the run.
