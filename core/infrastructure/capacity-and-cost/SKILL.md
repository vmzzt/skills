---
name: capacity-and-cost
description: >-
  Sizes a service and prices it before it runs (FinOps): expected load, peak, growth and margin turned
  into CPU, memory, IOPS and network; monthly cost per environment; unit cost per request, user and
  tenant; cost allocation by tags; budget and alert; rightsizing, commitments, spot, egress and log
  cost; Infracost prices the IaC, every other price carries source and date. Use when sizing or estimating cost. Gatilhos "quanto custa", "dimensiona o servidor",
  "custo por cliente", "orçamento da nuvem", "FinOps", "capacity planning", "cloud cost".
---

# capacity-and-cost

A capacity number without the load behind it is a guess; a cost number without the price source and
date is a guess with a currency sign. This skill writes both as a reproducible model: one model
file in the repository with every input and its source, and Infracost on the IaC
(`references/tools.md`), so anyone gets the same tables.

Agnostic of provider. The provider adapter (`../_adapters/cloud/<provider>.md`) says where its usage
and billing exports live; this skill never names a price from memory.

Roles: `mechanical` runs Infracost and reads billing exports; `standard` fills the model from
measured inputs; `strong` picks targets, margins and the commitment decision and reviews the model.
`observability` owns the performance measurement that feeds the model; `cloud-security` step 8 owns
tag and budget guardrails as policy; `infrastructure-as-code` applies the result.

## Step 0. Inputs

1. Project profile: `cloud.provider`, `cloud.accounts`, `cloud.budget` (monthly value, currency and owner
   per environment). Tag keys (default: owner, environment, cost center, product) and the unit the
   business sells (request, user, tenant, order, GB processed): House rules of the profile. A value
   missing in both: ask once and propose it for the profile.
2. Measured load: peak hour rate and monthly average from access logs or metrics, CPU time and
   memory per request from a profile or a load test (`observability` step 6), payload sizes.
3. Prices: the provider's official price page or calculator export, read today, per region.
4. Current bill and usage export when the service already runs (last 3 months).

## Step 1. Load model: every number with its source

Every input enters the model file with its source: peak rate from the busiest hour of the last 30
days (never the average), growth from the owner plan, CPU time from profiling at target concurrency,
p95 latency at target load, memory from a soak test, response size as the mean over the traffic
(bytes sent / requests from logs, never the p50: a few large responses drive egress)
(`references/model-input.md`).
Design load = peak x (1 + growth).

## Step 2. Sizing (formulas written in the model file)

- CPU cores = design rate x CPU seconds per request / target CPU utilization (default 0.6, leaves
  room for spikes and garbage collection).
- In-flight requests = design rate x latency (Little's law). Instances by memory = in-flight x memory per
  request / (instance memory x target memory utilization - base per instance), target default 0.75; the
  base repeats on every instance. A divisor of zero or less: the instance type is too small.
- Instances = max(by CPU, by memory, minimum) + redundancy (default N+1: lose one, still serve the
  design load). Production minimum 2, spread across zones.
- Network per instance under 70% of the instance bandwidth; IOPS needed under 80% of provisioned.
- A limit passed (memory, network, IOPS) is a finding: change the instance type or the design, not
  the margin.
- The model is checked once against reality: a load test at the design rate (`test-strategy`
  breakpoint profile) confirms the instance count within 20%; else fix the inputs.

## Step 3. Monthly cost per environment and unit cost

IaC-backed resources: `infracost breakdown` and, on a change, `infracost diff`. Anything else: a
line in the model file with its price, `source` and `as_of`.

- Lines per environment: compute, storage and IOPS, fixed managed services, egress, logs (ingest
  plus retained volume). Non-production environments: a share of production or a minimum, with
  their real hours (development off nights and weekends: about 220 of 730 hours).
- Unit cost = production cost / units: per million requests, per user, per tenant. The unit the
  business sells is the one that goes to the owner; a unit cost that grows with scale is a finding
  for `software-architecture`.
- Input shape and every field: `references/model-input.md`; full example: `references/example.yaml`.
- A price without `source` or `as_of` is not used; a price older than 90 days (or the profile limit)
  is a finding; prices are never guessed.

## Step 4. Tags and allocation

Every resource carries the profile tag keys, enforced by policy as code; shared costs split by a
written key reviewed each quarter; untagged spend above 5% of the bill is a finding; showback monthly
(`references/optimization.md`).

## Step 5. Budget and alert

- One budget per account or project and environment, owned by the role in `cloud.budget`.
- Alerts at 50%, 80% and 100% of the forecast (not only the actual), routed to the owner, not to an
  all-team channel; an anomaly alert (daily spend above the trailing average by a written factor).
- A forecast above the budget is a finding: the plan changes, or the owner raises the budget in
  writing before the change ships.
- A change that adds a resource class, a region or a new data flow states its monthly estimate and
  the delta in the PR, from this model.

## Step 6. Optimize (detail: `references/optimization.md`)

In this order: rightsize from observed p95 and remove idle resources with the owner OK; schedule
non-production off hours; commit only the steady baseline; spot only for interruptible work; keep
egress in zone and region; cut log volume (`observability` step 7). Every row states cost now, cost
after and saving in the same unit, then is proven by the bill line before and after, in the same
unit. A budget changes only with the written OK of its owner. Detail: `references/optimization.md`.

## Step 7. Review checklist

- [ ] Every load input has a source; design load includes growth; redundancy stated.
- [ ] Every price has `source` and `as_of` from the official page or Infracost; no stale price.
- [ ] Sizing findings handled, not hidden by raising the target utilization.
- [ ] Unit cost in the unit the business sells; trend against last month when it runs.
- [ ] Tags enforced by policy; budget with owner and alerts on forecast.
- [ ] Non-production hours and share written; commitments cover only the baseline.

## Step 8. Output

Fill the template of `references/output.md`, every line.

Sources: `references/sources.md`.
