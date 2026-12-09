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
