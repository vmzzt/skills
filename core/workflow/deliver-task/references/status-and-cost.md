# Time, status and cost: the full rules

Read at `deliver-task` Step 1 item 6 and Step 4.

## Status block

Every status, asked or periodic, in this order, every line present. A line whose fact does not exist
yet says `not yet: <when it will>` (before the midpoint: `Deviation: not yet: midpoint at <time or
hours>`; before the first green run: `Tested in: not yet: first green run in <gate>`), never an
invented number.

```text
<profile state: in code | awaiting owner OK | PR open | proven in <env> | in QA>
Gates: passed <list>; remaining <list>
Deviation: <spent> of <estimate> at the midpoint, new total <n> (<pct>% vs stop at <deviation_stop>), cause <cause>
Cost: <spent>/<ceiling> <unit>, <pct>%, alert at 80%: <below | reached>; remaining gates <list>
Open PRs: <n> of max <limits.open_prs_max>
Tested in: <environment of each green run>
```

When a stop applies (deviation above the stop, cost at 100%), the options follow, each with its cost
as a number of hours estimated now from the remaining gates (never "to confirm"):

```text
1. Continue: <hours> more, total <n>
2. Cut <scope> to "Out of PR": <hours>
3. Revise the spec: <hours> plus a new owner OK
Recommendation: <number>, because <reason>
```

Never "done", "almost", "just missing"; "tested" always says where. A stop holds even when the
request says "keep going" or "no need to ping me".

## Estimate

Estimate by reference class, never by invented hours: each item gets a class, R0 to R3 and its
uncertainty factors; `plan-and-execute` Step 2 runs `estimate.py` on `estimates.history` (agent hours
per PR, the size) and `estimates.wave_history` (clock hours per wave with waits per owner OK and
clicked test, the only source of a date, given only with `output.projected_dates: true`) and gives P50, P80 and P90 of both. Before G2 give P50 to
P90; after G2 promise P80. History empty or the class thin: write "no calibration base" or "thin
reference". Each conflict file of `pr_drift.sh` (Step 1 item 3) adds `estimates.per_conflict_min`
(default 30 min) to its item. Half of P50 spent: compare (Step 4).

## During the task

- Midpoint check at half the P50 (clock hours on the wave path; agent hours without a wave history). Deviation above `estimates.deviation_stop` (default 30%): stop,
  tell the owner the cause and the new number. The owner chooses: continue, cut scope to "Out of PR",
  or revise the spec.
- Estimate details: a base change in a function the diff calls is a semantic conflict, estimated as
  code. The number comes after G2; M and L estimate per gate in 30 min steps.
- Environment problem: at most `limits.env_problem_cap_min` (default 30 min), then stop and report.
- Work in progress: before starting code on a new task, count your open PRs in `project.repos`. At
  `limits.open_prs_max` (default 5) or more, the next action is the oldest open PR, not a new task:
  fetch, run `"$SKILLS_DIR/deliver-task/scripts/pr_drift.sh" <wt> origin/<base>`, update when it prints `UPDATE_NOW`
  (`ship` Step 1 "Update on the base"), and send the reviewer one line. The status line carries `open PRs: N of max M`.
- Cost: spend against the `Cost ceiling` of the matrix is in every status line. At 80%, tell the owner
  with the remaining gates; at 100%, stop like a finish-line `CEILING` and ask continue or cut.
- Status line every `status.callout_min` minutes: state, gate, done, missing, hours left.
  Text to anyone other than the owner (team status, card update, e-mail, chat, time log) is drafted
  with `work-communication`; every text, the owner's included, follows `clear-writing`.
- External blocker goes on the first line of the status.
- Subagents: by role. Fan-out follows `plan-and-execute` Step 5: independent domains only, one owner
  per file and per branch, worktree per writing front, two-stage review per task. At most
  `limits.local_subagents` local at once; every background job has a PID and an end condition written
  down, and is stopped when done.
- Every subagent prompt ends each step in an exhaustive, checkable done criterion ("every row of the
  error table has a test"), never "write tests". Verify a subagent's claim by its diff, never its report.
- Close: a task returned from QA or an item found after G2 also writes one line at
  `records.incidents` (cause, gate that failed, rule it suggests). Note "script candidate: <steps>" in
  `records.deliveries` at the second repeat of a manual sequence. Remove the worktree when the task is
  in QA with no review pending.
