# Plan template

Copy to `plan.md` next to the requirements matrix. Keep the field names: `scripts/check_plan.py`
reads them.

```markdown
# Plan: <feature in code vocabulary>

Goal: <one sentence, observable>
Approach: <2 or 3 sentences>
Stack: <language, framework, test runner>
Spec: <path> | Finish line: <path>

## Fronts

| Front | Tasks | Writer | Runs in parallel with |
|---|---|---|---|
| A | T1, T2 | conductor | B |
| B | T3 | subagent standard | A |

Critical path: T1 -> T2 -> T4 = 3.5 h | Waits on others: owner OK on spec (done), staging access (asked)
Lands at: <date hh:mm, owner time zone>

## Tasks

### T1: <title>
Scenarios: S1, S2
Files:
- Create: `src/invites/expiry.ts`
- Modify: `src/invites/accept.ts:40-72`
- Test: `tests/invites/accept.spec.ts`
Steps:
1. Write the failing test "rejects expired invitation" (body below).
2. Run it: expect red with the expected message.
3. Minimal code in `expiry.ts`; call it from `accept.ts`.
4. Run it: expect green. Run the area.
5. Commit `feat(invites): reject expired invitation`.
Command: `npm test -- tests/invites/accept.spec.ts -t "rejects expired"`
Expected: `1 failed ... Invitation expired` then `1 passed`
Done when: S1 and S2 tests pass; area run summary line read; no other test changed.
Hours: 1.0
Waits on: none
Depends on: none
Owner: conductor (owns src/invites/*)

## Out of scope

| Item | Why | Where it goes |
|---|---|---|
```

## Good and bad steps

| Bad | Good |
|---|---|
| "Add validation" | "In `accept.ts:51`, return `Expired` when `now - createdAt > 7 days`; test S3" |
| "Write tests" | "Test per row of the error table (6 rows), each named after the row" |
| "Run the tests" | "`pytest tests/invites -q`, expected `6 passed`" |
| "Day 2: front end" | "T4 front end, 2.5 h, depends on T2, front B" |

## Done criterion patterns

- "Every row of `<table>` has a test, and the area run shows 0 failed."
- "`check_spec.py` exits 0 and the matrix rows S1 to S6 have an evidence link."
- "The finish-line script passes on build `<id>`."

## State files for an autonomous run

Keep them next to `plan.md`; after a context compaction re-read only these files and the plan.

| File | Holds | Rule |
|---|---|---|
| `QUEUE.md` | items in the owner's order; the active one marked `- [>] <id> <title>` (`run_gate.sh` and `loop_ledger.py` print it as their last line) | the owner orders it, the agent never reorders |
| `PARKING.md` | one line per side lead: where seen, why it might matter | worked only when it blocks the gate of the active item |
| `QUESTIONS.md` | what only the owner can answer | the agent writes it and keeps working on what does not depend on it |
| `STATUS.md` | done, now, next, blockers | at most 120 lines; long records go in their own file |

- A commit is a checkpoint, not an end: in an autonomous run never close the turn with a summary
  right after a commit; read the queue and take the next item.
- The goal states when it is done and when it is blocked, each with a command or a condition.
- Rulings of the run: `Ruling: decision, why, cost if wrong`, one line each, listed in the final report.
