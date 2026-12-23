# Checklists, tests and signals

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Checklist while building

- [ ] Failure table written, and the writes table of `spec-bdd` step 3 closed when the flow has an external effect; one test per row exists and was red before the code.
- [ ] Every outbound call has a timeout; no default infinite timeout of the client library.
- [ ] Retries: closed transient list, backoff with jitter, single layer, budget under deadline.
- [ ] Every non-idempotent write retried anywhere has an idempotency key with a unique constraint.
- [ ] No dual write: DB change and event go through outbox; consumers use inbox.
- [ ] Multi-step flow has a state table with compensations, recorded with `decision-record`.
- [ ] Queues bounded, with dead letter, attempt limit and alerts.
- [ ] Concurrency and uniqueness tests run against the real database or broker, not a mock.

## Checklist while reviewing

- [ ] Find every network call in the diff (`grep` for the HTTP client, SDK, producer). Each one: timeout, retry policy, idempotency.
- [ ] With an external effect: each write and call of the diff is a row of the writes table, in the same order. A write with no row is a blocker.
- [ ] Any `catch` around a remote call that returns success or empty is a blocker.
- [ ] Any "save then publish" or "publish then save" without outbox is a blocker.
- [ ] Consumer handles duplicate and out-of-order delivery, with tests FM-5 and FM-6.
- [ ] Retry loops: find nested retries across layers; compute worst case with `"$SKILLS_DIR/distributed-systems/scripts/retry_budget.py"`.
- [ ] Webhook receivers: verify signature, dedupe by event id, respond fast, process async.

## Signals it does not fit

- In-process call with no I/O. A local function call does not need a circuit breaker.
- Read-only idempotent GET to an internal cache with fallback already tested.
- Batch job run by hand once (still needs: rerunnable without duplicating; see `data-evolution`).
