<!-- Template of the requirements matrix. Copy with core/workflow/deliver-task/scripts/new_matrix.py.
     Fill every <placeholder>; the scripts check_brief.py and check_matrix.py read this structure. -->
# <task id>: <title>

## Sources

| # | Kind | Where | Date | Author role |
|---|---|---|---|---|
| 1 | <tracker card, chat, message, meeting, screenshot> | <link or place> | dd/mm | <role> |

> src 1, verbatim:
> <the text of the source, unedited>

## Brief

| Field | Value | Source |
|---|---|---|
| Objective | unknown | |
| Why | unknown | |
| Today | unknown | |
| Expected | unknown | |
| Scope | unknown | |
| Out of scope | unknown | |
| Consumers | unknown | |
| Contract and data | unknown | |
| Proof | unknown | |
| Rollout and rollback | unknown | |

Brief approved by owner at: <dd/mm hh:mm sha256:<check_brief.py --digest> or empty>

## Questions for the owner

| # | Decision assumed | Options | Recommendation and why | Answer |
|---|---|---|---|---|

Size: S|M|L   Risk: R0|R1|R2|R3   Gates: <base gates and marked rows of gate-selection.md>
Estimate: <range before G2 | number per gate after G2; "no calibration base" when fewer than 3 deliveries>
Cost ceiling: <number> <unit>
Spec approved by owner at: <dd/mm hh:mm sha256:<check_matrix.py --digest --spec <spec>> or empty>
Missed by internal review: <N, written at close>

## Requirements

| ID | Source (quote) | Requirement | Scenario(s) | How I prove | Consumer(s) | Evidence | State |
|---|---|---|---|---|---|---|---|
| REQ-1 | request: "<exact sentence>" | <one testable sentence> | S1, S2 | <test name + finish-line step> | <file:line or system> | <link> | in code |

## Discovery

| ID | Question | Answer or "not applicable: reason, source" |
|---|---|---|
| D1 | Which real role or account in the QA environment exercises this? Walk every screen and action of that role and list each block. | |
| D2 | Who else consumes what changes (callers, screens, jobs, other repos, scripts, docs, deploy)? | |
| D3 | Which other system is involved (external API, queue, webhook, provider)? | |
| D4 | Which existing data is affected (volume, shape, nulls, legacy rows)? | |
| D5 | Which infra or environment config does it depend on (env, CSP, CORS, bucket, network, permission) in each environment? | |
| D6 | What is the deploy order between schema, code, config and other repos? | |
| D7 | Which limits apply (size, rate, timeout, quota, pagination)? | |
| D8 | Which text, i18n and accessibility changes? | |
| D9 | Which permission, tenant or authorization rule is touched? | |
| D10 | What must be logged, measured or alerted for the new failure paths? | |
| D11 | How is it rolled back (revert, flag, reversible migration)? | |

## Open questions

| # | Question | Blocking? | Asked to | Answer |
|---|---|---|---|---|

## Out of PR

| Item | Why | Where it went (ticket, backlog) |
|---|---|---|
