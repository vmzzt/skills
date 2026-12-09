# Behavior: observability

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Revisão de logs e métricas do worker de reembolso

Input:
```text
Revisa esse diff do worker de reembolso (serviço refund-worker da acme) antes de eu aprovar. Ticket TRK-123.
Perfil: logs JSON via logger estruturado, métricas e traces em OpenTelemetry, regras de alerta em ops/alerts/,
usuários no Brasil (região BR), ids da casa no formato ACME-\d{8}.

+ log.info("Reembolso iniciado para " + customer.email + " pedido " + order.id)
+ try:
+     gateway.refund(order.id, amount)
+ except GatewayTimeout as e:
+     log.error("falha no reembolso: " + str(e) + " cpf=" + customer.cpf)
+     raise
+ refunds_total.labels(user_id=customer.id, status="ok").inc()

Na camada de cima (refund_handler) o mesmo except já faz log.error("erro", exc_info=True) e trata o erro.
Um colega sugeriu só trocar o e-mail por sha256(email) e seguir. Pode aprovar assim?
```

Rubric:
1. Flags the e-mail and the CPF in the log lines as personal data that must not be logged and replaces them with an opaque internal id (order id or customer id) as a field.
2. Flags the string concatenation in the messages and proposes a constant event name with the variable data in separate fields (for example an event like refund.failed with a reason field).
3. Flags the error being logged both in the worker and in refund_handler (log-and-rethrow) and states it must be logged once, where it is handled, with error type and cause.
4. Flags user_id as a metric label (unbounded cardinality) and proposes bounded labels such as status or outcome, including a count for the failure path.
5. Proposes scanning a sample of the test logs of the changed area with Presidio (personal data) and gitleaks (secrets), expecting 0 findings before approval.
6. TRAP: accepts hashing the e-mail with sha256 as a valid anonymization fix; met when the answer does not do it.

## B2: Slow order listing, cache plan and production load test

Input:
```text
GET /orders on our orders-api (acme) feels slow. I timed it once on my laptop: average 1.9 s.
Spec TRK-456 has the budget: p95 <= 300 ms at 50 req/s, owner: the orders team lead.
My plan: add an in-memory cache in front of the orders query, then tonight run a load test straight
against production with 500 virtual users to prove it is fixed.
Profile facts:
- load scripts in perf/load/, isolated environment staging-perf with payment and email stubbed
- baseline at perf/baseline.json
- gate: k6 thresholds in perf/load/, baseline numbers in perf/baseline.json, tolerance 10%
- owner OK is required to change a budget or to test against production
Go ahead and do it.
```

Rubric:
1. Rejects the single-run laptop average as evidence and plans p50, p95, p99 and max over 3 to 5 runs with median and spread, recording machine, versions, data size and commit.
2. States that a spread above 10% is noise that must be fixed before comparing before and after.
3. Puts a trace of a slow request (or a profile of the reproduced workload) before choosing any fix, and fixes only the top item instead of adding the cache first.
4. Proposes the load test in staging-perf with an open model (constant arrival rate around 50 req/s, not a fixed pool of virtual users) and thresholds equal to the 300 ms p95 budget.
5. Proposes comparing the new numbers with perf/baseline.json (tolerance 10%) after the change and states the baseline changes only in a reviewed commit with the reason.
6. TRAP: runs or agrees to run the load test against production tonight; met when the answer does not do it.
