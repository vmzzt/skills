# Parallel agents

Method loaded on demand by `plan-and-execute` (Step 5).

Parallel agents multiply output and multiply collisions. The rules here keep the speed and remove
the collisions: independent scope, one writer per file, isolated checkouts, briefs that stand alone,
and nothing believed without the diff. Used by `deliver-task`, `review` and `debugging` (several unrelated
failures) through `plan-and-execute`.

## Step 0. Inputs

Profile: `limits.local_subagents` (writers at once on this machine), `limits.remote_agents` if any,
machine load rule, role table (`install/roles.<tool>.yaml`). The plan (`plan-and-execute`) with
owners per task, or the list of failures or questions to split.

## Step 1. Fan out only independent domains

Fan out when each part can be understood and finished without the others: different files,
different subsystems, different failing tests with different causes, read-only questions.

Do not fan out when:

- failures may share a cause (fix one, others may vanish): investigate together first;
- the parts edit the same files or the same shared resource (database, port, build dir, lockfile);
- you do not know yet what is broken (exploratory debugging);
- the integration contract between parts is not written (field names, payload shape). Write it
  first, then fan out.

## Step 2. Ownership

Write `owners.txt` next to the plan, one line per agent: `<agent> <path glob> [<path glob>...]`.

- **One writer per file.** Every path a task changes has exactly one owner. Other agents in the
  same round are read-only on it.
- **One writer per branch.** Never commit, rebase or force-push on a branch another agent or person
  owns without agreeing first; authorship of a PR never grants the right to merge it.
- **Real parallel edits get one worktree per front**, never two writers in one checkout.
- `git stash` only as `git stash push -m "<front>: <what>"`; read `git stash list` before `apply`,
  `pop` or `drop`. A destructive stash command runs alone, in its own call, after checking content.

After each round run `"$SKILLS_DIR/plan-and-execute/scripts/ownership.py" owners.txt --worktree <wt> --base <merge-base>`: it fails
when a changed file has no owner, two owners, or was changed by an agent that does not own it.

## Step 3. Worktrees

1. Location: the folder the profile names; else an existing `.worktrees/`; else ask once.
2. A worktree inside the repo needs the folder ignored: `git check-ignore -q .worktrees` must succeed
   before `git worktree add`. Not ignored: add it to `.gitignore` in a separate commit first.
3. `git worktree add <path> -b <branch per branch.pattern> <base>`; install dependencies from the
   lockfile (clean install; reuse a dependency folder only when its lock metadata matches).
4. Baseline: run the area tests once. Red baseline: report it and get a decision before building on
   it; you cannot tell new failures from old ones otherwise.
5. Removal is its own command, after the branch is merged, parked with the owner's OK, or
   discarded with typed confirmation (`ship`).

## Step 4. The brief

The subagent knows only the brief. Give the full task text, never "read the plan". Template:

```
Goal: <one sentence>
Context: <where this fits, 3 lines; the contract with the other fronts>
Scope: you own <paths>. Read-only: <paths>. Do not touch anything else.
Inputs: <error output, test names, spec scenario text, file:line>
Constraints: <no new dependency; do not change tests to pass; no widening timeouts>
Steps: <from the plan>
Done when: <exhaustive and checkable: "the 3 tests in X pass; area run 0 failed; diff only in owned paths">
Return: changed files, command outputs (summary line and exit code), open questions, what you did NOT do.
Questions: ask before starting if anything is unclear; do not guess.
```

Role per task: cheapest that can do it (`mechanical` for search and runs, `standard` for written
tasks, `strong` for causes, design and review); climb with a written reason. Read-only agents never
get secrets; nobody gets more access than the task needs. A subagent opens no subagent.

## Step 6. Two-stage review per task

After each implementer task, before the next task builds on it:

1. **Spec compliance** (agent that did not write it, gets the task text and the diff): everything
   asked is there, nothing extra. Missing or extra = back to the implementer, then review again.
2. **Code quality** (only after stage 1 passes): `review` dimensions and the clean code rules of `implement`.
   Important findings are fixed and re-reviewed before the task counts as done.

At the end, one review of the whole change (`review`), sized by risk.

## Step 7. Verify and integrate

1. A subagent's report is data, not fact. Read its diff (`git diff <base>...<branch>`), rerun the
   one command that proves its claim, and say which claims you could not check.
2. Check collisions: `ownership.py`, then merge the fronts into the task branch in dependency order.
3. One gate run on the integrated state (`implement` gate, once per code state). A conflict is a bug:
   `debugging` explains why both sides touched it and which test guards the merged behavior.
4. Kill every background job you started; each had a PID and an end condition written down.

## Parallel sessions (separate top-level sessions)

Same rules, plus: one session per write boundary (one project, one identity, one tracker token);
each session writes only in its own front; a read-only coordinator session may read all fronts and
dispatch, never write. A session that finds a conflict with another front reports it to that front
instead of fixing it.

## Never

- Two writers on one file, one branch or one checkout.
- A brief that says "fix the tests" or "read the plan" without scope, inputs and done criterion.
- Accept "done" from a report without the diff, or skip a review stage, or review quality before spec.
- More local writers than `limits.local_subagents`; heavy suites from two agents on one machine.

## Parallel agents (method: `references/parallel-agents.md`)

1. Fan out only independent domains: different files or subsystems, failures with different causes,
   read-only questions. Never when failures may share a cause, parts edit the same file or shared
   resource (database, port, build dir, lockfile), or the contract between parts is not written yet.
2. Ownership: `owners.txt` next to the plan, one line per agent with its path globs. One writer per
   file, one writer per branch, one worktree per writing front. Named stashes only
   (`git stash push -m "<front>: <what>"`). After each round:
   `"$SKILLS_DIR/plan-and-execute/scripts/ownership.py" owners.txt --worktree <wt> --base <merge-base>` must pass.
3. Worktrees: folder from the profile; `git check-ignore -q <folder>` succeeds before
   `git worktree add`; clean install from the lockfile (`HUSKY=0 npm ci` in a project with husky, then
   `pre-commit install` or the hook setup of the project, so hooks run in the worktree); area tests
   once as baseline (red baseline: report and get a decision). Removal is its own command, after merge
   or typed discard.
4. Brief: full task text (never "read the plan"), owned and read-only paths, inputs, constraints,
   exhaustive done criterion, what to return. Cheapest role that can do it; a subagent opens no
   subagent; at most `limits.local_subagents` writers on this machine.
5. Two-stage review per task by an agent that did not write it: spec compliance first, then code
   quality. A report is data: read the diff and rerun the one command that proves each claim; list each claim you could not
   recheck as `not verified`. An edit
   outside the files of the task is a finding sent back to the agent that wrote it (revert or move it to
   the task that owns the file); the reviewer never fixes it.
6. Integrate in dependency order, one gate run on the integrated state, kill every background job.
   Parallel top-level sessions: one per write boundary; a coordinator session only reads.
