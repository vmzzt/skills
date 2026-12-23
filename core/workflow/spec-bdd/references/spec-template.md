# spec.md (template)

```markdown
# Spec: <task id> <title>

Approach: <chosen approach in 2 lines; alternatives and why not, if there was a choice>
Decision records: <ids or "None">
External effect: <none | the name of each effect, with commas>

## Scenarios

### S1: <behavior> (REQ-1)
Story: As <actor> I want <goal> so that <reason>.
AC: R-invites-3 Reject an invitation at 7 days of age or later.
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

Replace the sample id and sentence with one rule from the Requirement cell of the matching
matrix row. Repeat the scenario block for each rule. Omit Story and AC for technical scenarios
without a rule. The test path and name together identify a single runnable case.

An external effect is money that moves, a document with legal value, a message out or a write in a system that is
not ours. With one, add the `## Writes` section, from `references/writes-table.md`.

Section names are checked by `scripts/check_spec.py`. Keep them in English as written above, or keep
the same order and pass `--sections` with the translated names the profile uses.
