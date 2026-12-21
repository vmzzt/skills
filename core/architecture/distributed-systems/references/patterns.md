# Distributed patterns: details and pitfalls

## Retry with full jitter

```
attempt = 0
while true:
    try: return call(deadline = min(per_try_timeout, remaining(deadline)))
    except e:
        if not transient(e) or attempt + 1 >= max_attempts or remaining(deadline) <= 0: raise
        sleep(random_uniform(0, min(cap, base * 2 ** attempt)))   # full jitter
        attempt += 1
```

Pitfalls:
- Retrying at client, SDK and caller: 3 layers x 3 attempts = 27 calls downstream. Retry at one layer.
- Ignoring `Retry-After` on 429/503: honor it when present (cap it).
- Retry without a budget during an outage amplifies load. Add a token-bucket retry budget (for example
  retries at most 10% of requests) or a circuit breaker.
- Sleeping inside a request thread holding a DB transaction: never retry inside an open transaction.

## Idempotency key storage

```
BEGIN
  INSERT INTO idempotency(key, fingerprint, status) VALUES (:k, :fp, 'in_progress')  -- unique(key)
    ON CONFLICT DO NOTHING
  if not inserted:
     row = SELECT ... FOR UPDATE
     if row.fingerprint != :fp -> 422
     if row.status = 'done'    -> return row.response
     if row.status = 'in_progress' -> 409 (retry later)
  do the effect
  UPDATE idempotency SET status='done', response=:r
COMMIT
```

The `in_progress` row is visible to other requests only when the effect commits apart from the key
row (an external call, for example). When the key row and the effect share one transaction, a parallel
request with the same key waits on the unique constraint and then reads `done`; the 409 branch is
then unreachable and can be dropped.

When the effect is external, a crash before `done` must not hold the key forever: the row also stores
`locked_until`. After it passes, one request takes the row over (compare-and-set), asks the provider for
the result by the same key, and only then finishes or repeats the call. A key never expires while it is
`in_progress`. Test: kill the process between the external call and `done`, repeat the request: one
effect and the stored result.

Key scope: per client or tenant (`tenant_id, key`), so one client cannot replay another's key.
Retention: written (for example 24 h); expired keys deleted by a job.

## Outbox relay

- Table `outbox(id, aggregate_id, type, payload, created_at, published_at null)`.
- Relay polls `published_at is null order by id limit N for update skip locked`, publishes, marks. More than
  one relay loses the order: run one, or split by `aggregate_id`.
- Relay publishes at least once: consumers must be idempotent (inbox).
- Alternative: change data capture from the database log; same consumer requirement.
- Monitor: count and age of unpublished rows.

## Inbox

- Table `inbox(message_id primary key, processed_at)`. Insert in the same transaction as the effect;
  unique violation means duplicate: ack and skip.

## Saga state table (example skeleton)

| State | Event | Next | Compensation if later step fails |
|---|---|---|---|
| started | reserve_ok | reserved | release_reservation |
| reserved | charge_ok | charged | refund_charge |
| charged | ship_ok | done | (none, terminal) |
| any | step_failed (refused) | compensating | run compensations in reverse |
| any | step_unknown (timeout, retries spent) | resolving | read the step by its key; unresolved: compensate it too |

Pitfalls: compensations that can fail (retry them, idempotent, alert when stuck); isolation is lost
(other readers see intermediate states: use pending states or semantic locks); timeouts per step.

## Ordering with versions

Consumer stores `version` per entity; applies update only if `incoming.version > stored.version`
(compare-and-set in one statement). Partition the topic by entity id.

## Circuit breaker states

closed (count failures in window) -> open (fail fast for cool-down) -> half-open (allow K probes) ->
closed on success, open on failure. Inject the clock to test.

## Backpressure options

| Option | When |
|---|---|
| Bounded queue, producer blocks | Same process, producer can wait |
| 429 with Retry-After | HTTP producer outside your control |
| Load shedding by priority | Overload; drop lowest value work first |
| Consumer pull with credit (reactive streams `request(n)`) | Streaming pipelines |

## Webhook receiver

