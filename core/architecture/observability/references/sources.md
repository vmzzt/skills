# Sources: observability

- Betsy Beyer, Chris Jones, Jennifer Petoff, Niall Richard Murphy (eds.), *Site Reliability
  Engineering*, O'Reilly, 2016. Ch. 4 "Service Level Objectives", ch. 6 "Monitoring Distributed
  Systems" (four golden signals, symptoms versus causes, pages must be actionable).
  https://sre.google/sre-book/monitoring-distributed-systems/
- Betsy Beyer et al. (eds.), *The Site Reliability Workbook*, O'Reilly, 2018. Ch. 2 "Implementing
  SLOs", ch. 5 "Alerting on SLOs" (multiwindow, multi-burn-rate alerts).
  https://sre.google/workbook/alerting-on-slos/
- W3C Recommendation, "Trace Context", 2021. https://www.w3.org/TR/trace-context/ . `traceparent`,
  `tracestate`.
- OpenTelemetry specification and semantic conventions. https://opentelemetry.io/docs/specs/ ,
  https://opentelemetry.io/docs/specs/semconv/ . Logs data model, metric naming, span attributes.
- OpenTelemetry, "Handling sensitive data". https://opentelemetry.io/docs/security/handling-sensitive-data/ .
  Do not collect what may be sensitive; hashing small input spaces is not anonymization; collector
  redaction processors.
- OWASP Logging Cheat Sheet. https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html .
  What never to log (session ids, tokens, passwords, personal data), log injection.
- Benjamin H. Sigelman et al., "Dapper, a Large-Scale Distributed Systems Tracing Infrastructure",
  Google Technical Report dapper-2010-1, 2010. Trace and span model, sampling.
- Brendan Gregg, "The USE Method". https://www.brendangregg.com/usemethod.html . Utilization,
  saturation, errors per resource.
- Brazil, Lei 13.709/2018 (LGPD), art. 6 (necessity) and art. 46 (security); EU GDPR art. 5(1)(c)
  (data minimisation). Logs are processing of personal data.
- Charity Majors, Liz Fong-Jones, George Miranda, *Observability Engineering*, O'Reilly, 2022.
  Structured events with high-cardinality fields in events (not in metric labels).

Field lessons, kept as principles: a new failure path needs log plus metric or alert, not log
only; status lists show only what is open and actionable (noise is a defect).
