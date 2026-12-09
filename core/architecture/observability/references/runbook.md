# Runbook template (one per alert)

```markdown
# <alert name>

Severity: page | ticket          Owner: <team or role>          Dashboard: <link>

## What it means
<the user-visible symptom, in one sentence; which SLO burns>

## Confirm (2 minutes)
1. <query or dashboard panel that shows the symptom>
2. <how to tell a real problem from a monitoring problem>

## First actions
1. <safe mitigation: roll back last deploy, disable flag X, scale Y, drain queue Z>
2. <how to check the mitigation worked>

## Escalate
<who, when (for example after 30 minutes without mitigation), how>

## Known causes
| Cause | Signal | Fix |
|---|---|---|

## History
<date: what happened, link to incident review>
```

Rule: an alert with an empty "First actions" section is not actionable; delete it or turn it into a
ticket or dashboard.
