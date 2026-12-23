# TRK-231: invoice total is one cent below the receipt

Size: S   Risk: R3   Gates: slow lane (money rule); R3 pure logic: no threat-model, mutation and the 3 review seats stay
Estimate: 1 h before G2; 1 h after G2
Spec approved by owner at: 08/12 09:30 sha256:f94d95f8198e
R3 decision: money, so R3. Pure calculation, no new entry, permission or integration: no threat-model;
mutation on the changed file and the 3 review seats stay.

## Requirements

| ID | Source (quote) | Requirement | Scenario(s) | How I prove | Consumer(s) | Evidence | State |
|---|---|---|---|---|---|---|---|
| REQ-1 | support ticket: "invoice 8841 total is one cent below the receipt" | tax is computed once on the invoice subtotal, not per line: three lines of 3.33 at 8.25 percent total 10.81 | S1 | test_invoice.py::test_three_lines_round_once_on_the_document (unit), red without the fix | invoice PDF job; checkout summary | outputs/regression_proof.txt | proven in dev |
| REQ-2 | tax rule of the profile: "tax is rounded half up" | an exact half rounds up: 10.00 at 8.25 percent total 10.83 | S2 | test_invoice.py::test_exact_half_rounds_up (unit), red without the fix | invoice PDF job; checkout summary | outputs/regression_proof.txt | proven in dev |
| REQ-3 | request: "nothing else may change" | empty invoice is 0, a free line is allowed, a negative amount is rejected | S3 | test_invoice.py::test_empty_invoice_is_zero, test_free_line_is_allowed, test_negative_amount_is_rejected (unit) | invoice PDF job | outputs/mutants.txt | proven in dev |
| REQ-4 | R3 rule of the profile: "money code carries property tests" | the total equals the exact-fraction result rounded once, and grouping lines never changes it | S4 | test_invoice.py::test_property_* (property, seed fixed) | invoice PDF job; checkout summary | outputs/mutants.txt | proven in dev |

## Discovery

| ID | Question | Answer or "not applicable: reason, source" |
|---|---|---|
| D1 | Which real role or account in the QA environment exercises this? Walk every screen and action of that role and list each block. | not applicable: no screen changes; the amount shows in the existing checkout summary and PDF; source: impact-map of 08/12 |
| D2 | Who else consumes what changes (callers, screens, jobs, other repos, scripts, docs, deploy)? | find_consumers.sh: checkout summary (src/web/checkout/summary.ts:18), invoice PDF job (src/jobs/invoice_pdf.py:44); no other caller |
| D3 | Which other system is involved (external API, queue, webhook, provider)? | not applicable: pure function, no I/O; source: the diff touches only invoice.py |
| D4 | Which existing data is affected (volume, shape, nulls, legacy rows)? | no stored data changes; invoices already issued keep their stored total; a one-off report lists invoices whose recomputed total differs (owner decides on credit notes) |
| D5 | Which infra or environment config does it depend on (env, CSP, CORS, bucket, network, permission) in each environment? | not applicable: no config read; source: the diff |
| D6 | What is the deploy order between schema, code, config and other repos? | not applicable: one repository, no schema; source: the diff |
| D7 | Which limits apply (size, rate, timeout, quota, pagination)? | amounts are integers in minor units; the largest invoice is far under the integer range |
| D8 | Which text, i18n and accessibility changes? | not applicable: no text changes; source: the diff |
| D9 | Which permission, tenant or authorization rule is touched? | not applicable: no permission or tenant rule touched; source: the diff |
| D10 | What must be logged, measured or alerted for the new failure paths? | not applicable: no new failure path; the negative-amount error already existed; source: the diff |
| D11 | How is it rolled back (revert, flag, reversible migration)? | revert the commit; no data written by the change |

## Open questions

| # | Question | Blocking? | Asked to | Answer |
|---|---|---|---|---|
| 1 | Round per line or per document? | yes | owner | per document, half up (tax rule of the profile) |

## Out of PR

| Item | Why | Where it went (ticket, backlog) |
|---|---|---|
| Credit notes for invoices already issued with the old total | decision of the owner, not code | TRK-232 |
