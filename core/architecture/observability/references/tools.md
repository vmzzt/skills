# Tools: observability

Performance budgets are enforced by the load tool itself; personal data in logs is found by a
maintained detector. No in-house gate or regex scanner.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Latency and error budgets in a load test | k6 thresholds | v2.4.0 |
| Microbenchmark samples of a hot path | the adapter's bench tool, or hyperfine `--export-json` for a command; `scripts/bench_budget.py` only compares the samples with the budget | hyperfine v1.19 |
| Personal data in a log sample | Microsoft Presidio (analyzer) | current release |
| Secrets in a log sample | gitleaks `dir` | v8.30.1 |
| Logging calls that write sensitive fields | Semgrep with a project rule | 1.188.0 |

## Fast lane (local)

```bash
gitleaks dir ./log-sample --redact
semgrep scan --config .semgrep/logging.yml --error src/     # the project's rule for log calls with user fields
```

A new log field that may carry personal data is slow lane.

## Slow lane (CI gate)

k6 thresholds turn a budget into an exit code:

```javascript
export const options = {
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<300'],
  },
};
```

```bash
k6 run load.js        # exit 99 when a threshold fails; keep k6 the last command of the step
```

For a log sample, run Presidio Analyzer with the built-in recognizers of the regions plus one for each
missing id, and keep the report as evidence. Presidio 2.2.366 has none for Brazil (CPF, CNPJ):

```python
from presidio_analyzer import Pattern, PatternRecognizer
cpf = PatternRecognizer(supported_entity="BR_CPF", supported_language="pt",
    patterns=[Pattern("cpf", r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b", 0.6)])
print(cpf.analyze(open("log-sample/app.log", encoding="utf-8").read(), entities=["BR_CPF"]))
```

Positive control first: a planted fake id must be found. Without it the scan is `not covered`.

## Reading the result

- k6 prints each threshold with a check or cross mark; any crossed threshold fails the run.
- gitleaks: any hit is a secret in logs; fix the logger and rotate the secret.
- Presidio returns entity type, position and score per hit; read hits above the profile's threshold.

## Only a human decides

- The budget numbers (SLO), from the product need, recorded in the profile.
- Which fields count as personal data for the project's jurisdiction.

## Sources (checked 2026-12-09)

- https://grafana.com/docs/k6/latest/using-k6/thresholds/
- https://grafana.com/docs/learning-paths/automate-k6-cicd/handle-exit-code/
- https://microsoft.github.io/presidio/
- https://github.com/gitleaks/gitleaks
