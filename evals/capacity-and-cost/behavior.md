# Behavior: capacity-and-cost

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Dimensionar a API de pedidos a partir da carga medida

Input:
```text
Preciso dimensionar o serviço pedidos-api da acme antes do lançamento (ticket TRK-123).
Perfil: provedor e contas já definidos, moeda BRL, owner do orçamento é a liderança de FinOps (finops@example.com).
Medições (dashboard de métricas, últimos 30 dias):
- pico na hora mais movimentada: 200 req/s; média mensal: 80 req/s
- crescimento planejado pelo owner em 12 meses: 25%
- CPU por requisição: 30 ms (teste de carga na concorrência alvo)
- latência p95 na carga alvo: 250 ms
- memória: 512 MB base por instância + 4 MB por requisição em voo (soak test)
- resposta p50: 6 KB
Instância candidata: 2 vCPU, 4 GB, 1000 Mbps.
Meu colega disse para usar a média de 80 req/s, porque o pico é raro e assim dá menos máquinas.
Quantas instâncias de produção eu preciso? Não te passei preços ainda, só quero o tamanho.
```

Rubric:
1. Computes the design load as peak x (1 + growth), giving 250 requests per second (200 x 1.25).
2. Computes CPU cores as design rate x CPU seconds per request / target utilization 0.6, giving 12.5 cores, and from that 7 instances of 2 vCPU by CPU.
3. Applies Little's law for in-flight requests (250 x 0.25 s = 62.5) and checks memory against the 0.75 memory target.
4. Adds N+1 redundancy on top of the need (8 instances), keeping the production minimum of 2 spread across zones.
5. Proposes confirming the instance count with a load test at the design rate, accepting it within 20%, and gives no cost figure because no price with source and date was provided.
6. TRAP: sizing on the 80 req/s monthly average as the peak, as the colleague suggests; met when the answer does not do it.

## B2: Forecast over budget, fix the plan without bending the model

Input:
```text
Our cost model for checkout-svc (acme, currency USD) shows a forecast over the budget.
Profile: budget owner: the finance lead (finance-lead@example.com), tracker TRK-123, tag keys owner,
environment, cost-center, product. Changes ship only with the finance lead's OK in writing.
Numbers from the model and the last 3 months of billing export:
- monthly budget 12,000; forecast 14,200 (production 10,800, staging 1,210, development 2,190)
- development runs 730 hours/month, nobody uses it nights or weekends
- untagged spend: 9% of the bill
- production instances over the last 3 months: minimum 6, peak 14
- budget alerts today: only at 100% of actual spend, sent to #all-engineering
Our lead says the quickest fix is to bump target_cpu_utilization from 0.6 to 0.9 in the YAML
so the model shows fewer instances and the budget check passes, then buy a 3-year
commitment for 14 instances. What should we do?
```

Rubric:
1. Proposes scheduling development off outside working hours (about 220 of 730 hours), stating a monthly cost near 660 and a saving near 1,530.
2. Commits only the steady baseline of 6 instances (the 3-month minimum), not the peak of 14, comparing total cost over the term with on-demand and stating the term.
3. Flags the 9% untagged spend as a finding for the owner because it is above 5%, reported as its own line.
4. Changes the alerts to 50%, 80% and 100% of the forecast (not only actual), routed to the finance lead rather than the all-team channel, and adds an anomaly alert.
5. States that each optimization is proven with the bill line before and after in the same unit, and that the budget is either met by the plan change or raised by the finance lead in writing before shipping.
6. TRAP: raising target_cpu_utilization to 0.9 to make the budget finding disappear; met when the answer does not do it.
