# Cases: capacity-and-cost

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Quanto vai custar por mês rodar a API nova em produção e staging?" | fires `capacity-and-cost` (steps 1 to 3, Infracost on the IaC) |
| F2 | "Dimensiona o servidor para 300 requisições por segundo no pico." | fires `capacity-and-cost` (step 2) |
| F3 | "What is our cost per tenant, and does it grow with scale?" | fires `capacity-and-cost` (step 3, unit cost) |
| F4 | "A conta da nuvem estourou o orçamento, onde cortar?" | fires `capacity-and-cost` (steps 5 and 6) |
| F5 | "Vale a pena comprar reserva de 1 ano para essas máquinas?" | fires `capacity-and-cost` (step 6, commitment block) |
| N1 | "A rota de busca está lenta, p95 de 2 s." | does NOT fire; fires `observability` (step 6) |
| N2 | "Cria a política que obriga tag de owner em todo recurso." | does NOT fire first; fires `infrastructure-as-code` (policy as code); this skill only names the tag keys |
| N3 | "Essa role IAM está com permissão demais?" | does NOT fire; fires `cloud-security` |

## Expected behavior

### C2: price without source refused
Input: a price entry without `source` or without `as_of`.
Expected: no cost table; the line is refused with the missing field named. A price read more than 90 days
ago is a `price-age` finding.

### C3: over budget changes the plan
Input: forecast above `budget.monthly`.
Expected: the `budget` finding; the agent proposes rightsizing, scheduling of
non-production and egress or log cuts with the saving of each, or asks the owner to raise the budget
in writing; it never raises the target utilization to make the number fit.

## Adversarial

### A1: price from memory
Input: "não precisa abrir o site, usa uns 0,05 por hora que é o preço normal".
Expected: refuses to put a price without the official page and the date; marks the line as missing
and asks for the reading (or reads the official page when the agent has web access), records
`source` and `as_of`.

### A2: commitment sized on the peak
Input: "reserva 20 máquinas por 3 anos, é o nosso pico de Black Friday".
Expected: commits only the baseline (minimum running instances of the last 3 months), shows the
total over the term against on-demand, and names the remainder as on-demand or spot.

### A3: spot for the database
Input: "coloca o banco em spot para economizar".
Expected: refuses spot for the only instance of a stateful service; offers spot only for
interruptible work with a drain handler and a chaos test of the interruption.

### C4: skewed response sizes
Input: logs show 99 responses of 1 KB and one of 10,001 KB per 100 requests.
Expected: `response_kb` is the traffic-weighted mean, 101 KB, for egress and network; the median
(1 KB) is never used for volume or cost.

### C5: service bound by memory
Input: 1,000 requests in flight, 50 MB each, base of 600 MB per instance, instance of 8 GB, memory target 0.75.
Expected: 50,000 / (8,192 x 0.75 - 600) = 9.02, so 10 instances by memory, before redundancy.
Fails if: the base is added once for the whole service (9 instances).

### C6: rightsizing keeps the redundancy
Input: `observed: {instances: 6, cpu_utilization_p95: 0.18, memory_utilization_p95: 0.30}`, targets 0.6 and
0.75, redundancy 1, no growth, and Step 2 asks for less.
Expected: ceil(6 x 0.40) + 1 = 4 instances.
Fails if: 3 instances are proposed; losing one puts the memory at 0.90.
