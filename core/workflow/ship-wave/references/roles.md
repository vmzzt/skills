# Role tables and the stage policy

Read from `ship-wave` Step 0 and Step 2. CONTRACT section 3 says the core asks for a role, never a
model. Three kinds of data, three owners:

| Data | Where | Who changes it |
|---|---|---|
| Role -> model of each tool | `install/roles.<tool>.yaml` of the skills repository, installed as `_roles.<tool>.yaml` (and the tool's own as `_roles.yaml`) | a PR to the skills repository, the only place a model id is written (lint H5) |
| Stage x risk -> role, review seats, other-family, human-merge | `install/stages.yaml`, installed as `_stages.yaml` | a PR to the skills repository; `roles.py --check` rejects a cell below its floor |
| Which tools the owner has, which account pays each stage first, tools of the same family | `roles` section of the project profile | the owner; never in the core |

## Rules

1. Start with the cell of the policy. Climb one role only with a written reason (two red CI rounds
   on the same cause, a failed review, a trigger found mid-work, size L); the reason goes in the log.
2. `frontier` is never a cell: only after `strong` failed twice on the same problem.
3. `none`: the stage does not run at that level (G2 and G4 skipped by `deliver-task` Step 2).
   `ci-only`: the CI scanners of the head are the step, no agent is dispatched.
4. A cell may ask for more than its floor, never for less (`FLOORS` in `scripts/roles.py`).
5. Other family: each tool is its own family unless `families` in `stages.yaml` or
   `roles.same_family` in the profile says otherwise (a local runner serving an open model of a vendor
   family counts as that family). `required` at R3; `preferred` below.
6. `unset` in a table: the lookup exits 1. Fill it from the tool's own model list, with the date and
   the source in the comment, never from memory.

## Default cells (copy of `install/stages.yaml`; the file wins when they differ)

| Stage | R0 | R1 | R2 | R3 |
|---|---|---|---|---|
| triage | mechanical | mechanical | mechanical | strong |
| spec | none | none | strong | strong |
| test-author | none | standard | standard | strong |
| implement | standard | standard | standard | strong |
| review | mechanical | standard | standard | strong |
| security-review | ci-only | ci-only | ci-only | strong |
| review seats | spec-guard | spec-guard | spec-guard | spec, guard, security |
| other family | preferred | preferred | preferred | required |
| a person merges | no | no | no | yes |

## Lookup output (`--json`)

| Field | Meaning |
|---|---|
| `stage`, `level`, `role`, `floor` | what was asked, the cell and its floor |
| `tool`, `family`, `model` | the table entry; `model` is `null` for `none` and `ci-only` |
| `human_merge` | `true`: a person merges, also into the integration branch |
| `review` | review stages: `seats`, `other_family`, `author_family`, `other_family_tools`, `if_unmet` |
| `needs_human`, `errors` | exit 1 when not empty: stop that ticket for a person |

## Profile example

```yaml
roles:
  tools: [tool-a, tool-b]          # names of the role tables the owner can dispatch
  author_tool: tool-a              # implements by default
  same_family: {}                  # for example {local: tool-b} when the local runner serves tool-b's family
  spend_order:                     # stage -> accounts in the order they are spent
    implement: [team-plan, personal-plan]
    review: [personal-plan]
  accounts:                        # account -> tool and the NAME of its login or key variable, never the value
    team-plan: {tool: tool-a, login_env: TEAM_PLAN_PROFILE}
    personal-plan: {tool: tool-b, login_env: PERSONAL_PLAN_PROFILE}
```
