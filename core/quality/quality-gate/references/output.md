# Output template

Read at the Output step of `SKILL.md`. Fill every line; a line that does not apply says why.

## Output of quality-gate

```
Quality gate: ok | FAIL <n>
Function delta: ok | FAIL <n>, <each row> | not measured: <language, what to install>
Measured: <metric=value ...> | not measured: <metrics and why>
Rows: <each FAIL row, or "none">
Baseline: unchanged | tightened (<metric: old -> new>) | loosened (decision record <id>, owner OK)
```
