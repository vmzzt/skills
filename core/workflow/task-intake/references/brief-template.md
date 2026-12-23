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

The table records what `ready.py` asked (one question, `SKILL.md` Step 4); it is not a second way to ask.

## A written request as the OK

When the owner wrote the request and every item has its rule, its value and its proof, these lines take the place of
the approval line. The row of source N has the link in `Where` and `owner` in `Author role`; each cell of the
items repeats words of the quoted text, so an invented one is refused; an edit of the quote makes it stale. The proof
says how it is checked: a value, a quoted text, a path, a state, a command or a measure. "Improve the summary" has none,
so it is vague and asks for the OK. Each numbered item of the request has its row.

```markdown
Request is the spec: src 1 sha256:<check_brief.py --request-digest 1>

## Request items

| # | Rule | Value | Proof |
|---|---|---|---|
| 1 | <what must hold> | <the exact value> | <how it is proven> |
```

## Rules of a value

- `Source` holds one or more tags: `[src N]`, `[request N]` (item N of `## Request items`), `[repo path:line]`,
  `[PR #N]`, `[owner dd/mm]`, `[assumption]`. `unknown` in the Value column means nobody knows yet.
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
