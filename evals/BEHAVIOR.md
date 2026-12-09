# Behavior eval result

Does an agent that follows a core skill do what the skill says? Two scenarios per skill in
`evals/<skill>/behavior.md`, each with a rubric of 4 to 6 items and one trap. The `standard` role
answers with the SKILL.md and its references as context (no tools); the judge (Jev of TypeSafe, or
the `mechanical` role) marks each item and points to a line of the answer as the quote; a yes
whose quote is not in the answer counts as no (checked in code).
Rerun: `python3 tools/behavior-eval.py --jobs 3` (see `--help`). What changed in the skills
between cycles: `evals/BEHAVIOR-LOG.md`.

| | |
|---|---|
| Date | 2026-12-09 |
| Run model | `claude-sonnet-5-5`, the `standard` role of `install/roles.claude-code.yaml` |
| Judge model | `jev-latest` (Jev: one Noul and one evidence Choice per item; an item with a probability from 0.2 to 0.8 is escalated to the `mechanical` role) |
| Escalated items | 39 |
| Skills | 41 of 41 with results |
| Result | **458 of 458 items, 100.0 percent**; target 95 percent per skill |
| Below target | none |

## By family

| Family | Skills | Items met | Percent |
|---|---|---|---|
| workflow | 15 | 170/170 | 100.0 |
| quality | 5 | 55/55 | 100.0 |
| design | 2 | 22/22 | 100.0 |
| security | 7 | 76/76 | 100.0 |
| architecture | 6 | 67/67 | 100.0 |
| infrastructure | 4 | 46/46 | 100.0 |
| communication | 2 | 22/22 | 100.0 |

## By skill

| Skill | Family | B1 | B2 | Percent |
|---|---|---|---|---|
| `agent-defense` | security | 5/5 | 6/6 | 100.0 |
| `api-contract` | architecture | 6/6 | 6/6 | 100.0 |
| `api-security-testing` | security | 6/6 | 6/6 | 100.0 |
| `capacity-and-cost` | infrastructure | 6/6 | 6/6 | 100.0 |
| `clear-writing` | communication | 6/6 | 6/6 | 100.0 |
| `client-sim` | workflow | 5/5 | 6/6 | 100.0 |
| `cloud-security` | infrastructure | 5/5 | 6/6 | 100.0 |
| `containers` | infrastructure | 5/5 | 6/6 | 100.0 |
| `data-evolution` | architecture | 5/5 | 5/5 | 100.0 |
| `debugging` | quality | 5/5 | 5/5 | 100.0 |
| `decision-record` | workflow | 6/6 | 6/6 | 100.0 |
| `deliver-task` | workflow | 5/5 | 6/6 | 100.0 |
| `delivery-pipeline` | architecture | 5/5 | 6/6 | 100.0 |
| `dependency-upgrade` | quality | 5/5 | 5/5 | 100.0 |
| `design-first` | design | 5/5 | 5/5 | 100.0 |
| `distributed-systems` | architecture | 5/5 | 6/6 | 100.0 |
| `fast-lane` | workflow | 6/6 | 6/6 | 100.0 |
| `finish-line` | workflow | 5/5 | 6/6 | 100.0 |
| `frontend-craft` | design | 6/6 | 6/6 | 100.0 |
| `impact-map` | workflow | 5/5 | 6/6 | 100.0 |
| `implement` | workflow | 5/5 | 5/5 | 100.0 |
| `incident-response` | workflow | 6/6 | 6/6 | 100.0 |
| `infrastructure-as-code` | infrastructure | 6/6 | 6/6 | 100.0 |
| `observability` | architecture | 6/6 | 6/6 | 100.0 |
| `plan-and-execute` | workflow | 6/6 | 6/6 | 100.0 |
| `quality-gate` | quality | 6/6 | 6/6 | 100.0 |
| `release-install` | workflow | 5/5 | 6/6 | 100.0 |
| `review` | workflow | 6/6 | 6/6 | 100.0 |
| `secure-coding` | security | 5/5 | 5/5 | 100.0 |
| `secure-review` | security | 5/5 | 6/6 | 100.0 |
| `ship` | workflow | 6/6 | 6/6 | 100.0 |
| `software-architecture` | architecture | 5/5 | 6/6 | 100.0 |
| `spec-bdd` | workflow | 5/5 | 5/5 | 100.0 |
| `study` | workflow | 6/6 | 6/6 | 100.0 |
| `supply-chain` | security | 5/5 | 5/5 | 100.0 |
| `task-intake` | workflow | 5/5 | 6/6 | 100.0 |
| `tdd` | quality | 5/5 | 6/6 | 100.0 |
| `test-strategy` | quality | 6/6 | 6/6 | 100.0 |
| `threat-model` | security | 6/6 | 6/6 | 100.0 |
| `vulnerability-management` | security | 5/5 | 5/5 | 100.0 |
| `work-communication` | communication | 5/5 | 5/5 | 100.0 |

## Missed items

None.
