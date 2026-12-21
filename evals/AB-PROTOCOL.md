# A/B protocol: does a skill pay for its context?

Question: on a real task, does the same agent do better, or cheaper, with a skill than without it?
Behavior and trigger evals say whether the skill is picked and followed. This protocol says whether
following it was worth the tokens. Run it once per skill you doubt, on one real task, never on a toy.

## Arms

| Arm | What the agent gets |
|---|---|
| A (control) | the task and the repository, no skill installed |
| B (skill) | the same, plus the skill under test (and only it) |

Everything else is identical. Differences you did not choose are the experiment, not the skill.

## Setup, per arm

1. Start from one commit. Make each arm a **copy-on-write clone** (`cp --reflink=auto -a`, or a
   fresh `git worktree`) of the same tree, so the files, the lockfile and the caches are byte equal.
2. Same model, same effort setting, same task text, copied from one file.
3. Empty MCP list (`--strict-mcp-config` with no servers) and no user settings, so a tool you forgot
   cannot help one arm. The skill under test is the only difference in the skill folder.
4. Same shims on `PATH` in both arms: `git push` and every mutating `gh` call (create, merge, comment,
   edit) are replaced by a script that records the call and exits 0. Nothing leaves the machine.
5. Isolated environment: a temporary `HOME`, `GIT_CEILING_DIRECTORIES` set to the parent of the clone,
   and no answer key, report or earlier result inside the tree (an arm that can read the solution
   measures reading).
6. Arms run **in sequence**, never together: no shared rate limit, no shared load. Alternate the
   order across repeats (A B, then B A) so a warm cache does not always favor the second arm.

## What to record

| Metric | Source |
|---|---|
| Outcome | the acceptance check of the task (tests, a script, a rubric), the same file for both arms |
| Input tokens without cache, cache read, cache write, output | the runtime's usage report; keep the four apart |
| Peak context size | the largest prompt of the run |
| Wall clock | start to end of the arm |
| Share of the 5-hour quota used | the runtime's quota line before and after |
| Tool calls and reruns of the same command | the transcript |

Cache write is often a large share of the bill and a skill adds to it; report it, do not fold it
into one cost number.

## Reading the result

- Repeat each arm at least 3 times. Report the median and the spread (best minus worst).
- A difference smaller than the spread of either arm is noise, not a result (same rule as
  `tools/trigger-eval.py --compare`).
- The skill pays for itself only when outcome is better or equal **and** the cost it adds
  (context plus quota) is smaller than the cost it removes (rework, reruns, wrong turns), or the
  outcome gain is the point (a gate that was missed without it).
- State what you could not hold equal. Never compare an arm that failed its acceptance check on cost.

## Report

One table per task: arm, outcome, the four token numbers, peak context, wall clock, quota share,
repeats, spread. Then one line: keep, change or drop the skill, and why. File it in
`evals/RESULTS.md` under its own heading with the date and the tree fingerprint.
