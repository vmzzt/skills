# Cost optimization: what to do, in which order, with which proof

Read on demand from `capacity-and-cost` step 6. Order: remove waste, then fit, then commit. Each
action records the bill line before and after in the same unit.

## 1. Waste (no risk, do first)

| Item | How to find | Action |
|---|---|---|
| Unattached disks and old snapshots | provider inventory export, filter by attachment and age | snapshot policy with retention; delete with the owner OK |
| Idle load balancers, IPs, NAT gateways | zero requests or bytes in 14 days | delete with the owner OK |
| Empty or forgotten environments | no deploy and no traffic in 30 days | schedule off, then delete |
| Over-retained logs and metrics | retention above the profile need | shorter hot tier, archive tier for audit |
| Debug logs in production | log volume per level | level INFO in production (`observability` L6) |

## 2. Rightsizing

- Read p95 CPU and memory per instance over at least 14 days, including the busiest day.
- Suggested count = ceil(current x max(CPU p95 / CPU target, memory p95 / memory target)) + redundancy,
  never below the production minimum nor below Step 2 at the design load (the observed load has no growth
  in it, and the memory base does not shrink with the count). Change one step at a time; watch the SLO for a week before the next step.
- Change the instance family only with a load test at the design rate on the new family.
- Autoscaling with a minimum that covers the baseline and a maximum that the budget allows; scale on
  the saturation signal (CPU, queue age, concurrency), not on time alone.

## 3. Scheduling

- Development and test environments off at night and on weekends (about 220 of 730 hours).
- Ephemeral preview environments with a time to live; a forgotten preview is waste.

## 4. Commitments and reservations

- Commit only the baseline: the minimum running capacity of the last 3 months, not the average.
- Compare total cost over the term (committed price x hours x committed units) with on-demand; a
  commitment that needs the service to grow to pay off is a bet, named as such to the owner.
- Prefer flexible commitments (family or spend based) when the architecture may change in the term.

## 5. Spot and preemptible capacity

- For interruptible work only: CI runners, batch, stateless workers with a drain handler and
  checkpoints, a queue consumer that redelivers.
- Mix instance types and zones; keep an on-demand floor for the minimum service.
- Prove the interruption: a chaos test that reclaims an instance (`test-strategy` chaos card).

## 6. Data transfer (egress)

- Internet egress is billed per GB: compress responses, cache at the edge, serve static assets from
  a CDN, paginate large responses.
- Cross-zone and cross-region traffic is billed too: keep chatty services and their stores in the
  same zone where availability allows; replicate across regions only what the recovery objective needs.
- Calls to managed services through a gateway that bills per GB: use a private endpoint.

## 7. Telemetry

- Logs: sample success logs, keep all errors; structured fields instead of large messages; no
  request or response bodies; shorter retention for high-volume streams (`observability` step 7).
- Metrics: bounded label cardinality (a user id as a label multiplies the series and the bill).
- Traces: tail-based sampling that keeps errors and slow requests.

## Proof

```
Action: <what> | Line: <bill line> | Before: <value, period> | After: <value, period> | Saving/month: <v>
SLO after: <unchanged or the change, with the dashboard>
```

## Optimize (detail: `references/optimization.md`)

1. **Rightsize first**: observed p95 CPU and memory against the target (`observed` block of the
   YAML); idle resources (unattached disks, idle load balancers, old snapshots, empty environments)
   listed monthly and removed with the owner OK.
2. **Schedule**: non-production off outside working hours when nobody needs it.
3. **Commit** only the steady baseline (the minimum instances of the last 3 months), never the peak;
   compare the committed price with on-demand in the model (`commitment` block); state the term.
4. **Spot or preemptible** only for interruptible work (batch, CI, stateless workers with a drain
   handler and a checkpoint); never for the only instance of a stateful service.
5. **Egress**: keep traffic in the same zone and region; cache at the edge; compress; private
   endpoints instead of the public path through a gateway that bills per GB.
6. **Logs**: drop debug in production, sample success logs, shorter hot retention, archive tier for
   audit retention, no full bodies (`observability` step 7).
7. Every optimization row states three numbers in the same unit: monthly cost now, monthly cost after,
   saving (for a schedule: hours on per month, for example 220 of 730). Measure it after on the bill line.

## Tags and allocation

- Every resource carries the profile tag keys (minimum: owner, environment, cost center, product);
  enforced by policy as code (`infrastructure-as-code` step 5), not by a wiki page.
- Shared costs (cluster, network, observability, support plan) are split by a written key (requests,
  CPU hours, tenants) and the key is reviewed every quarter.
- Untagged spend is reported as its own line; above 5% of the bill it is a finding for the owner.
- Showback per team or product monthly; chargeback only when the profile says so.
