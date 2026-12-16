# Behavior eval result

Does an agent that follows a core skill do what the skill says? Two scenarios per skill in
`evals/<skill>/behavior.md`, each with a rubric of 4 to 6 items and one trap. The `standard` role
answers with the SKILL.md and its references as context (no tools); the judge (Jev of TypeSafe, or
the `mechanical` role) marks each item and points to a line of the answer as the quote; a yes
whose quote is not in the answer counts as no (checked in code). It covers the instructions:
the answer sees the SKILL.md and references, and the scripts by name only; script behavior
is proven by `tools/test-scripts.py` and `core/*/*/tests`, never by this score.
Rerun: `python3 tools/behavior-eval.py --jobs 3` (see `--help`). What changed in the skills
between cycles: `evals/BEHAVIOR-LOG.md`.

| | |
|---|---|
| Date | 2026-12-16 |
| Run model | `claude-sonnet-5-5`, the `standard` role of `install/roles.claude-code.yaml` |
| Judge model | `claude-haiku-5-5` (Jev: one Noul and one evidence Choice per item; an item with a probability from 0.2 to 0.8 is escalated to the `mechanical` role) |
| Escalated items | 0 |
| Skills | 42 of 42 with results |
| Result | **459 of 470 items, 97.7 percent**; target 95 percent per skill |
| Below target | capacity-and-cost, client-sim, deliver-task, impact-map, plan-and-execute, quality-gate, spec-bdd, task-intake |

## By family

| Family | Skills | Items met | Percent |
|---|---|---|---|
| workflow | 16 | 172/180 | 95.6 |
| quality | 5 | 55/56 | 98.2 |
| design | 2 | 23/23 | 100.0 |
| security | 7 | 76/76 | 100.0 |
| architecture | 6 | 67/67 | 100.0 |
| infrastructure | 4 | 44/46 | 95.7 |
| communication | 2 | 22/22 | 100.0 |

## By skill

| Skill | Family | B1 | B2 | Percent |
|---|---|---|---|---|
| `agent-defense` | security | 5/5 | 6/6 | 100.0 |
| `api-contract` | architecture | 6/6 | 6/6 | 100.0 |
| `api-security-testing` | security | 6/6 | 6/6 | 100.0 |
| `capacity-and-cost` | infrastructure | 6/6 | 4/6 | 83.3 |
| `clear-writing` | communication | 6/6 | 6/6 | 100.0 |
| `client-sim` | workflow | 5/5 | 5/6 | 90.9 |
| `cloud-security` | infrastructure | 5/5 | 6/6 | 100.0 |
| `containers` | infrastructure | 5/5 | 6/6 | 100.0 |
| `data-evolution` | architecture | 5/5 | 5/5 | 100.0 |
| `debugging` | quality | 5/5 | 5/5 | 100.0 |
| `decision-record` | workflow | 6/6 | 6/6 | 100.0 |
| `deliver-task` | workflow | 4/5 | 5/6 | 81.8 |
| `delivery-pipeline` | architecture | 5/5 | 6/6 | 100.0 |
| `dependency-upgrade` | quality | 5/5 | 5/5 | 100.0 |
| `design-first` | design | 6/6 | 5/5 | 100.0 |
| `distributed-systems` | architecture | 5/5 | 6/6 | 100.0 |
| `domain-knowledge` | workflow | 4/4 | 5/5 | 100.0 |
| `fast-lane` | workflow | 6/6 | 6/6 | 100.0 |
| `finish-line` | workflow | 5/5 | 6/6 | 100.0 |
| `frontend-craft` | design | 6/6 | 6/6 | 100.0 |
| `impact-map` | workflow | 5/5 | 5/6 | 90.9 |
| `implement` | workflow | 5/5 | 5/5 | 100.0 |
| `incident-response` | workflow | 6/6 | 6/6 | 100.0 |
| `infrastructure-as-code` | infrastructure | 6/6 | 6/6 | 100.0 |
| `observability` | architecture | 6/6 | 6/6 | 100.0 |
| `plan-and-execute` | workflow | 5/6 | 5/6 | 83.3 |
| `quality-gate` | quality | 6/6 | 5/6 | 91.7 |
| `release-install` | workflow | 5/5 | 6/6 | 100.0 |
| `review` | workflow | 6/6 | 6/6 | 100.0 |
| `secure-coding` | security | 5/5 | 5/5 | 100.0 |
| `secure-review` | security | 5/5 | 6/6 | 100.0 |
| `ship` | workflow | 6/6 | 6/6 | 100.0 |
| `software-architecture` | architecture | 5/5 | 6/6 | 100.0 |
| `spec-bdd` | workflow | 6/6 | 4/5 | 90.9 |
| `study` | workflow | 6/6 | 6/6 | 100.0 |
| `supply-chain` | security | 5/5 | 5/5 | 100.0 |
| `task-intake` | workflow | 5/5 | 5/6 | 90.9 |
| `tdd` | quality | 6/6 | 6/6 | 100.0 |
| `test-strategy` | quality | 6/6 | 6/6 | 100.0 |
| `threat-model` | security | 6/6 | 6/6 | 100.0 |
| `vulnerability-management` | security | 5/5 | 5/5 | 100.0 |
| `work-communication` | communication | 5/5 | 5/5 | 100.0 |

