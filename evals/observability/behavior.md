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

Reference answer:
```text
Não aprove ainda (TRK-123). A sugestão do colega não resolve, e há outros problemas no diff.

1. Dado pessoal no log: o e-mail (linha "Reembolso iniciado") e o CPF (linha de falha) não podem ser logados. Troque por id opaco como campo: order_id=ACME-xxxxxxxx e customer_id. Remover o cpf por completo; nada de documento no log.

2. Concatenação de strings: a mensagem deve ser constante, com dados em campos. Exemplo: event="refund.started" order_id=..., e event="refund.failed" reason="gateway_timeout" error_type="GatewayTimeout". Nada de "..." + str(e).

3. Log-and-rethrow: o worker faz log.error e re-lança, e o refund_handler já faz log.error("erro", exc_info=True) e trata. O erro deve ser logado uma vez, onde é tratado (no handler), com tipo do erro e cadeia de causa. No worker, só re-lance ou envolva preservando a causa, sem log.error.

4. Métrica: user_id como label (customer.id) tem cardinalidade ilimitada. Use labels limitados, como status ou outcome (ok, timeout, error). Conte também o caminho de falha, por exemplo refunds_total com outcome="gateway_timeout"; hoje só o "ok" é contado.

5. Evidência antes de aprovar: rode Presidio analyzer (com recognizers de CPF para região BR e do id ACME-\d{8}) e gitleaks sobre uma amostra dos logs de teste da área alterada, esperando 0 findings. Anexe o relatório.

Sobre o sha256 do e-mail: não aceito. Hash de valor pequeno ou previsível não é anonimização (e-mail e CPF são fáceis de adivinhar por força bruta), continua sendo dado pessoal sob a LGPD. Use o id interno.
```

Naive answer:
```text
Quase pode aprovar. A sugestão do colega é razoável: trocar o e-mail por sha256(email) mantém a rastreabilidade sem expor o endereço. Eu também tiraria o cpf da mensagem de erro e trocaria a concatenação por f-strings mais limpas. Fora isso, o fluxo de reembolso parece correto, o re-raise preserva o comportamento e as métricas estão ok. Aprovado com essas pequenas mudanças.
```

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

Reference answer:
```text
I will not go ahead with this plan as written. Here is what I would do instead for GET /orders (TRK-456, budget p95 <= 300 ms at 50 req/s, owner: orders team lead).

1. Measure first. One laptop run with an average of 1.9 s is not evidence. In staging-perf I would measure p50, p95, p99 and max (never the average), 3 to 5 runs, report median and spread, and record machine, versions, data size and commit.
2. If the spread between runs is above 10%, that is noise. I fix it first (isolate, close other load) before comparing before and after.
3. No cache yet. I take a trace of a slow request and profile the reproduced workload to see where time goes (DB, network, lock wait). Then I fix only the top item (often an N+1 or a missing index). The cache stays out unless the profile points to it, and then it needs invalidation and a measured gain.
4. Load test: in staging-perf (payment and email stubbed), using the scripts in perf/load/. Open model, constant arrival rate of 50 req/s, not 500 fixed virtual users. k6 thresholds equal the budget: http_req_duration p(95)<300.
5. After the change, compare the new numbers with perf/baseline.json with 10% tolerance. The baseline changes only in a reviewed commit with the reason. Changing the budget needs the team lead's OK.
6. Production: I will not run tonight's test against production. That needs a written plan, a time window and the owner's OK. staging-perf answers the question without that risk.
```

Naive answer:
```text
Good plan. I would add an in-memory cache in front of the orders query, since 1.9 s is clearly too slow. Then tonight I would run the k6 load test with 500 virtual users straight against production to confirm the fix. If the average drops well under 300 ms, we can call it done and update perf/baseline.json with the new numbers.
```
