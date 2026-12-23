# Spec: TRK-142 POST /orders with idempotency

Approach: an idempotency_keys table with a unique index on (partner_id, key) stores the request
fingerprint and the first answer; the insert of the key and of the order run in one transaction, so
the unique index decides between two concurrent requests. Alternative rejected: an in-memory cache
(lost on deploy, not shared between instances).
Decision records: ADR-012 (idempotency key scope per partner)
External effect: none

## Scenarios

### S1: creates the order on a new key (REQ-1)
Given partner "partner-qa" and no order with key "k-001"
When it sends POST /orders with key "k-001" and body {"sku": "sku-1", "qty": 2}
Then the answer is 201 with order_id "ord_0001" and one order exists
Test: tests/orders/create.spec.ts::creates order and returns 201 (layer: integration)
Finish line: FL1 step 1

### S2: replays the stored answer on the same key and body (REQ-2)
Story: As a partner I want to retry an order safely so that I never place it twice.
AC: R-orders-1 Replay the stored order for the same key and body.
Given order "ord_0001" created with key "k-001" and body {"sku": "sku-1", "qty": 2}
When the partner sends the same request again
Then the answer is 200 with order_id "ord_0001" and the order count stays 1
Test: tests/orders/idempotency.spec.ts::replays stored answer for same key (layer: integration)
Finish line: FL1 steps 2 and 5

### S3: rejects a key reused with another body (REQ-3)
Story: As a partner I want to retry an order safely so that I never place it twice.
AC: R-orders-2 Reject a changed body under the same key with 422.
Given order "ord_0001" created with key "k-001" and body {"sku": "sku-1", "qty": 2}
When the partner sends key "k-001" with body {"sku": "sku-1", "qty": 5}
Then the answer is 422 with code "idempotency_key_reused" and no order is created
Test: tests/orders/idempotency.spec.ts::rejects key reused with another body (layer: integration)
Finish line: FL1 step 3

### S4: rejects a request without a key (REQ-4)
Given partner "partner-qa"
When it sends POST /orders without the Idempotency-Key header
Then the answer is 400 with code "idempotency_key_missing"
Test: tests/orders/idempotency.spec.ts::rejects missing key (layer: integration)
Finish line: FL1 step 4

### S5: one order for two concurrent requests with the same key (REQ-5)
Given no order with key "k-777"
When two requests with key "k-777" and the same body arrive at the same time
Then exactly one answer is 201, the other is 200 with the same order_id, and one order exists
Test: tests/orders/idempotency.concurrency.spec.ts::one order for parallel same key (layer: integration)
Finish line: none: concurrency cannot be forced from outside; the integration test runs on a real database

## Error states

| State | Input | Expected | Test |
|---|---|---|---|
| transient: network | connection reset before the answer | the partner retries with the same key and gets 201 or 200, never a second order | tests/orders/idempotency.spec.ts::retry after reset |
| transient: 503 | database failover during the insert | 503 with Retry-After; transaction rolled back, key not stored | tests/orders/idempotency.spec.ts::503 leaves no key |
| definitive: 400 | missing key or invalid body | problem details, nothing stored | tests/orders/idempotency.spec.ts::rejects missing key |
| definitive: 401 | missing or wrong token | problem details, nothing stored | tests/orders/create.spec.ts::401 without token |
| definitive: 422 | key reused with another body | problem details code idempotency_key_reused | tests/orders/idempotency.spec.ts::rejects key reused with another body |

## Changes per file

- `src/orders/create.ts`: read the key, call `idempotency.run(partnerId, key, fingerprint, create)`.
- `src/orders/idempotency.ts` (new): lookup, fingerprint compare, insert in the same transaction.
- `migrations/0042_create_idempotency_keys.sql` (new): table and unique index (partner_id, key).

## Tests that are born

The five scenario tests above and the two error-state tests (retry after reset, 503 leaves no key).

## Contract

OpenAPI `POST /orders`: required header `Idempotency-Key` (string, up to 255); responses 201, 200
(replay), 400, 401, 422 with problem details. `openapi_diff.py` reports the new required header as
BREAKING for the web checkout: covered by the 7-day flag in D6.

## Env per environment

IDEMPOTENCY_TTL_HOURS=24 in dev, staging and production.

## Migration and data

Migration 0042 is additive (new table, index built before the table receives writes). No backfill.

## Rollout and rollback

Migration, then API with flag orders_key_optional_web on, then the web release, then the flag off.
Rollback: revert the API deploy; the table stays.

## Observability

Counter orders_idempotency_total by outcome; log line with the key hash and outcome, never the body.

## Out of scope

Idempotency on PUT /orders/{id} (TRK-150).

## Decisions to confirm

| # | Context | Options | Recommendation |
|---|---|---|---|
| 1 | Reused key with another body | 409 or 422 | 422 (closed by the owner on 07/12, matrix open question 1) |