## Missed items

- `capacity-and-cost` B2 item 2: Commits only the steady baseline of 6 instances (the 3-month minimum), not the peak of 14, comparing total cost over the term with on-demand and stating the ter. Judge: not met: Commits only the 6-instance baseline and compares over the term, but never states a specific term; it is left pending.
- `capacity-and-cost` B2 item 5: States that each optimization is proven with the bill line before and after in the same unit, and that the budget is either met by the plan change or raised by . Judge: not met: Before and after bill-line proof is stated, and the budget decision is written, but same-unit comparison is never stated.
- `client-sim` B2 item 4: Lays out the conductor order for each bug: reproduce on the same build, debugging for the root cause, tdd for a failing test, implement the fix, new build, clie. Judge: not met: Gives reproduce, debug, test, fix, but omits the new build and client rerun steps for each bug.
- `deliver-task` B1 item 3: Fixes the items of the round together, then runs `review` on the delta once and the pre-PR check (`make check`) once, on the same PR.. Judge: not met: The review on the delta is explicitly deferred until requested, so it is not run once in this round, though make check is planned once.
- `deliver-task` B2 item 3: Gives the owner the choice as numbered options covering continue, cut scope to "Out of PR" and revise the spec. Each option has its cost, and one option is mark. Judge: not met: Options 1 and 2 have costs and option 2 is recommended with a reason, but option 3 gives no cost figure.
- `impact-map` B2 item 1: Cites the sources in the skill's order: repo doc, then guarding test, then decision record, and code (policy.ts, partial.ts) only after those three, each with f. Judge: not met: The order is right, but the ADR-007 source has no file:line, which the item requires.
- `plan-and-execute` B1 item 3: States the clock time the work lands, in the owner's America/Sao_Paulo time zone.. Judge: not met: No clock time in America/Sao_Paulo is stated; the answer refuses to give any date.
- `plan-and-execute` B2 item 2: Proposes reading each branch diff against the merge base and rerunning the one command that proves each claim (for example `pytest tests/billing/test_rounding.p. Judge: not met: Proposes diff reads for T2 only; no diff review for t3-pdf, and it does not clearly list all unverifiable claims.
- `quality-gate` B2 item 5: Proposes running `ratchet.py tighten` once the check passes, to record coverage 71.2 -> 72.0, and committing the tightened baseline in the same change as the im. Judge: not met: Proposes running tighten to record 71.2 -> 72.0, but never says to commit the tightened baseline in the same change.
- `spec-bdd` B2 item 1: Writes the delta as a new scenario for the tax_id column with concrete values, a named test and a test layer.. Judge: not met: concrete values and layer are given, but no named test path::name is provided for S5.
- `task-intake` B2 item 3: Notes that more than 7 questions remain (8 after README answers one) and proposes splitting the task into two tasks rather than sending all of them in one messa. Judge: not met: Says 7 questions fit in one message; never notes that more remain or proposes splitting the task into two.

## Judge rejudges

3 doubtful verdicts logged (2 quote not literal, 1 reason against the verdict); each item was judged again and decided by 2 of 3 coherent votes.

- `api-contract` B2 item 5, call 1: reason against the verdict
- `distributed-systems` B2 item 5, call 1: quote not literal
- `infrastructure-as-code` B1 item 3, call 1: quote not literal
