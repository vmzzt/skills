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
| Date | 2026-12-19 |
| Run model | `claude-sonnet-5-5`, the `standard` role of `install/roles.claude-code.yaml` |
| Judge model | `claude-haiku-5-5` (local judge (`--judge claude`, the `mechanical` role): one JSON verdict per item with a literal quote of the answer) |
| Skills | 1 of 44 with results |
| Result | **11 of 12 items, 91.7 percent**; target 95 percent per skill |
| Below target | design-first |

## By family

| Family | Skills | Items met | Percent |
|---|---|---|---|
| workflow | 17 | 0/0 | n/a |
| quality | 5 | 0/0 | n/a |
| design | 2 | 11/12 | 91.7 |
| security | 7 | 0/0 | n/a |
| architecture | 6 | 0/0 | n/a |
| infrastructure | 4 | 0/0 | n/a |
| communication | 3 | 0/0 | n/a |

## By skill

| Skill | Family | B1 | B2 | Percent |
|---|---|---|---|---|
| `agent-defense` | security | not run | not run | n/a |
| `api-contract` | architecture | not run | not run | n/a |
| `api-security-testing` | security | not run | not run | n/a |
| `audio-transcription` | communication | not run | not run | n/a |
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
| `design-first` | design | 6/6 | 5/6 | 91.7 |
| `distributed-systems` | architecture | not run | not run | n/a |
| `domain-knowledge` | workflow | not run | not run | n/a |
| `fast-lane` | workflow | not run | not run | n/a |
| `finish-line` | workflow | not run | not run | n/a |
| `frontend-craft` | design | not run | not run | n/a |
| `impact-map` | workflow | not run | not run | n/a |
| `implement` | workflow | not run | not run | n/a |
| `incident-response` | workflow | not run | not run | n/a |
| `infrastructure-as-code` | infrastructure | not run | not run | n/a |
| `observability` | architecture | not run | not run | n/a |
| `plan-and-execute` | workflow | not run | not run | n/a |
| `quality-gate` | quality | not run | not run | n/a |
| `release-install` | workflow | not run | not run | n/a |
| `review` | workflow | not run | not run | n/a |
| `secure-coding` | security | not run | not run | n/a |
| `secure-review` | security | not run | not run | n/a |
| `ship` | workflow | not run | not run | n/a |
| `ship-wave` | workflow | not run | not run | n/a |
| `software-architecture` | architecture | not run | not run | n/a |
| `spec-bdd` | workflow | not run | not run | n/a |
| `study` | workflow | not run | not run | n/a |
| `supply-chain` | security | not run | not run | n/a |
| `task-intake` | workflow | not run | not run | n/a |
| `tdd` | quality | not run | not run | n/a |
| `test-strategy` | quality | not run | not run | n/a |
| `threat-model` | security | not run | not run | n/a |
| `vulnerability-management` | security | not run | not run | n/a |
| `work-communication` | communication | not run | not run | n/a |

## Missed items

- `design-first` B2 item 3: Puts notes beside each artboard: implementation (component, props, tokens by name, data field and its source, format, i18n), state (trigger, copy keys, recovery. Judge: not met: Copy keys and test ids are mentioned, but Given/When/Then, triggers, recovery and the i18n and format details are not specified.

Not run: agent-defense, api-contract, api-security-testing, audio-transcription, capacity-and-cost, clear-writing, client-sim, cloud-security, containers, data-evolution, debugging, decision-record, deliver-task, delivery-pipeline, dependency-upgrade, distributed-systems, domain-knowledge, fast-lane, finish-line, frontend-craft, impact-map, implement, incident-response, infrastructure-as-code, observability, plan-and-execute, quality-gate, release-install, review, secure-coding, secure-review, ship, ship-wave, software-architecture, spec-bdd, study, supply-chain, task-intake, tdd, test-strategy, threat-model, vulnerability-management, work-communication.
