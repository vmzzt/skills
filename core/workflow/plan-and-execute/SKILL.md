---
name: plan-and-execute
description: >-
  Turns an approved spec into small tasks (files, test first, command, done criterion), estimates and
  roadmaps, runs checkpointed batches and parallel agents (one writer per file). Also the deadline told
  for one card or review, and SIZING ONLY: estimate, roadmap or the day each wave ends, no code, no
  gates. Gatilhos: "qual o prazo", "quando entrega", "how long will this card take", "só dimensionar",
  "só estimar", "sizing only", "planeja", "quebra em tarefas", "estima em horas", "roadmap",
  "paraleliza", "abre subagentes", "worktree", "implementation plan", "dispatch subagents".
---

# plan-and-execute

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

A plan is good when an agent with zero context could execute it without asking, and when each step
ends in a check that a machine can run. Owner of the step between G2 (spec approved) and G4 (red
tests). Called by `deliver-task` for size M and L, and by itself for a roadmap.

## Step 0. Inputs

1. Project profile: `gate.area_tests`, `limits.local_subagents`, `estimates.history`,
   `estimates.wave_history`, `records.matrix`, `status.language`.
2. The approved spec (`spec-bdd`), the impact map (`impact-map`) and the finish line (`finish-line`).
   No approved spec where G2 applies: stop, that comes first.
3. Underspecified request (goal, scope, done or constraint unclear and not answerable from the code,
   the tracker or the repo rules): ask at most 3 must-have questions in one message, each multiple
   choice with a recommended default. Search before asking (repo, tracker, past sessions); never ask
   what is within reach.

Roles: `strong` writes the plan and orders the tasks; `standard` executes tasks already written;
`mechanical` runs the checks.

## Step 1. Write the plan

File `plan.md` next to the matrix (`<task>-plan.md` in a folder that other tasks share, as the default
`.agent/matrix/`), from `references/plan-template.md`. Header: goal in one sentence,
approach in 2 or 3 sentences, stack, link to spec and finish line.

Fields of each task (id, scenario ids, files, steps, command with expected output, done when, hours, waits on, depends on, owner) and their rules: `references/task-fields.md`.

Rules:

- Code in the plan when the shape matters (signature, schema, test body); prose like "add
  validation" is not a step.
- Every task is a vertical slice: test and code together. Never "all tests first, all code later".
- YAGNI: a task that no scenario needs is cut and listed in "Out of scope".
- A task bigger than 1 day of agent hours is split. Size L: slices of at most 1 day, each ends in a
  review on its delta (`review`). PR per slice (`delivery.pr_granularity: slice`, default) or one PR
  per wave (`wave`): then each slice is reviewed on its delta only, the wave's PR is opened once, and
  the plan names the wave of each task. Publishing rule: `ship`, section Never.
- Run `"$SKILLS_DIR/plan-and-execute/scripts/check_plan.py" plan.md [--spec spec.md]`. It must exit 0: every task has files,
  command, done criterion, hours and owner; every scenario of the spec is served by a task; no
  calendar day words; no cycle in `Depends on`.

## Step 2. Estimate with fronts, not with a queue

Sizing only (no code asked): this step and Step 3 are the whole job after `task-intake` and
`impact-map`; stop after the report, no `check_plan.py` file is needed when no plan is written.

1. Draw the fronts before the number: what is sequential by nature, what runs in parallel (at most
   `limits.local_subagents` writers plus the conductor), where the review of task N runs while task
   N+1 is built.
2. Never invent hours per item. Each item gets a reference class and a risk, and the number comes
   from what deliveries of that class really cost (`estimates.history`, a CSV outside the repository;
   columns and classes: `references/estimation.md`). Classify each item (class, R0 to R3, uncertainty
   factors with a probability) with
   `"$SKILLS_DIR/plan-and-execute/scripts/estimate.py" --classify items.csv` only when the owner opted in
   (`SKILLS_EXTERNAL_JUDGE=jev` and `TYPESAFE_API_KEY` set; a key alone is not consent, and `off` blocks it);
   otherwise the `strong` role classifies with the same rubric. The classifier never gives
   hours.
3. Granularity: one item is one PR. Give each item its `wave` (the delivery that ends in a merge and
   a clicked test), its `owner_ok` and `clicked_test` counts and its `modules`. An item that is R3,
   touches 2 or more modules or is a whole wave prints `SPLIT`: split it, or make it its own wave.
