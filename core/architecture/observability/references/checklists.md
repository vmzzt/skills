# Checklists, tests and signals

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Checklist while building

- [ ] Each row of the failure table has a log event (structured) and a metric or span status that counts it.
- [ ] New route, job or consumer: RED metrics and a span; queue: depth, age, dead letter.
- [ ] Trace context propagated through every new hop (HTTP and message headers).
- [ ] Presidio analyzer and gitleaks clean on test logs of the changed area, with the recognizers of
  the users' regions and the house ids (`references/tools.md`).
- [ ] Label cardinality bounded (no ids or raw paths as labels).
- [ ] New user-facing capability: SLI defined or mapped to an existing SLO.
- [ ] New alert: burn-rate based or justified, with runbook and owner, as code.
- [ ] Performance requirement or hot path: budget written, before and after measured, k6 thresholds green.
- [ ] Telemetry volume estimate written when the change adds more than 10%; retention as code; synthetic probe for a new user-facing SLO.

## Checklist while reviewing

- [ ] Grep the diff for log calls: L1 to L7 hold; no personal data or secret fields; no body dumps.
- [ ] Catch blocks that log: logged once, with cause, at the right level.
- [ ] New metrics: names, units, labels bounded.
- [ ] New alerts: symptom based, runbook present, routed to the owner, thresholds computed.
- [ ] A new failure path without any signal is a finding.
- [ ] New logs on a hot path: sampled or justified; no body dump; retention matches the data class.
- [ ] Performance claim: numbers with environment and spread; k6 threshold output read.

## Signals it does not fit

- Pure refactor with no new failure path and no new I/O: existing signals cover it; say so.
- Local CLI or build tool: plain readable output is enough; no SLO.
- Spike or prototype not deployed.

## Tests that are born

| Change | Test |
|---|---|
| New error path | Test asserts the structured log event (name, fields) and the metric increment |
| Logging of an entity with personal data | Test asserts the log line does not contain the personal fields (log captured, scanned) |
| Trace propagation through a queue | Test: produce with a trace id, consume, assert same trace id on consumer span |
| Alert rules as code | Rule unit test (backend rule test tool) with synthetic series: fires on fast burn, silent on normal |
| SLO definition | Query returns a value on staging data; dashboard renders |
