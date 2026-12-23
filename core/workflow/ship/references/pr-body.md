# PR body (default sections)

Used when `pr.body_sections` in the profile is empty. The profile order always wins.

```markdown
**Ticket**: <full link from the tracker of the profile>

## What changes
<2 to 5 lines in user terms>

## Cause
<bug only: root cause in one line, with the evidence that proved it>

## Requirements
| ID | Requirement | Test | Evidence |
|---|---|---|---|

## Tests
- Error-state table with one test per row (link or inline).
- Mutation table: `part reverted | how the test fails`.
- Runner last line before and after.
- Full run: gate, commit and result. After it, only delta: files and commands ("none" when nothing changed since).
- Consumers executed: command and result; `not covered: reason` for the rest.

## Contracts
<field by field, producer and consumers; "None" if none>

## Env
<per environment; "None" if none>

## Migration and data
<migration files, backfill (idempotent), order; "None" if none>

## Risk
<R0 to R3 with one line why; threats from threat-model; deploy order>

## How to test
<numbered steps a reviewer or QA can follow, with the environment and the expected result>

## Proof
<finish-line evidence: screenshots before and after, build id, commands>

## Decisions to confirm
| # | Context | Options | Recommendation |
|---|---|---|---|

## Deliberate decisions that look like bugs
<so the reviewer does not report them>

## Risks only provable in a later environment
<for QA>

## Rollback
<revert the commit | turn flag X off | migration down; "Reverting the commit is enough" if true>

## Out of PR
| Item | Why | Where it went |
|---|---|---|

**Base:** <merge-base SHA>
```

Rules: no AI marks, no em dash, full URLs, every claim backed by the diff or an evidence link.
