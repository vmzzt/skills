# Telemetry cost, retention and synthetic checks

Read on demand from `observability` step 7. Telemetry is often the second or third largest line of
a cloud bill; it grows silently with traffic and with every new log line.

## Volume estimate (write it in the PR when a change adds more than 10%)

```
log GB/day     = requests/day x log lines per request x bytes per line / 1e9
metric series  = metric names x product of the label value counts
span volume    = requests/s x spans per request x sampled share
```

The price per GB ingested, per GB stored per month and per active series comes from the backend's
official price page with the date (`capacity-and-cost` model, `logs` block). Never estimate a bill
from a remembered price.

## Logs

| Practice | Effect |
|---|---|
| INFO and above in production; DEBUG only by a time-boxed flag | removes the largest stream |
| Sample success lines of hot paths (for example 1 in 100), keep all errors and slow requests | volume falls with traffic, signal kept |
| Health checks and load balancer probes dropped at the agent or routed to a cheap stream | constant noise removed |
| No request or response body, no stack trace for expected 4xx | smaller lines, no personal data |
| Field names short and stable; no repeated static context per line (put it in resource attributes) | fewer bytes per line |

## Retention by purpose

| Stream | Hot (searchable) | Archive | Who decides |
|---|---|---|---|
| Application operations | 7 to 30 days | optional, 90 days | service owner |
| Security and audit (sign-in, admin actions, control plane) | 30 to 90 days | per law and contract, often 1 year or more, write-protected | security owner |
| Access logs of the public entry | 14 to 30 days | 90 days or more for investigations | security owner |
| Logs with personal data | never longer than the source record | same | privacy owner |

Retention lives in configuration as code next to the alert rules; a change of retention is reviewed.

## Metrics and traces

- Each label added to a metric multiplies the series; user id, request id, raw URL or e-mail as a
  label are findings (step 2). Above 1 000 values for one label, write the reason.
- Heavy dashboard queries become recording rules; dashboards nobody opened in 90 days are removed.
- Traces: to keep every error and slow request, send 100% to the collector and sample at the tail (all
  spans of a trace reach the same collector). Head sampling (for example 10%) only when the collector
  cannot take the volume: it drops the same share of the errors, so write that down and count errors by
  metric. Trace retention follows the operations stream.

## Synthetic checks

- One probe per user-facing SLO: the critical journey, read-only, from outside the network, from 2 or
  more locations, every 1 to 5 minutes.
- Probe accounts are test accounts marked as such; the probe never writes real data or spends money.
- A probe failure feeds the SLI and alerts through the burn-rate rule; one failed run does not page.
- The probe checks the content (a known element or field), not only the status code.

## Health endpoints

| Endpoint | Says | Checks | Never |
|---|---|---|---|
| liveness | the process is alive | the process event loop or main thread answers | dependency calls (a database outage would restart every pod) |
| readiness | can serve traffic now | dependencies it cannot work without, warm-up done | expensive queries, versions, host names, secrets in the body |

## Cost, retention and synthetic checks of telemetry (detail: `references/telemetry-cost.md`)

1. **Volume budget per service**: log GB per day, active metric series and spans per second are
   written next to the SLO; the bill line comes from `capacity-and-cost` (`logs` block of its model).
   A change that adds more than 10% of the volume of its service states the estimate in the PR.
2. **Logs**: INFO and above in production; success logs of hot paths sampled (keep 100% of errors and
   of slow requests); one line per event, no request or response body; drop or route health checks.
3. **Retention by purpose**: hot search 7 to 30 days for operations; security and audit logs as the
   profile and the law require, in a cheaper archive tier, write-protected; personal data in logs
   under the same retention as the source record. Retention is configuration as code.
4. **Metrics**: label cardinality bounded (step 2); a new label value set above 1 000 needs a reason;
   recording rules for heavy dashboard queries.
5. **Traces**: tail sampling that keeps errors and slow requests; head sampling only as a written loss of both.
6. **Synthetic checks**: each user-facing SLO has a probe from outside (the public entry, every 1 to
   5 minutes, from 2 or more locations) that runs the critical journey read-only; the probe result
   is an SLI input and alerts through the burn-rate rule, not on one failed run.
7. **Health endpoints**: liveness says the process runs (no dependency checks); readiness says it can
   serve (dependencies it cannot work without); neither leaks versions, hosts or secrets.
