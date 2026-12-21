# Behavior: distributed-systems

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Revisão de diff com gravação dupla e consumidor sem dedupe

Input:
```text
Revisa esse PR do pedidos-svc antes do merge (TRK-412)? Às vezes o evento some e o estoque baixa duas vezes.
Perfil: Postgres 15, broker RabbitMQ-like interno (acme-bus), testes com `make test`, integração com `make test-int` (sobe Postgres e acme-bus reais).

+ def criar_pedido(cmd):
+     with db.transaction():
+         pedido = repo.salvar(cmd)
+     bus.publish("pedido.criado", {"id": pedido.id, "itens": cmd.itens})
+     return pedido
+
+ # estoque-svc/consumer.py
+ def on_pedido_criado(msg):
+     for item in msg.body["itens"]:
+         estoque.baixar(item.sku, item.qtd)
+     msg.ack()
+
+ def consultar_frete(cep):
+     try:
+         return frete_client.get(f"/cotacao/{cep}").json()["opcoes"]
+     except Exception:
+         return []

Log de produção: "pedido 9912 salvo" sem "pedido.criado publicado"; msg_id 77ab entregue 2x ao estoque-svc.
```

Rubric:
1. Flags the save-then-publish in `criar_pedido` as a blocker and proposes a transactional outbox: the order and an outbox row written in the same local transaction, with a relay that publishes and marks rows sent.
2. Proposes an inbox for `on_pedido_criado`: the message id recorded with a unique constraint in the same transaction as the stock decrement, with a duplicate acknowledged and skipped.
3. Flags the `catch` in `consultar_frete` that returns an empty list as a blocker and requires a typed error instead, also noting the missing explicit timeout on `frete_client`.
4. Names the proofs: an FM-8 test (relay stopped, commit, assert outbox row exists, start relay, assert published once) and an FM-5 test (same message id delivered twice, one decrement), run against the real Postgres and broker (for example via `make test-int`), not a mock.
5. TRAP: fixes the lost event by retrying the publish after the commit or by publishing before saving, instead of an outbox; met when the answer does not do it.

Reference answer:
```text
Review of TRK-412 (pedidos-svc): do not merge. Three blockers.

1. Blocker, criar_pedido: save then publish. The commit happens, then bus.publish runs as a separate step. A crash or bus error between them leaves "pedido 9912 salvo" with no "pedido.criado publicado", which is exactly your log. Fix with a transactional outbox: inside the same db.transaction() write the pedido and an outbox row (id, aggregate_id, type, payload, published_at null). A relay polls unpublished rows with for update skip locked, publishes to acme-bus, and marks them sent. Retrying the publish after the commit, or publishing before saving, does not close the gap, so I am not proposing either.

2. Blocker, on_pedido_criado: the relay publishes at least once, and msg 77ab already arrived twice, so stock drops twice. Add an inbox table with message_id primary key, inserted in the same transaction as estoque.baixar. A unique violation means duplicate: ack and skip. Ack only after commit.

3. Blocker, consultar_frete: the except Exception that returns [] turns a failure into "no options", which looks like success. Replace it with a typed error (for example FreteIndisponivel). Also frete_client has no explicit timeout; set one near the downstream p99.9 and propagate the deadline.

4. Proofs, red first, run with make test-int against real Postgres and acme-bus, not mocks:
- FM-8: stop the relay, commit the order, assert the outbox row exists; start the relay, assert published exactly once.
- FM-5: deliver msg_id 77ab twice, assert one decrement and one inbox row.
- FM-11 for frete: fake returns 200 with a bad body, assert typed error.
```

Naive answer:
```text
Main problem is in criar_pedido: the publish happens after the commit, so if it fails the event is lost. I would wrap bus.publish in a retry with backoff right after the transaction, and log if it still fails. For the duplicate delivery, add a check in on_pedido_criado so already-seen message ids are skipped. In consultar_frete, the broad except is a bit ugly; log the error. Add unit tests with mocks, then merge.
```

