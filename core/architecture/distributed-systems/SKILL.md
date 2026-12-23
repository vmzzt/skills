---
name: distributed-systems
description: >-
  Makes calls, messages and jobs across process boundaries correct under failure: idempotency keys
  of messages, retries with capped backoff, jitter and budget, timeouts, circuit breaker, outbox and
  inbox, saga, ordering, dead letters, backpressure, each with its test. Use to design one or for a
  failure seen in one; an order to add or change one is deliver-task, which calls this. Gatilhos:
  "retry", "timeout", "webhook duplicado", "fila", "evento publicado depois do commit", "evento
  some", "saga", "idempotência entre serviços", "exactly once".
---

# distributed-systems

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Every network call can fail, be slow, succeed without telling you, or arrive twice. Code that works
only when the network behaves is a bug waiting for load. Each pattern below comes with the failure it
handles and the test that proves it. No pattern without its test.

Roles: `standard` writes the tests listed; `strong` designs the consistency model and reviews.

## Step 0. Inputs

1. Project profile: `stack.adapter`, `stack.notes` (broker, database), `environments.local` and
   `environments.staging` (which one has the real broker; not written: ask once).
2. `impact-map` output: every producer and consumer of the call, event or table (file:line).
3. The failure table of the spec, when there is one; else Step 1 writes it. Money or an external effect: also
   the writes table of `spec-bdd` step 3 (the order of the writes and calls, and the final state of each when
   the flow stops or is cancelled); it is closed there, never copied here. No code before they exist.

## Step 1. Start from the failure table

Before code, one row per way the interaction can go wrong. One test per row.

| # | Failure | Expected behavior | Test |
|---|---|---|---|
| FM-1 | Downstream slow beyond deadline | Timeout, caller gets typed error, no thread leak | Fake server with delay |
| FM-2 | Downstream 5xx, 429, 408, network reset | Retry with backoff and jitter, within budget | Fake returns error N times then OK |
| FM-3 | Downstream 4xx (except 408, 429) | No retry; typed error surfaces | Fake returns 400/404/409 |
| FM-4 | Success but response lost (timeout after commit) | Retry is safe: idempotency key returns same result | Fake commits then drops response |
| FM-5 | Same message delivered twice | Processed once; second is a no-op | Deliver same message id twice |
| FM-6 | Messages out of order | Older does not overwrite newer | Deliver v2 then v1 |
| FM-7 | Poison message | Moves to dead letter after N attempts, alert fires | Message that always throws |
| FM-8 | Crash between DB write and publish | Event still published (outbox) | Kill after commit, before publish |
| FM-9 | Producer faster than consumer | Bounded queue, backpressure or shedding, no OOM | Load with slow consumer |
| FM-10 | Partial failure in multi-step flow | Compensations run; final state consistent | Fail step k of n: refused, and result unknown |
| FM-11 | Malformed or unconfirmed answer (200 without the expected field) | Error state, never "success" or "empty" | Fake returns 200 with bad body |

Transient is the closed list of `spec-bdd` step 3: network error, 408, 429, 5xx. Everything else is
definitive.

## Step 2. Patterns, each with its proof

Each pattern ships with the test of its failure mode row (full rules, pseudo-code and pitfalls:
`references/patterns.md`):

| Pattern | Rule | Proof |
|---|---|---|
| Timeout and deadline | explicit timeout near the downstream p99.9; deadline propagated | FM-1 |
| Retry | transient errors only, idempotent operations only, capped exponential backoff with full jitter, one layer, total inside the deadline (`"$SKILLS_DIR/distributed-systems/scripts/retry_budget.py"`) | FM-2, FM-3 |
| Idempotency key | key, fingerprint and result stored in the effect transaction with a unique constraint, on the side that applies the effect (a call to another service: its endpoint stores them, and the design says so); other body: 409 or 422 | FM-4 plus a concurrency test on the real database |
| Circuit breaker | fail fast after N failures, half-open probe after a cool-down | test with an injected clock |
| Transactional outbox | business change and event row in one local transaction; a relay publishes | FM-8 |
| Inbox | processed ids stored with the effect under a unique constraint | FM-5 on the real database |
| Saga | local steps with idempotent compensations, retried, with an alert when one is stuck; state machine written as a table | FM-10 per step, twice: step k refused (compensations k-1 to 1 ran) and step k with an unknown result, effect applied and answer lost (resolved by its key or compensated too); no effect left over, final state |
| Eventual consistency | where, maximum lag, pending state shown | test before convergence plus a lag metric |
| Ordering | order only per partition key; consumers drop stale versions | FM-6 |
| Effectively-once | at-least-once delivery plus idempotent processing | FM-5 plus FM-8 |
| Queues | bounded, max attempts, visibility timeout, dead letter with alerts, backpressure | FM-7, FM-9 (load test) |

## Step 3. Checklists, tests and signals

Read `references/checklists.md` at two moments: while building, tick every box of its building
checklist; while reviewing, tick every box of its reviewing checklist, each with file:line. Every
failure mode row of Step 1 has its test written red first (`tdd`). Its "Signals it does not fit" list says when to hand the task to another skill.

## Step 4. Output

Fill the template of `references/output.md`, every line.

Sources: `references/sources.md`.
