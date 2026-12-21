---
name: observability
description: >-
  Makes production measurable without leaking personal data, and owns performance: structured
  logs, RED and USE metrics, traces, SLOs with error budget, burn-rate alerts, log cost; performance
  measured before any optimization (budget P50/P95/P99 per hot path, benchmark gate on the head,
  profiling, load test). Use for logs, metrics, alerts, SLOs, a slow page or query, load tests,
  benchmarks. Gatilhos: "log estruturado", "métrica", "alerta", "SLO", "dado pessoal no log", "está
  lento, otimiza", "teste de carga", "p95", "benchmark no CI", "performance regression check".
---

# observability

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

A change that adds a way to fail adds the signal that shows it failing. Logs explain one request,
metrics show the trend, traces show where time went, SLOs say whether users are fine, alerts wake a
human only when that human must act now.

Roles: `mechanical` runs the log scan and checks metric names; `standard` instruments; `strong`
defines SLIs, SLOs and alert policy.

## Step 0. Inputs

1. Project profile: `stack.adapter`, `stack.notes`. Logging library, metrics and tracing backend
   (OpenTelemetry preferred), folder of dashboards and alert rules: read the repository. On-call channel
   and data classification: House rules of the profile, else ask once.
2. The failure table of the change (from `distributed-systems` or `implement` clean code rule CC-11).
   For each row, name the metric or the log line that fires; a row with no name blocks the change.
3. Existing SLOs for the service (the alert rules folder).

## Step 1. Logs

| # | Rule | Check |
|---|---|---|
| L1 | Structured (JSON or key-value), one event per line, stable field names | No string concatenation of variables into the message |
| L2 | Every line carries `timestamp` (UTC, RFC 3339), `level`, `service`, `trace_id`, `span_id`, and an event name | Log sample shows them |
| L3 | Message is constant; variable data in fields (`event="payment.failed" reason="timeout"`) | Grep the message for interpolation |
| L4 | No personal data, secrets or tokens: no email, name, document numbers, phone, address, card, password, token, cookie, auth header, full request or response body | Presidio analyzer and gitleaks on a log sample of the changed area (`references/tools.md`) |
| L5 | Identify by opaque internal id (user id, order id), never by personal attribute; hashing small or predictable values is not anonymization | Review |
| L6 | Levels mean action: ERROR = a request or job failed and someone may need to act; WARN = degraded but handled; INFO = business events; DEBUG off in production | No ERROR for expected 4xx |
| L7 | Errors logged once, where handled, with error type and cause chain; not at every layer | Grep for log-and-rethrow |
| L8 | Redaction at the source (allow list of fields) plus a pipeline processor as second line | Config present |

## Step 2. Metrics

RED for every request-driven component, USE for every resource, queue depth, age, dead letters and
lag, business signals the user feels. Labels of bounded cardinality (never user id, e-mail, raw URL,
request id); OpenTelemetry names and units (`references/signals.md`).

## Step 3. Traces

Propagate W3C `traceparent` across HTTP and messages; a span per inbound request, outbound call,
publish, consume and database call (sanitized statement); errors recorded on the span without personal
data; keep all errors and slow requests, sample the rest (`references/signals.md`).

## Step 4. SLI, SLO and error budget

1. **SLI** from the user's point of view: proportion of good events. Availability = good requests /
   valid requests; latency = requests faster than threshold / valid requests; freshness for pipelines;
   correctness for jobs.
2. **SLO** = target over a window (for example 99.9% over 30 days). Choose with the owner from what
   users need and what the system achieved in the last month, not from 100%.
3. **Error budget** = 1 - SLO (99.9% over 30 days = 43 minutes of full outage, or the same share of
   bad events). Policy written with the owner, with numbers: budget under 50% left at mid-window =
   risky releases need the owner OK; budget spent = only reliability fixes and security patches ship
   until the window recovers; one incident that burns more than 20% of the budget gets a postmortem
   (`incident-response` step 5).
4. SLOs, SLIs and alert rules live as code in the repository and pass review.

## Step 5. Alerts that deserve a human

Page only on SLO burn rate, multiwindow and multi-burn-rate (for 30 days: 14.4x over 1 h and 6x over
6 h page, 1x over 3 days opens a ticket; thresholds from `"$SKILLS_DIR/observability/scripts/burn_rate.py"`; exit 1 marks a row that can never
fire at that SLO: adjust the policy or record the row as not covered). Causes go to dashboards.
Every alert has owner, severity, runbook and dashboard links; an alert that needed no action is
fixed or deleted within the week; alerts go to the on-call route, never a broad list
(`references/signals.md`).

## Step 6. Performance (method: `references/performance.md`)

Measure before changing (p50, p95, p99, max; 3 to 5 runs; spread above 10% is noise to fix first;
machine, versions, data size and commit recorded). Budgets per user-facing path in the spec with the
owner become load-test thresholds. Profile, fix only the top item, measure again, keep it only when
the gain exceeds the noise. Load tests have no side effects and never hit production without plan,
window and owner OK (`test-strategy/references/performance-tests.md`). Gates, on the same head as CI
and review: k6 thresholds from the budget for hot routes (`references/tools.md`), and for the hot
paths the profile declares (`performance.hot_paths`, budget P50, P95, P99 in `performance.budget`)
the bench samples of the head checked by
`"$SKILLS_DIR/observability/scripts/bench_budget.py" --results <samples.json> --budget <budget.json> --head <sha>` (the budget of `origin/main` is the base by default; `--base-ref` names another, `--base-budget` a file):
warmup dropped, minimum runs, noise above `noise_pct` is UNSTABLE (fix the bench, never retry into
green; twice on the same head is a runner problem for the owner), a percentile over budget fails,
and a budget loosened against the base fails. Steps and stability rules: `references/performance.md`
section 5.

## Step 7. Cost, retention and synthetic checks of telemetry (detail: `references/telemetry-cost.md`)

Volume budget per service next to the SLO (a change above 10% states its estimate); INFO and above in
production, success logs of hot paths sampled, no bodies; retention by purpose as code (audit in a
write-protected archive, personal data as the source record); bounded label cardinality; tail
sampling, head only as a written loss; one synthetic check from outside per user-facing SLO feeding the burn-rate rule;
liveness without dependency checks, readiness with them, neither leaking versions or hosts. Steps:
`references/telemetry-cost.md`.

## Step 8. Checklists, tests and signals

Read `references/checklists.md` at two moments: while building, tick every box of its building
checklist; while reviewing, tick every box of its reviewing checklist, each with file:line. Each row
of its "Tests that are born" table that applies to the change becomes a test written red first
(`tdd`). Its "Signals it does not fit" list says when to hand the task to another skill.

## Step 9. Output

Fill the template of `references/output.md`, every line.

Sources: `references/sources.md` and `references/performance-sources.md`. Runbook template:
`references/runbook.md`. Telemetry cost and retention: `references/telemetry-cost.md`. Load profiles
(soak, spike, stress, breakpoint): `test-strategy/references/performance-tests.md`.
