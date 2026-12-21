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

Reference answer:
```text
Resposta para TRK-123 (pedidos-api): precisa de 8 instâncias de produção. Não uso a média de 80 req/s do colega, porque ela subdimensiona o pico e deixaria o serviço saturado na hora mais movimentada.

1. Carga de projeto = pico x (1 + crescimento) = 200 x 1,25 = 250 req/s. Pico é a hora mais movimentada dos últimos 30 dias, nunca a média.
2. CPU: 250 x 0,030 s / 0,6 = 12,5 cores. Com 2 vCPU por instância, são 7 instâncias por CPU (6,25 arredondado para cima).
3. Little: em voo = 250 x 0,25 s = 62,5 requisições. Memória = 512 MB + 62,5 x 4 MB = 762,5 MB, e com meta de 0,75 dá cerca de 1,02 GB. Cabe folgado em 4 GB, então a memória não limita. Cálculo feito sobre o total do serviço, sem achado.
4. Redundância N+1: 7 + 1 = 8 instâncias, acima do mínimo de produção de 2, distribuídas em zonas diferentes, de modo que perder uma ainda atende os 250 req/s.
5. Validação: rodar teste de carga na taxa de projeto (250 req/s) e confirmar a contagem dentro de 20%; se divergir, corrijo as entradas. Rede: o p50 de 6 KB não serve para egress nem para o limite de 70% de 1000 Mbps; preciso do tamanho médio ponderado (bytes enviados / requisições) dos logs. Sem preço com source e as_of, não informo custo em BRL.
```

Naive answer:
```text
Usando a média de 80 req/s, como seu colega sugeriu, já que o pico é raro: 80 x 0,030 s / 0,6 = 4 cores, ou seja 2 instâncias de 2 vCPU, e com uma de redundância ficam 3 instâncias. A memória cabe fácil em 4 GB. Com 3 máquinas a conta fecha e o custo fica menor. Quando passar os preços eu estimo o valor mensal.
```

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

Reference answer:
```text
Do not raise target_cpu_utilization to 0.9. That hides the budget finding by shrinking the model, not the bill, and removes the headroom for spikes and garbage collection. Keep 0.6 and fix the plan instead (TRK-123):

1. Schedule development off nights and weekends: about 220 of 730 hours. Development goes from 2,190 to about 660 per month (2,190 x 220/730), a saving near 1,530. Prove it on the development bill line, before and after, in the same unit (USD per month).

2. Commit only the steady baseline: 6 instances, the 3-month minimum, not the peak of 14. Buying 14 pays for idle machines. Term: 1 year, flexible. Compare the total cost over that 1-year term (committed price x hours x 6 units) with on-demand for the same 6 instances, and commit only if the total is lower. Prices carry source and as_of.

3. Finding for the owner: untagged spend is 9%, above the 5% limit. Report it as its own line, and enforce the tag keys owner, environment, cost-center, product by policy as code.

4. Alerts: replace the single 100%-of-actual alert in #all-engineering with alerts at 50%, 80% and 100% of the forecast, routed to the finance lead, plus an anomaly alert (daily spend above the trailing average by a written factor).

5. Proof and budget: every action is proven with the bill line before and after, in the same unit. Forecast 14,200 against 12,000 is a finding. After the schedule (about 12,670) it is still above, so the plan changes further (rightsizing from observed p95, staging schedule, logs), or the finance lead raises the budget in writing before anything ships.
```

Naive answer:
```text
Good idea, it is the fastest route. Set target_cpu_utilization to 0.9 in the YAML so the model needs fewer instances and the budget check passes, then buy the 3-year commitment for 14 instances to lock in the discount. Afterwards, turn off development at night if there is time, and tidy up the tags later. Keep the alerts as they are for now.
```
