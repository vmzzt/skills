# Decision record template (MADR)

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

```markdown
---
adr: NNN
title: "<short title, code vocabulary>"
status: proposed | accepted | superseded by ADR-MMM | deprecated
date: YYYY-MM-DD
decided_by: [<role or name, as in the source>]
repos: [<org/repo>]
tags: [adr, <theme>]
origin: <contract item | PR link | session note | review by ...>
---

# ADR-NNN: <title>

## Context
3 to 6 lines: the problem and the fact that forced the decision (real data, incident, platform limit).
Sources with file:line or URL.

## Decision
One imperative sentence. Then the design in bullets, in code vocabulary.

## Alternatives considered
| Alternative | Why not | Source |
|---|---|---|

## Consequences
- Positive: what becomes simpler or safer.
- Negative and costs: what becomes harder, manual operation, debt accepted.
- Invariant and the test that guards it (file:line). No test: "no guard", and it becomes a `tdd` item.

## How to reopen
What would have to be true for this to change (volume, new requirement, provider change), and who
must agree.
```
