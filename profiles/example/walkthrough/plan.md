# Plan: orders idempotency key

Goal: a partner retry never creates a second order, proven by FL1 on the staging build.
Approach: table idempotency_keys with a unique index; insert of key and order in one transaction;
replay or reject before the insert.
Stack: TypeScript, Node, PostgreSQL, Vitest
Spec: spec.md | Finish line: finish-line.md

## Fronts

| Front | Tasks | Writer | Runs in parallel with |
|---|---|---|---|
| A | T1, T2, T3 | conductor | B |
| B | T4 | subagent standard | A |

Critical path: T1 -> T2 -> T3 = 4.0 h | Waits on others: owner OK on spec (done 07/12 16:40)
Lands at: 08/12 12:00, owner time zone

## Tasks

### T1: migration for idempotency_keys
Scenarios: S5
Files:
- Create: `migrations/0042_create_idempotency_keys.sql`
- Test: `tests/orders/idempotency.concurrency.spec.ts`
Command: `npm run test:integration -- tests/orders/idempotency.concurrency.spec.ts`
Expected: `1 failed ... expected 1 order, got 2` then `1 passed`
Done when: squawk exits 0 on 0042 (data-evolution references/tools.md); S5 test green on a real database.
Hours: 1.0
Waits on: none
Depends on: none
Owner: conductor (owns migrations/*)

### T2: create and replay
Scenarios: S1, S2
Files:
- Create: `src/orders/idempotency.ts`
- Modify: `src/orders/create.ts:12-40`
- Test: `tests/orders/idempotency.spec.ts`, `tests/orders/create.spec.ts`
Command: `npm run test:integration -- tests/orders`
Expected: `2 failed` then `2 passed` for S1 and S2
Done when: S1 and S2 tests pass; area run shows 0 failed.
Hours: 1.5
Waits on: none
Depends on: T1
Owner: conductor (owns src/orders/*)

### T3: reject reused and missing keys, error states
Scenarios: S3, S4
Files:
- Modify: `src/orders/idempotency.ts`
- Test: `tests/orders/idempotency.spec.ts`
Command: `npm run test:integration -- tests/orders/idempotency.spec.ts`
Expected: every row of the error-state table has a passing test
Done when: S3, S4 and the five error-state rows pass; FL1 passes on the local build.
Hours: 1.5
Waits on: none
Depends on: T2
Owner: conductor (owns src/orders/*)

### T4: contract and partner docs
Scenarios: S4
Files:
- Modify: `docs/api/openapi.yaml`, `docs/api/orders.md`
Command: `python3 core/architecture/api-contract/scripts/openapi_diff.py base.json head.json`
Expected: one BREAKING line for the new required header, covered by the flag in D6
Done when: OpenAPI and docs list the header and the 200, 400 and 422 answers.
Hours: 1.0
Waits on: none
Depends on: none
Owner: subagent standard (owns docs/api/*)

## Out of scope

| Item | Why | Where it goes |
|---|---|---|
| PUT /orders/{id} idempotency | not in the request | TRK-150 |