4. Run `"$SKILLS_DIR/plan-and-execute/scripts/estimate.py" items.csv --history <estimates.history> --wave-history <estimates.wave_history> --agents <N>`
   plus `--wait-ok` and `--wait-clicked` when the profile has them: the script alone reads only block YAML of `.agent/profile.md`.
   It prints two layers. PR layer: P50, P80 and P90 per item and on the total in agent hours (Monte
   Carlo sum, never a sum of the high ends) and the agent-hour critical path; this sizes the work and
   is never a duration. Wave layer: clock hours per wave from waves really measured (first commit to
   merge and clicked test), on the wave path, with waits per owner OK and per clicked test. The date
   comes only from the wave layer. Promise P80; show P50 and P90 beside it.
5. Report both layers and say where each wait came from: measured, the profile keys
   `estimates.wait_per_owner_ok_h` and `estimates.wait_per_clicked_test_h`, or the default the
   script names. No wave history: no clock hours and no date, say so. `ALERTA` (a total under half
   of the similar historic waves), `SPLIT` and "thin reference" lines go into the report as printed.
6. Checkpoint: at half of the P50 of the wave path (or at the end of the first wave), compare done
   work with the plan; deviation above `estimates.deviation_stop` (default 30%): stop, give the owner
   the cause and re-estimate.
7. Dates: by default none, only hours and the order. With `output.projected_dates: true`, add ONE
   last line "Projected dates (<time zone>, ...): P50 <ISO date hh:mm>, P80 ..., P90 ...", the line the
   script prints from the wave layer when that key is true (no line printed: no date). Never a weekday
   name, never inside the plan or the task table, never from agent hours.

### One card or one review: the date told to a person

Before any time or date goes out to anyone, run `"$SKILLS_DIR/plan-and-execute/scripts/quote.py"` and send its lines as
printed (at most 3: work, slack with its reason, date with time zone). It needs no plan and no wave history.

- First answer the date that matters to the other side (`--needed-by`; `none` only when they said there is none).
- Then say if the base moved: `--branch <wt>=origin/<base>` per open branch (`none` only when no code exists yet). Each file
  in conflict is time of its own, and so is the full check: one round per PR (`--gate` or `--check`, `--prs`) plus the queue.
- The number is `active_h` of every delivery of the class, P50 to P90: time with an agent at work, not the sum of the
  agents nor the clock. A class with under 5 of them takes a declared `--work` range, printed as not calibrated.
- Exit 3 is a question or a cut to make, never a number to guess: a total above a senior's hours goes out only with its
  reason, and a date past the limit only with the possible cut.
- `quote.py --precision` shows, per class, the median error and how many deliveries fell inside the P80 and the P90.

Rules, windows and waits: `references/estimation.md`, "The date told for one card".

## Step 3. Roadmap (several tasks or a version)

A roadmap is an ordered list of tasks by dependency with agent hours, never "day 1, day 2"; rules for versions and for two tasks on the same files: `references/task-fields.md`.

## Step 4. Execute in batches with checkpoints

1. Read the whole plan critically before the first task. Gaps, contradictions or a step you do not
   understand: raise them to the owner now, in one message, with a recommendation each.
2. Work in an isolated workspace (Step 5, worktrees), never on the default branch.
3. A batch is at most 3 tasks, or one slice of size L. For each task: run each command of its steps,
   compare the output with the expected output written in the plan, and mark the task done only
   when the "Done when" command printed the expected line; copy that line into the checkpoint.
4. End of batch: show what changed (diff stat), the command outputs (summary lines with exit code)
   and the matrix rows updated. Then continue, unless the owner's OK is a listed checkpoint.
5. A task with several independent subtasks can fan out to subagents (Step 5).
6. In an autonomous run keep the state files of `references/plan-template.md`; a commit is a
   checkpoint, never a place to end the turn.

## Step 5. Parallel agents (method: `references/parallel-agents.md`)

A batch of several ready tickets run end to end with one owner approval is `ship-wave`, which uses
these rules for each wave.

The rules that never bend:

1. Fan out only independent domains (different files or subsystems, different causes, read-only
   questions); never parts that may share a cause, a file, a database, a port, a build dir or a
   lockfile, or whose contract is not written.
2. One writer per file, per branch and per worktree, listed in `owners.txt`; after each round, once per front,
   `"$SKILLS_DIR/plan-and-execute/scripts/ownership.py" owners.txt --worktree <wt> --base <merge-base> --by <agent>=<branch>`
   exits 0 (without `--by` it does not check who changed each file).
