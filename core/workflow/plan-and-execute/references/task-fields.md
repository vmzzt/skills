# Fields of a plan task

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

| Field | Rule |
|---|---|
| Id and title | `T3: reject expired invitation` |
| Scenario ids | which spec scenarios it serves (`S3`, `S4`) |
| Files | exact paths: create, modify (with line range when known), test |
| Steps | 2 to 6 steps of a few minutes each: write failing test, run it red, minimal code, run green, refactor, commit |
| Command | the exact command per check, with the expected output (`1 failed: "invitation expired"`, then `1 passed`) |
| Done when | an exhaustive, checkable criterion ("each row of the error table has a test and passes"), never "implement X" |
| Hours | P50 agent hours of the task from `estimate.py` (its reference class), 0.5 h steps; P80 in the estimate table |
| Waits on | approval, access, machine, other person; written apart from the hours |
| Depends on | task ids that must finish first |
| Owner | which agent or front writes it, and the files it owns (Step 5) |

A roadmap is an ordered list of tasks by dependency, each with agent hours and its waits on others.
Never "day 1, day 2". A version or wave is one theme, named by a word, never by an invented version
number. Control question before pushing a finished and proven item to a later version: "why does it
not enter now?" No technical answer: it enters.

Two tasks of the roadmap that change the same files: write the merge order and who integrates. The
second starts from the tip of the first branch or waits for its merge; never two PRs on the same files
in parallel without that line. Check the overlap before both start with the drift script of
`deliver-task` (`"$SKILLS_DIR/deliver-task/scripts/pr_drift.sh" <wt> <first-branch>`).
