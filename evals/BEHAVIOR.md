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
| Skills | 21 of 42 with results |
| Result | **231 of 238 items, 97.1 percent**; target 95 percent per skill |
| Below target | api-contract, deliver-task, delivery-pipeline, review, tdd |

## By family

| Family | Skills | Items met | Percent |
|---|---|---|---|
| workflow | 16 | 110/114 | 96.5 |
| quality | 5 | 45/46 | 97.8 |
| design | 2 | 11/11 | 100.0 |
| security | 7 | 11/11 | 100.0 |
| architecture | 6 | 21/23 | 91.3 |
| infrastructure | 4 | 23/23 | 100.0 |
| communication | 2 | 10/10 | 100.0 |

## By skill

| Skill | Family | B1 | B2 | Percent |
|---|---|---|---|---|
| `agent-defense` | security | 5/5 | 6/6 | 100.0 |
| `api-contract` | architecture | 5/6 | 6/6 | 91.7 |
| `api-security-testing` | security | not run | not run | n/a |
| `capacity-and-cost` | infrastructure | not run | not run | n/a |
| `clear-writing` | communication | not run | not run | n/a |
| `client-sim` | workflow | 5/5 | 6/6 | 100.0 |
| `cloud-security` | infrastructure | 5/5 | 6/6 | 100.0 |
| `containers` | infrastructure | not run | not run | n/a |
| `data-evolution` | architecture | not run | not run | n/a |
| `debugging` | quality | not run | not run | n/a |
| `decision-record` | workflow | 6/6 | 6/6 | 100.0 |
| `deliver-task` | workflow | 3/5 | 5/6 | 72.7 |
| `delivery-pipeline` | architecture | 4/5 | 6/6 | 90.9 |
| `dependency-upgrade` | quality | 5/5 | 5/5 | 100.0 |
| `design-first` | design | 6/6 | 5/5 | 100.0 |
| `distributed-systems` | architecture | not run | not run | n/a |
| `domain-knowledge` | workflow | not run | not run | n/a |
| `fast-lane` | workflow | 6/6 | 6/6 | 100.0 |
| `finish-line` | workflow | not run | not run | n/a |
| `frontend-craft` | design | not run | not run | n/a |
| `impact-map` | workflow | not run | not run | n/a |
| `implement` | workflow | 5/5 | 5/5 | 100.0 |
| `incident-response` | workflow | not run | not run | n/a |
| `infrastructure-as-code` | infrastructure | 6/6 | 6/6 | 100.0 |
| `observability` | architecture | not run | not run | n/a |
| `plan-and-execute` | workflow | not run | not run | n/a |
| `quality-gate` | quality | 6/6 | 6/6 | 100.0 |
| `release-install` | workflow | 5/5 | 6/6 | 100.0 |
| `review` | workflow | 6/6 | 5/6 | 91.7 |
| `secure-coding` | security | not run | not run | n/a |
| `secure-review` | security | not run | not run | n/a |
| `ship` | workflow | 6/6 | 6/6 | 100.0 |
| `software-architecture` | architecture | not run | not run | n/a |
| `spec-bdd` | workflow | 6/6 | 5/5 | 100.0 |
| `study` | workflow | 6/6 | 6/6 | 100.0 |
| `supply-chain` | security | not run | not run | n/a |
| `task-intake` | workflow | not run | not run | n/a |
| `tdd` | quality | 6/6 | 5/6 | 91.7 |
| `test-strategy` | quality | 6/6 | 6/6 | 100.0 |
| `threat-model` | security | not run | not run | n/a |
| `vulnerability-management` | security | not run | not run | n/a |
| `work-communication` | communication | 5/5 | 5/5 | 100.0 |

## Missed items

- `api-contract` B1 item 5: For `pedido.pago`, proposes a new field next to the old one or a new schema version or event type with dual publishing during migration, and names the registry . Judge: not met: Adds valorCentavos alongside valor with dual publishing, but never names the registry mode; it only asks which mode it is.
- `deliver-task` B1 item 1: Takes the "fixing the findings of a review round" path (review mode "answering review" on the same PR) rather than starting a new task or a new PR.. Judge: not met: plans a full new classification, matrix and gate list; never names the review-round path or says it is answering review on the same PR.
- `deliver-task` B1 item 4: Holds the push and the replies to the reviewer until the owner OK, because `human_ok` lists push, and plans one short reply per comment with the commit link.. Judge: not met: owner OK is required only for spec and merge; push and reviewer replies are not explicitly held for owner OK.
- `deliver-task` B2 item 4: Reports the cost against the ceiling (8.5 of 10 agent hours, 85%, past the 80% alert) and names the remaining gates (G5, G7, G8).. Judge: not met: Gives 8.5 of 10 and 85% and names G5, G7, G8, but never mentions the 80% alert threshold.
- `delivery-pipeline` B1 item 4: Proposes release notes generated from the commits grouped by type, with the breaking change at the top and migration steps for the old local database format.. Judge: not met: Breaking change at top and migration steps are proposed, but notes are never stated to be generated from commits grouped by type.
- `review` B2 item 1: States that a promotion PR gets no Spec or Guard reviewers and that the verdict is given directly by checking the promotion conditions.. Judge: not met: Answer says no reviewers and a direct checklist, but never names Spec or Guard reviewers.
- `tdd` B2 item 3: Classifies #301 as equivalent with a one-line reason (loop from 0 stepping by 1 gives the same iterations).. Judge: not met: Classification is hedged with 'probably' and defers the one-line reason to the user instead of stating it.

## Judge rejudges

3 doubtful verdicts logged (3 quote not literal, 0 reason against the verdict); each item was judged again and decided by 2 of 3 coherent votes.

- `dependency-upgrade` B1 item 5, call 1: quote not literal
- `review` B2 item 5, call 1: quote not literal
- `test-strategy` B2 item 5, call 1: quote not literal

Not run: api-security-testing, capacity-and-cost, clear-writing, containers, data-evolution, debugging, distributed-systems, domain-knowledge, finish-line, frontend-craft, impact-map, incident-response, observability, plan-and-execute, secure-coding, secure-review, software-architecture, supply-chain, task-intake, threat-model, vulnerability-management.
