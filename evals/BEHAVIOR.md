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
| Date | 2026-12-15 |
| Run model | `claude-sonnet-5-5`, the `standard` role of `install/roles.claude-code.yaml` |
| Judge model | `jev-latest` (Jev: one Noul and one evidence Choice per item; an item with a probability from 0.2 to 0.8 is escalated to the `mechanical` role) |
| Escalated items | 3 |
| Skills | 5 of 42 with results |
| Result | **59 of 59 items, 100.0 percent**; target 95 percent per skill |
| Below target | none |

## By family

| Family | Skills | Items met | Percent |
|---|---|---|---|
| workflow | 16 | 0/0 | n/a |
| quality | 5 | 36/36 | 100.0 |
| design | 2 | 23/23 | 100.0 |
| security | 7 | 0/0 | n/a |
| architecture | 6 | 0/0 | n/a |
| infrastructure | 4 | 0/0 | n/a |
| communication | 2 | 0/0 | n/a |

## By skill

| Skill | Family | B1 | B2 | Percent |
|---|---|---|---|---|
| `agent-defense` | security | not run | not run | n/a |
| `api-contract` | architecture | not run | not run | n/a |
| `api-security-testing` | security | not run | not run | n/a |
| `capacity-and-cost` | infrastructure | not run | not run | n/a |
| `clear-writing` | communication | not run | not run | n/a |
| `client-sim` | workflow | not run | not run | n/a |
| `cloud-security` | infrastructure | not run | not run | n/a |
| `containers` | infrastructure | not run | not run | n/a |
| `data-evolution` | architecture | not run | not run | n/a |
| `debugging` | quality | not run | not run | n/a |
| `decision-record` | workflow | not run | not run | n/a |
| `deliver-task` | workflow | not run | not run | n/a |
| `delivery-pipeline` | architecture | not run | not run | n/a |
| `dependency-upgrade` | quality | not run | not run | n/a |
| `design-first` | design | 6/6 | 5/5 | 100.0 |
| `distributed-systems` | architecture | not run | not run | n/a |
| `domain-knowledge` | workflow | not run | not run | n/a |
| `fast-lane` | workflow | not run | not run | n/a |
| `finish-line` | workflow | not run | not run | n/a |
| `frontend-craft` | design | 6/6 | 6/6 | 100.0 |
| `impact-map` | workflow | not run | not run | n/a |
| `implement` | workflow | not run | not run | n/a |
| `incident-response` | workflow | not run | not run | n/a |
| `infrastructure-as-code` | infrastructure | not run | not run | n/a |
| `observability` | architecture | not run | not run | n/a |
| `plan-and-execute` | workflow | not run | not run | n/a |
| `quality-gate` | quality | 6/6 | 6/6 | 100.0 |
| `release-install` | workflow | not run | not run | n/a |
| `review` | workflow | not run | not run | n/a |
| `secure-coding` | security | not run | not run | n/a |
| `secure-review` | security | not run | not run | n/a |
| `ship` | workflow | not run | not run | n/a |
| `software-architecture` | architecture | not run | not run | n/a |
| `spec-bdd` | workflow | not run | not run | n/a |
| `study` | workflow | not run | not run | n/a |
| `supply-chain` | security | not run | not run | n/a |
| `task-intake` | workflow | not run | not run | n/a |
| `tdd` | quality | 6/6 | 6/6 | 100.0 |
| `test-strategy` | quality | 6/6 | 6/6 | 100.0 |
| `threat-model` | security | not run | not run | n/a |
| `vulnerability-management` | security | not run | not run | n/a |
| `work-communication` | communication | not run | not run | n/a |

## Missed items

None.

Not run: agent-defense, api-contract, api-security-testing, capacity-and-cost, clear-writing, client-sim, cloud-security, containers, data-evolution, debugging, decision-record, deliver-task, delivery-pipeline, dependency-upgrade, distributed-systems, domain-knowledge, fast-lane, finish-line, impact-map, implement, incident-response, infrastructure-as-code, observability, plan-and-execute, release-install, review, secure-coding, secure-review, ship, software-architecture, spec-bdd, study, supply-chain, task-intake, threat-model, vulnerability-management, work-communication.
