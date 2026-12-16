# Brief (template)

The brief is the top of the requirements matrix (`deliver-task/references/requirements-matrix.md`).
Called alone or on the sizing only path, `task-intake` writes these sections to `<task>-brief.md`,
never to the matrix; `deliver-task` copies them to the top of the matrix when the owner asks to build.
`scripts/check_brief.py` reads the `## Brief` table by its `Field` column, so keep the field names.

```markdown
# <task id>: <title>

## Sources

| # | Kind | Where | Date | Author role |
|---|---|---|---|---|
| 1 | tracker card | <link> | dd/mm | product |
| 2 | chat | <channel or thread> | dd/mm | QA |

> src 1, verbatim:
> <text>

> src 2, verbatim:
> <text>

## Brief

| Field | Value | Source |
|---|---|---|
| Objective | <one sentence: who, what state changes> | [src 1] |
| Why | <fact behind it> | [src 2] |
| Today | <steps or file:line of the current behavior> | [repo path:line] |
| Expected | <observable value, screen or response> | [src 1] |
| Scope | <item; item; item> | [src 1] |
| Out of scope | <item, or "nothing excluded: reason"> | [owner dd/mm] |
| Consumers | <screen, job, repo, partner, with file:line> | [repo path:line] |
| Contract and data | <route, payload, schema, stored data, env key per environment> | [PR #N] |
| Proof | <environment + check the owner will see> | [assumption] |
| Rollout and rollback | <deploy order, flag, way back> | unknown |

Brief approved by owner at: <dd/mm hh:mm sha256:<check_brief.py --digest>>

## Questions for the owner

| # | Decision assumed | Options | Recommendation and why | Answer |
|---|---|---|---|---|
| 1 | <citations, what is missing or conflicts, question> | a) ... b) ... | a), because <reason> | <answer, role, date, rule id if applicable> |
```

## Rules of a value

- `Source` holds one or more tags: `[src N]`, `[repo path:line]`, `[PR #N]`, `[owner dd/mm]`,
  `[assumption]`. `unknown` in the Value column means nobody knows yet.
- A book source uses `[src N]`. Put the rule id and node in the source row. Keep private paths out of the tracker.
- "Not applicable" is a value only with its reason: `not applicable: read-only screen, no data written`.
- One sentence per item; a list is separated by `;`.
- No customer data, secret or credential: name the record or the variable, never its value.

## Default card format (when the profile has no `tracker.card_format`)

```markdown
**Objective**: ...
**Why**: ...
**Today**: ...
**Expected**: ...
**Scope**: ...
**Out of scope**: ...
**Consumers**: ...
**Contract and data**: ...
**Proof**: ...
**Rollout and rollback**: ...
**Decisions confirmed**: <question> -> <answer> (dd/mm)
```

## Signals that a task is badly described

- No expected value: "fix the report", "improve the screen".
- Scope stated as a goal: "make checkout faster" without a number or a screen.
- A screenshot with no sentence: the state in the image is the target, but what should change in it
  is unknown.
- A chat line that refers to an earlier conversation ("as we talked"): find that conversation or ask.
- The same theme had 2 or more PRs in the digest of Step 3 with changes requested: the house rules of
  that area are not in the card.
