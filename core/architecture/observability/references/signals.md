# Signals

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Traces

- Propagate W3C `traceparent` and `tracestate` across HTTP and messages (inject in the message
  headers; extract in the consumer).
- Span per inbound request, outbound call, queue publish and consume, database call (statement
  sanitized: no literal values).
- Record errors on the span with status and exception type; no personal data in attributes.
- Sampling: keep all errors and slow requests (tail-based; head sampling drops errors too: `references/telemetry-cost.md`), sample the rest.

## Metrics

- **RED** for every request-driven component: Rate, Errors, Duration (histogram, not average).
- **USE** for every resource (pool, queue, CPU, memory, disk): Utilization, Saturation, Errors.
- Queues: depth, age of oldest message, dead letter count, consumer lag.
- Business signals for the change (orders created, payments confirmed) when that is how users feel it.
- Labels have bounded cardinality: never user id, email, raw URL, request id as a label. Route
  template, status class, method, outcome are fine.
- Names and units follow the backend convention (OpenTelemetry semantic conventions when available);
  unit in the name or metadata (`_seconds`, `_bytes`).

## Alerts that deserve a human

- Page only on symptoms that hurt users now and need action now: SLO burn rate.
- **Multiwindow, multi-burn-rate**: page when both a long and a short window burn fast (for a 30-day
  window: 14.4x over 1 h with 5 min check, 6x over 6 h with 30 min check); ticket for slow burn (1x
  over 3 days with 6 h check). Compute thresholds with `"$SKILLS_DIR/observability/scripts/burn_rate.py"`.
- Causes (CPU high, one pod restarted) go to dashboards or tickets, not pages.
- Every alert has: owner, severity, a runbook link (what it means, how to confirm, first actions,
  how to escalate), and a dashboard link. No runbook, no alert.
- An alert that fired and needed no action is fixed or deleted within the week. Count alerts per
  on-call shift; noise is a bug.
- Alerts never go to a broad mailing list or an all-team channel by default; they go to the on-call
  route of the owner.
