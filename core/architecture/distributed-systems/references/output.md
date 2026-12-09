# Output template

Read at the Output step of `SKILL.md`. Fill every line; a line that does not apply says why.

## Output of distributed-systems

```
Failure table: FM-1 to FM-n, each with test name (red before, green after)
Patterns used: <timeout X ms, retry N with full jitter cap Y, idempotency key on <op>, outbox, inbox, saga>
Retry budget: worst case <ms> under deadline <ms> (retry_budget.py: exit 0)
Record: <ADR for consistency model / saga>
```
