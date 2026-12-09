# Performance and load tests: profiles, criteria, tools

Read on demand from `test-strategy` step 4. Measurement method, budgets and the regression gate
belong to `observability` step 6 (`observability/references/performance.md`); this file says which
load profile answers which risk and how to write the pass criterion.

## Pass criterion comes from the SLO

- Each threshold names the SLI it protects: "p95 of `POST /orders` under 300 ms and error rate under
  0.1% at 120 requests per second". No SLO yet: agree a budget with the owner first (`observability`
  step 4); a load test without a criterion is a demo, not a test.
- Compare with a baseline of the previous version on the same environment, data volume and load
  shape: k6 thresholds set from the baseline with a 10% tolerance (`observability/references/tools.md`).
- Record with every number: commit, environment, instance sizes, data volume, load profile, tool
  version, run date.

## Profiles

| Profile | Shape | Answers | Typical length |
|---|---|---|---|
| Smoke | 1 to 5 virtual users | does the script work, is the baseline sane | 1 minute |
| Average load | the expected traffic of a normal peak hour | do we meet the SLO on a normal day | 15 to 30 minutes |
| Stress | ramp above the expected peak (150%, 200%) | where it degrades first, does it degrade gracefully | 15 to 30 minutes |
| Spike | jump from normal to 5x to 10x in seconds, then back | autoscaling lag, queue absorption, recovery time | 10 to 20 minutes |
| Soak | average load held for hours | memory leaks, connection pool exhaustion, disk growth, slow drift | 2 to 12 hours |
| Breakpoint | ramp until the error rate or latency breaks the SLO | the real capacity, for `capacity-and-cost` | until break |

Soak reading: plot memory, open connections, file handles, queue age and p95 per 10 minutes; a
positive slope that does not flatten is a leak even when every request passed.

Spike reading: time from the spike to the SLO being met again, and errors during the scale-out; the
autoscaling policy (step size, cooldown, warm pool) is part of the result.

## Model and data

- Open model (arrival rate, requests per second) for user-facing services: users do not wait for the
  server before arriving. Closed model (fixed virtual users) only for a fixed worker pool.
- Think time and the mix of routes from real traffic shares (access log percentages), not a single
  route hammered.
- Data volume at production scale, synthetic, with a unique prefix and a cleanup step; caches warmed
  as in production or measured cold on purpose (say which).
- No side effects: payments, e-mail, SMS and webhooks point to stubs; never against production
  without a plan, a window and the owner OK.

## Tools (examples, pick the one the repository already uses)

k6 thresholds as the criterion (the run exits non-zero when a threshold fails):

```javascript
export const options = {
  scenarios: {
    peak: { executor: "constant-arrival-rate", rate: 120, timeUnit: "1s", duration: "15m",
            preAllocatedVUs: 200 },
  },
  thresholds: {
    "http_req_duration{route:create_order}": ["p(95)<300"],
    "http_req_failed": ["rate<0.001"],
  },
};
```

Locust: set the user class and the load shape in code; fail the run in a `quitting` event listener
when the p95 or the failure ratio passes the criterion, so CI reads the exit code.

Other tools (Gatling, JMeter, vegeta, wrk2) are fine when the criterion is in code and the run
exits non-zero on failure.

## Fails review

- An average instead of percentiles; one run instead of 3 to 5; spread above 10% ignored.
- Load generator on the same machine as the system under test, or saturated itself (check its CPU).
- A threshold changed in the same commit that makes it pass.
- Coordinated omission: a closed-model tool that waits for slow responses and under-reports latency;
  use an arrival-rate executor.