3. Worktree checked as ignored, clean lockfile install with the project hooks reinstalled, the
   baseline of `implement` Step 1.3; removal only after merge or a typed discard.
4. The brief opens with the three fixed lines of `references/subagent-brief.md` (first action: invoke
   the entry skill with the skill mechanism, or read its `SKILL.md` when there is none; for a
   bug or defect, a root cause only with evidence from the real environment, never inferred; the
   report lists the skills used), then carries the ready card (`tools/brief.py --card`), the task text,
   owned and read-only paths, an exhaustive done criterion; the cheapest role; no nested subagents; at
   most `limits.local_subagents` writers.
5. Two-stage review per task by another agent (spec compliance, then quality); claims rechecked by
   the diff and one command, outside edits sent back; integrate in dependency order with
   one gate run and every background job stopped.
6. Every heavy command (whole suite, browser, quality analysis, build) enters by one door, one name per command:
   `"$SKILLS_DIR/plan-and-execute/scripts/heavy_run.py" run --name <gate> --repo <wt> --base origin/<base> -- <command>`.
   It refuses (exit 3, with the command that solves it) an old or drifted base and uncommitted code, answers a
   green gate without running it, keeps one queue with a deadline and says when the output stalls; the gate of
   the longest path takes `--priority critical`. A refusal is work to do, never a reason to run the command
   bare. No remote or no `flock` (exit 2), a wave, a house queue: `references/heavy-run.md`. Other background jobs: at most
   `limits.background_jobs` (default 2), each with a `timeout`.

## Step 6. Stop rules

Stop the batch at once, write the state and ask, when:

- a command output differs from the expected one and the cause is not obvious in 1 look
  (`debugging` before any fix);
- the plan has a gap that blocks the next step, or an instruction is ambiguous;
- the same check fails twice after a fix;
- a step needs an action the profile lists under `human_ok`;
- the deviation passes `estimates.deviation_stop` (default 30%) of the task hours;
- `heavy_run.py` reports a stall or a deadline (Step 5.6).

Queue discipline: the owner orders the queue. Every side lead becomes one line in the parking file
and is worked only if it blocks the gate of the active item (relevance test: "does the gate pass
without it?"). Time box per item: 3 commits, or about 3 hours with no commit and the gate not
closer. At the box: record the unknown, write a failing test that names the gap, move to the next item.

Never force through a blocker, never invent the missing piece. A time box given by the owner ends
in a closed delivery: near its end, open no new front, converge, and stop what cannot finish.

## Step 7. Close

1. Re-read the plan against the result: each task done with its evidence, or moved to "Out of scope"
   with the reason.
2. Every decision taken without the owner is a line `Ruling: decision, why, cost if wrong` in a
   section "Autonomous decisions" of the report; none taken: say so.
3. Report the pending list as a delta: what closed (one evidence line each), what entered new, what
   stays open by severity, and the counts.
4. Record estimated vs real of each delivery in `estimates.history` with
   `"$SKILLS_DIR/plan-and-execute/scripts/record_actual.py" --history <estimates.history> --id <id> --class <class> --risk <R> --transcripts <agent transcripts> --p50 <h> --p80 <h> --p90 <h>`
   (the forecast of `quote.py`; active and agent hours measured from the transcripts, never typed); add `--clock-h`, `--human-wait-h`,
   `--review-wait-h` and `--ci-wait-h`. Its line says whether the real fell inside P80, and the next `quote.py` of the
   class already uses the row. The close fails without it (`record_actual.py --check`). At the end of each wave, append
   one row to `estimates.wave_history` (columns: `references/estimation.md`, Wave history).

## Never

- Code before the plan passes `check_plan.py` when the size is M or L.
- Estimate as one person in a queue, or plan in calendar days; a date only as the one projected-dates
  line, only when `output.projected_dates` is true, or as the line `quote.py` prints for one card.
- An hour number per item that no reference class produced, or a total that adds the high ends.
- A duration or a date from agent hours; agent hours size the work, the wave layer gives the clock.
- A time or date said to a person from memory, or the limit of the other side given back as our date.
- Mark a task done from a subagent report without reading its diff and command output.
- Run a heavy command outside `heavy_run.py`, or chain jobs by waiting on a process match.
- Edit the plan silently while executing; a change of plan is written, with the reason, in `plan.md`.
