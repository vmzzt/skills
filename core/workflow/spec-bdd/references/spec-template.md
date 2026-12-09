# spec.md (template)

```markdown
# Spec: <task id> <title>

Approach: <chosen approach in 2 lines; alternatives and why not, if there was a choice>
Decision records: <ids or "None">

## Scenarios

### S1: <behavior> (REQ-1)
Given <concrete state>
When <one action>
Then <observable result with concrete value>
Test: <path>::<test name> (layer: unit | integration | e2e)
Finish line: <FLn step m | none: reason>

## Error states

| State | Input | Expected | Test |
|---|---|---|---|
| transient: network | connection reset | retry with backoff, then message X | <path>::<name> |
| definitive: 403 | forbidden | message Y, cached data hidden | <path>::<name> |

## Changes per file
## Tests that are born
## Contract
## Env per environment
## Migration and data
## Rollout and rollback
## Observability
## Out of scope
## Decisions to confirm

| # | Context | Options | Recommendation |
|---|---|---|---|
```

Section names are checked by `scripts/check_spec.py`. Keep them in English as written above, or keep
the same order and pass `--sections` with the translated names the profile uses.