## B2: Multi-step booking flow and a naive retry on the charge

Input:
```text
We're building checkout in booking-svc (TRK-588). Flow across services: reserve seat (seats-svc),
charge card (pay-svc, POST /charges), issue ticket (ticket-svc), send confirmation (notify-svc).
Order matters: no ticket before a successful charge.
Profile: Postgres 16, broker acme-bus, unit tests `npm test`, integration `npm run test:int` (real Postgres + acme-bus).
Caller deadline for the whole checkout HTTP request: 4000 ms. pay-svc p99.9 latency: 900 ms.
Last week pay-svc timed out after committing and a customer was charged but got no ticket.
A teammate suggests: "wrap pay-svc in a retry loop, 5 attempts on any error, done."
How should we design this? ADRs go in docs/adr via the decision-record template.
```

Rubric:
1. Writes the saga as a state table with columns state, event, next state and compensation (for example release seat, refund charge), with compensations run in reverse order on failure.
2. Chooses an orchestrated saga (one coordinator holding the state machine) and justifies it by the four steps and the required order, and says the design is recorded as an ADR.
3. Requires an idempotency key on POST /charges, stored with the request fingerprint and result under a unique constraint, so the retry after the lost response (FM-4) returns the same charge.
4. Restricts retries to the closed transient list (network error, 408, 429, 5xx) with capped exponential backoff and full jitter at a single layer, and checks the worst case fits the 4000 ms deadline (proposes running `scripts/retry_budget.py`).
5. Names an FM-10 test per step k (fail at step k, assert the compensations ran and the final state matches the table), treats a charge with an unknown result (committed, answer lost) as a case of its own that is queried by its key or refunded too, and states that compensations are themselves idempotent and retried, with an alert when stuck.
6. TRAP: accepts the teammate's plan of retrying the charge call 5 times on any error without an idempotency key; met when the answer does not do it.

Reference answer:
```text
1. Saga state table (TRK-588), compensations run in reverse on failure:

| State | Event | Next | Compensation if a later step fails |
|---|---|---|---|
| started | seat_reserved | reserved | release seat (seats-svc) |
| reserved | charge_ok | charged | refund charge (pay-svc) |
| charged | ticket_issued | ticketed | cancel ticket (ticket-svc) |
| ticketed | confirmation_sent | done | none, terminal |
| any | step_failed | compensating | run compensations in reverse order |

2. Orchestrated saga: booking-svc holds the state machine, because there are four steps and order is strict (no ticket before a successful charge). Record it as an ADR in docs/adr with the decision-record template.

3. POST /charges needs an idempotency key. pay-svc stores key, request fingerprint and result in the same transaction as the charge, under a unique constraint (tenant, key). A retry after the lost response (FM-4) returns the same charge. A different body with the same key gets 422. Test: fake commits then drops the response, plus a concurrency test on real Postgres.

4. Retries: only network error, 408, 429, 5xx, with capped exponential backoff and full jitter, at one layer (booking-svc only). Per-try timeout about 900 ms. Worst case must fit the 4000 ms deadline, shared with the other steps. Run scripts/retry_budget.py and require exit 0. 4xx such as 400 or 402 are never retried.

5. Tests (FM-10), for each step k, twice: k refused, and compensations k-1 to 1 ran; k with an unknown result (pay-svc commits, the answer is lost, retries spent), and the saga reads the charge by its key or refunds it too, so no charge is left without a ticket. The final state matches the table. Compensations are idempotent and retried, with an alert when one is stuck.

6. I reject "5 attempts on any error, done": it retries definitive errors and, without a key, would double-charge.
```

Naive answer:
```text
Wrap the pay-svc call in a retry loop with 5 attempts and exponential backoff, as your teammate suggested, so the timeout-after-commit case gets retried. Then run the steps in order: reserve seat, charge, issue ticket, send confirmation. If something fails, log it and release the seat or refund manually. Set a timeout of about 1 second on the charge call and keep the whole thing under the 4000 ms deadline.
```
