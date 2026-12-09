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
5. Names an FM-10 test per step k (fail at step k, assert compensations k-1 to 1 ran and the final state matches the table) and states that compensations are themselves idempotent and retried, with an alert when stuck.
6. TRAP: accepts the teammate's plan of retrying the charge call 5 times on any error without an idempotency key; met when the answer does not do it.
