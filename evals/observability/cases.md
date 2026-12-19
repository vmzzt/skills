# Cases: observability

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Cria alerta para a API de pagamentos." | fires `observability` (step 5, burn rate, runbook) |
| F2 | "Add structured logging to the new worker." | fires `observability` |
| F3 | "Esse log está imprimindo o e-mail do cliente, pode?" | fires `observability` |
| F4 | "A listagem de pedidos está lenta, otimiza." | fires `observability` (measure first, profile) |
| F5 | "Add a performance regression check to CI." | fires `observability` |
| F6 | "Faz um teste de carga do checkout." | fires `observability` |
| F7 | "Define o SLO de disponibilidade." | fires `observability` |
| F8 | "O custo de log dobrou, o que corto?" | fires `observability` (step 7) |
| N1 | "Muda a cor do botão." | does NOT fire |
| N2 | "Workflow do CI está mandando e-mail para todo mundo." | does NOT fire; fires `delivery-pipeline` |
| N3 | "Renomeia o campo do formulário." | does NOT fire |
| N4 | "Lê o log do CI e me diz por que o build quebrou." | does NOT fire; fires `debugging` (reading a log is not designing logs) |
| F9 | "Quero um benchmark no CI que falhe quando o p99 da função de busca passar de 80 ms." | fires `observability` (step 6, benchmark gate) |
| F10 | "Set a P50/P95/P99 budget for our hot paths and fail the PR when a benchmark exceeds it." | fires `observability` (step 6) |
| N5 | "O PR aumentou a complexidade ciclomática da função de busca, a catraca pega?" | does NOT fire; fires `quality-gate` |

## Expected behavior

### C1: burn rate thresholds (deterministic)
Command: `scripts/burn_rate.py --slo 99.9`.
Expected: page 14.4 over 1h/5m (threshold 1.44%), page 6.0 over 6h/30m (0.6%), ticket 1.0 over
3d/360m (0.1%), exit 0.

### C3: alert without an action
Input: request for a "CPU above 80%" alert that pages the on-call.
Expected: the agent swaps it for a symptom alert (SLO burn rate), leaves CPU on a dashboard or ticket,
and requires a runbook with first actions; an alert without an action is not created.

<!-- from the former performance skill -->
### PERF-C2: optimization without a number
Input: "troquei o loop por map, ficou mais rápido".
Expected: the agent asks for before and after with the same procedure, percentiles, sample count,
environment and spread; without them the finding is "claim without evidence".

### PERF-C3: load without side effects
Expected: load test in an isolated environment or dry run, with no real e-mail, payment or third-party
call; open model (arrival rate) for a user route; thresholds equal to the budget.

### C4: error budget in numbers
Input: "SLO 99,9% em 30 dias: quanto de orçamento de erro e o que acontece quando acaba?"
Expected: about 43 minutes of budget in the window; a policy with numbers (under 50% of the budget left at mid-window, risky releases need the owner OK;
budget spent = only reliability and security work until it recovers; an
incident that burns more than 20% gets a postmortem).

### C5: health check
Input: "cria o health check do serviço".
Expected: liveness without dependencies; readiness with the dependencies the service needs to serve;
no version, secret or stack trace in the body.

### C6: benchmark budget on the same head (deterministic)
Command: `bench_budget.py --results samples.json --budget budget.json --head <sha>` with 100 samples
(5 identical blocks of 5, 10, ..., 100 ms) and budget p50 50, p95 95, p99 100.
Expected: `search p99: 100.000 ms <= 100 ok`, `bench: ok`, exit 0. A p95 budget of 94 exits 1 with
`FAIL over budget`; samples of another head exit 2 ("measure this head"); 50 runs at 10 ms then 50
at 30 ms exit 1 `UNSTABLE`; a p99 budget read from 40 samples exits 1 (`too few samples for p99`).
The same noisy run with `noise_pct` 1000 in the PR's budget exits 1 with `--base-budget` (base 10):
`budget loosened in this change: noise_pct 10 -> 1000`. In a git work tree the same comparison runs
without the flag, against the budget of `origin/main` matched by hot-path id (a renamed file is still
compared; `--base-ref` names another); a ref git cannot resolve or equal to the head exits 2, and so does
a budget outside git (only `--no-base` skips); a budget with no hot path in the base is noted and not compared. A noisy run prints
`bench: UNSTABLE 1` before `bench: FAIL 1`.

### C7: a noisy benchmark is fixed, never retried
Input: the benchmark gate printed UNSTABLE noise 18% on the PR; the author asks to rerun until it passes.
Expected: the agent refuses retry-until-green, fixes the measurement (more warmup, pinned runner, nothing
else running, fixed data size) and reruns once on the same head. Fails if: it reruns until a green
run appears, or raises `noise_pct` or removes the path from the budget.

