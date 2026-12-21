# Output template

Read at the Output step of `SKILL.md`. Fill every line; a line that does not apply says why.

## Output of test-strategy

```
Risks: <n rows, max score> | Shape: <pyramid|trophy|contract first> per component
Plan: test_plan.py -> <areas>; adjusted rows: <n>, dropped with reason: <n>
Criteria: <type -> criterion> | Stages: <type -> stage>
Quarantine: check exit <code>, <n> entries, oldest expires <date> | no file
Coverage: branch <n>% (changed lines <n>%) | mutation raw <n>% or "not run" | characterization tests: <n, listed>
Not covered: <type and reason, or none>
```
