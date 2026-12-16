# TRK-142: POST /orders with idempotency

Size: M   Risk: R2   Gates: slow lane (new route, contract, data); base gates of R2 plus the marked rows of gate-selection.md
Estimate: 4 h to 6 h before G2; 5.5 h after G2 (plan.md, critical path)
Spec approved by owner at: 07/12 16:40 sha256:db7ac3496fde

## Requirements

| ID | Source (quote) | Requirement | Scenario(s) | How I prove | Consumer(s) | Evidence | State |
|---|---|---|---|---|---|---|---|
| REQ-1 | request: "Partners must be able to create an order with POST /orders" | POST /orders with a valid body and a new Idempotency-Key returns 201 with the order | S1 | tests/orders/create.spec.ts::creates order and returns 201 (integration) + FL1 step 1 | partner integration; web checkout (src/web/checkout/submit.ts:31) | outputs/round-2.txt step 1 | proven in dev |
| REQ-2 | request: "a retry after a timeout must never create a second order" | R-orders-1 The same key with the same body returns 200 with the stored order and creates nothing | S2 | tests/orders/idempotency.spec.ts::replays stored answer for same key (integration) + FL1 steps 2 and 5 | partner integration | outputs/round-2.txt steps 2 and 5 | proven in dev |
| REQ-3 | review comment (tech lead): "reusing a key with another payload has to fail loudly" | R-orders-2 The same key with a different body returns 422 problem details with code idempotency_key_reused | S3 | tests/orders/idempotency.spec.ts::rejects key reused with another body (integration) + FL1 step 3 | partner integration | outputs/round-2.txt step 3 | proven in dev |
| REQ-4 | API guide of the profile: "every write route requires Idempotency-Key" | a request without Idempotency-Key returns 400 problem details with code idempotency_key_missing | S4 | tests/orders/idempotency.spec.ts::rejects missing key (integration) + FL1 step 4 | partner integration; web checkout | outputs/round-2.txt step 4 | proven in dev |
| REQ-5 | request: "a retry after a timeout must never create a second order" | two concurrent requests with the same key create exactly one order | S5 | tests/orders/idempotency.concurrency.spec.ts::one order for parallel same key (integration, real database) | partner integration | CI run of the integration suite on the merge commit | proven in dev |

## Discovery

| ID | Question | Answer or "not applicable: reason, source" |
|---|---|---|
| D1 | Which real role or account in the QA environment exercises this? Walk every screen and action of that role and list each block. | partner API client account "partner-qa" in staging; no screen (API only); web checkout calls the same route with the session token |
| D2 | Who else consumes what changes (callers, screens, jobs, other repos, scripts, docs, deploy)? | find_consumers.sh: web checkout (src/web/checkout/submit.ts:31), partner docs (docs/api/orders.md), Postman collection (docs/api/ledger.postman.json); no job reads the new table |
| D3 | Which other system is involved (external API, queue, webhook, provider)? | not applicable: the route writes only to the ledger database; source: impact-map of 07/12 |
| D4 | Which existing data is affected (volume, shape, nulls, legacy rows)? | new table idempotency_keys; orders table unchanged; no backfill |
| D5 | Which infra or environment config does it depend on (env, CSP, CORS, bucket, network, permission) in each environment? | IDEMPOTENCY_TTL_HOURS=24 in dev, staging and production (config repo, file ledger-api.env) |
| D6 | What is the deploy order between schema, code, config and other repos? | migration 0042 (create idempotency_keys) before the API deploy; web checkout sends the header from its next release; the API accepts a missing key from the web client for 7 days (flag orders_key_optional_web) |
| D7 | Which limits apply (size, rate, timeout, quota, pagination)? | key up to 255 characters; keys kept 24 h; rate limit unchanged (60 per minute per partner) |
| D8 | Which text, i18n and accessibility changes? | not applicable: no screen text changes; source: request and design-first not selected |
| D9 | Which permission, tenant or authorization rule is touched? | key is unique per partner (partner_id, key), never global; threat-model row "key guessing across partners" |
| D10 | What must be logged, measured or alerted for the new failure paths? | counter orders_idempotency_total{outcome=created,replayed,rejected}; log the key hash, never the body |
| D11 | How is it rolled back (revert, flag, reversible migration)? | revert the API deploy; migration 0042 is additive and stays; flag orders_key_optional_web off |

## Open questions

| # | Question | Blocking? | Asked to | Answer |
|---|---|---|---|---|
| 1 | 409 or 422 for a reused key with another body? | yes | owner | 422 with code idempotency_key_reused (API guide, problem details) |

## Out of PR

| Item | Why | Where it went (ticket, backlog) |
|---|---|---|
| Idempotency on PUT /orders/{id} | not in the request | TRK-150 |
