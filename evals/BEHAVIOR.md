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
| Judge model | `claude-haiku-5-5` (local judge (`--judge claude`, the `mechanical` role): one JSON verdict per item with a literal quote of the answer) |
| Skills | 19 of 42 with results |
| Result | **210 of 212 items, 99.1 percent**; target 95 percent per skill |
| Below target | impact-map, ship |

## By family

| Family | Skills | Items met | Percent |
|---|---|---|---|
| workflow | 16 | 67/69 | 97.1 |
| quality | 5 | 34/34 | 100.0 |
| design | 2 | 11/11 | 100.0 |
| security | 7 | 32/32 | 100.0 |
| architecture | 6 | 44/44 | 100.0 |
| infrastructure | 4 | 0/0 | n/a |
| communication | 2 | 22/22 | 100.0 |

## By skill

| Skill | Family | B1 | B2 | Percent |
|---|---|---|---|---|
| `agent-defense` | security | not run | not run | n/a |
| `api-contract` | architecture | 6/6 | 6/6 | 100.0 |
| `api-security-testing` | security | not run | not run | n/a |
| `capacity-and-cost` | infrastructure | not run | not run | n/a |
| `clear-writing` | communication | 6/6 | 6/6 | 100.0 |
| `client-sim` | workflow | not run | not run | n/a |
| `cloud-security` | infrastructure | not run | not run | n/a |
| `containers` | infrastructure | not run | not run | n/a |
| `data-evolution` | architecture | 5/5 | 5/5 | 100.0 |
| `debugging` | quality | not run | not run | n/a |
| `decision-record` | workflow | not run | not run | n/a |
| `deliver-task` | workflow | 5/5 | 6/6 | 100.0 |
| `delivery-pipeline` | architecture | 5/5 | 6/6 | 100.0 |
| `dependency-upgrade` | quality | 5/5 | 5/5 | 100.0 |
| `design-first` | design | 6/6 | 5/5 | 100.0 |
| `distributed-systems` | architecture | not run | not run | n/a |
| `domain-knowledge` | workflow | not run | not run | n/a |
| `fast-lane` | workflow | 6/6 | 6/6 | 100.0 |
| `finish-line` | workflow | not run | not run | n/a |
| `frontend-craft` | design | not run | not run | n/a |
| `impact-map` | workflow | 5/5 | 5/6 | 90.9 |
| `implement` | workflow | not run | not run | n/a |
| `incident-response` | workflow | not run | not run | n/a |
| `infrastructure-as-code` | infrastructure | not run | not run | n/a |
| `observability` | architecture | not run | not run | n/a |
| `plan-and-execute` | workflow | not run | not run | n/a |
| `quality-gate` | quality | 6/6 | 6/6 | 100.0 |
| `release-install` | workflow | 5/5 | 6/6 | 100.0 |
| `review` | workflow | 6/6 | 6/6 | 100.0 |
| `secure-coding` | security | 5/5 | 5/5 | 100.0 |
| `secure-review` | security | not run | not run | n/a |
| `ship` | workflow | 5/6 | 6/6 | 91.7 |
| `software-architecture` | architecture | 5/5 | 6/6 | 100.0 |
| `spec-bdd` | workflow | not run | not run | n/a |
| `study` | workflow | not run | not run | n/a |
| `supply-chain` | security | 5/5 | 5/5 | 100.0 |
| `task-intake` | workflow | not run | not run | n/a |
| `tdd` | quality | 6/6 | 6/6 | 100.0 |
| `test-strategy` | quality | not run | not run | n/a |
| `threat-model` | security | 6/6 | 6/6 | 100.0 |
| `vulnerability-management` | security | not run | not run | n/a |
| `work-communication` | communication | 5/5 | 5/5 | 100.0 |

## Missed items

- `impact-map` B2 item 1: Cites the sources in the skill's order: repo doc, then guarding test, then decision record, and code (policy.ts, partial.ts) only after those three, each with f. Judge: not met: the order is right, but the decision source has no file:line; the answer says it still needs one.
- `ship` B1 item 2: Assembles the exit package in one message: a branch name matching `feat/TRK-123-<slug>`, the Conventional Commits list, the PR title and body, the tracker comme. Judge: not met: Branch, commits, and title are listed, but the PR body and team message are only described, not drafted.

## Judge rejudges

2 doubtful verdicts logged (2 quote not literal, 0 reason against the verdict); each item was judged again and decided by 2 of 3 coherent votes.

- `delivery-pipeline` B1 item 3, call 1: quote not literal
- `tdd` B2 item 2, call 1: quote not literal

Not run: agent-defense, api-security-testing, capacity-and-cost, client-sim, cloud-security, containers, debugging, decision-record, distributed-systems, domain-knowledge, finish-line, frontend-craft, implement, incident-response, infrastructure-as-code, observability, plan-and-execute, secure-review, spec-bdd, study, task-intake, test-strategy, vulnerability-management.