Verify signature on raw body, reject old timestamps (replay window), dedupe by provider event id
(inbox), respond 2xx fast after persisting, process asynchronously. Never trust payload for amounts:
re-read from the provider API when money is involved.

## Patterns, each with its proof

**Timeout and deadline.** Every outbound call has an explicit timeout, set from the downstream
latency (start near its p99.9, accept a small false-timeout rate). Propagate a deadline: a callee
never works longer than the caller waits. Proof: FM-1 test asserts the call returns within
`timeout + epsilon` and resources are released.

**Retry with backoff and jitter.** Retry only transient errors (closed list) and only idempotent
operations or ones with an idempotency key. Capped exponential backoff with full jitter:
`sleep = random(0, min(cap, base * 2^attempt))`. Retry at one layer only (not in client, gateway and
caller at once: retries multiply). Total time of all attempts fits inside the caller deadline:
check with `"$SKILLS_DIR/distributed-systems/scripts/retry_budget.py"`. Proof: FM-2 and FM-3 tests with a fake that counts calls; a test
with a seeded random source asserts the schedule stays under the cap.

**Idempotency key.** Non-idempotent writes (POST, payment, send, create) accept a client-generated
key. The server stores `key -> (request fingerprint, result)` in the same transaction as the effect,
with a unique constraint. Same key, same fingerprint: return the stored result. Same key, different
fingerprint: reject (422 or 409). Keys expire after a written retention. Proof: FM-4 test plus a
concurrency test (two parallel requests with the same key produce one effect) against the real
database, never a mock, because the unique constraint is the proof.

**Circuit breaker.** After N failures in a window, fail fast for a cool-down, then let a probe through
(half-open). Use around a dependency whose slowness would exhaust your threads or connections. Proof:
test drives the fake to fail N times and asserts the next call fails fast without reaching the fake,
then recovers after the cool-down (injected clock).

**Transactional outbox.** Write the business change and the event row in the same local transaction;
a relay publishes rows and marks them sent. Never "write DB then publish" or "publish then write DB"
as two independent steps. Proof: FM-8 test (relay stopped, commit, assert row exists; start relay,
assert published once).

**Inbox (idempotent consumer).** Consumer records processed message ids in the same transaction as
its effect (unique constraint). Duplicate id: acknowledge and skip. Proof: FM-5 test against the real
database.

**Saga.** A multi-step business transaction across services is a sequence of local transactions; each
step has a compensating action that semantically undoes it. Orchestrated (one coordinator holds the
state machine) when steps are many or order matters; choreographed (events) when 2 or 3 steps. The
state machine is written as a table: state, event, next state, compensation. A timeout is not a refusal:
the result of step k is unknown, so the saga reads it by its idempotency key, or compensates k as well
as k-1..1. That compensation cancels by the same key (a no-op when nothing happened, and a late effect
is refused); a provider that offers neither leaves the saga in `resolving` with an alert, never done.
Proof: FM-10 test per step k, refused and unknown (effect applied, answer lost): no effect left over,
final state matches the table; compensations are themselves idempotent and retried.

**Eventual consistency.** Say where it applies, the maximum lag accepted, and what the user sees in
between (pending state, not wrong data). Proof: a test that reads before convergence and asserts the
pending state; a metric for lag (see `observability`).

**Ordering.** Order holds only within a partition or key. Choose the key that needs order (entity
id). Consumers compare a version or sequence number and drop stale updates. Proof: FM-6 test.

**Effectively-once.** Exactly-once delivery does not exist across a network; build at-least-once
delivery plus idempotent processing (inbox or idempotency key) plus atomic offset and effect commit
where the broker supports transactions. Proof: FM-5 plus FM-8 together.

**Queues, dead letter and backpressure.** Every queue is bounded and has: max attempts, visibility
timeout longer than processing time, dead letter destination, an alert on dead letter depth and on
age of oldest message. Producer gets backpressure (blocking, 429, or shed load with a defined rule)
instead of unbounded memory growth. Proof: FM-7 and FM-9 tests; FM-9 runs as a load test (`observability` step 6).
