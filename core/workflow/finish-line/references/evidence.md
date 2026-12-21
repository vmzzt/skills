# Claims and the evidence they need

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

| Claim | Needs | Not enough |
|---|---|---|
| Tests pass | the run's summary line with 0 failed, this code state | an earlier run, "should pass" |
| Build works | build command exit 0 | lint green |
| Bug fixed | the original symptom checked and gone | code changed |
| Regression test works | red without the fix, green with it (`tdd` step 5) | it passes once |
| Agent finished | its diff read and its key command rerun | its report |
| Requirements met | the matrix row by row with evidence | tests green |

## Proof budget: one owner per claim

Before the loop, list each distinct claim of the finish line once, with who proves it and the smallest
piece of evidence that is not a copy of another one:

| Claim | Owner of the proof | Smallest evidence |
|---|---|---|
| a user of role X sees the file as `processed` | the finish-line script, step 3 | screenshot of that step |
| an expired invitation is refused | the unit test `rejects expired invitation` | its red and green lines |

Two checks that prove the same claim are one check: keep the cheaper one and drop the other. A claim with
no owner is unproven, whatever else is green.

## Verification affordance: make opaque state visible

When the state that decides the claim cannot be seen or set (a job that runs at night, a value kept in
a remote service, a screen that needs a clock), do not infer it. Build the smallest capability that makes
it controllable and observable (a fake clock, a read-only status route, a log line, a seed command), and
decide first whether it is temporary (removed before the PR, listed in the plan) or durable (kept, tested,
documented, and reviewed as production code). A temporary one never ships by accident: the plan names the
step that removes it and the finish-line check that proves it is gone.
