# Performance budgets and measurement

Method loaded on demand by `observability` (step 6).

No optimization without a number before and a number after, measured the same way. Most code is not
on the hot path; the profile says which is. A budget turns "fast enough" into a test that fails.

Roles: `mechanical` runs benchmarks, load tests and the gate comparison; `standard` writes benchmark
and load scripts; `strong` reads profiles, decides the fix and the budget.

## 0. Inputs

1. Project profile: `performance.hot_paths`, `performance.bench_cmd`, `performance.budget`,
   `environments.staging` (load tests: isolated, never production unless the owner approves a plan).
2. The user-facing symptom, in one sentence with numbers ("checkout p95 is 2.8 s on mobile; target
   1 s"). A report from a screenshot or a user: reproduce exactly that path and that state.
3. Existing budget and baseline (`perf/baseline.json`).

## 1. Measure before (no exceptions)

1. Define the metric: latency percentiles (p50, p95, p99, max) not averages; throughput at a stated
   error rate; memory peak and steady; startup time; bundle size; frame time for UI.
2. Reproduce the workload: same data volume shape, same concurrency, warm-up excluded, enough
   iterations for stable percentiles (report the number of samples).
3. Record environment: machine, CPU count, versions, data size, commit. A number without its
   environment is not comparable.
4. Repeat 3 to 5 times; report median and spread. Spread above 10% means the measurement is noisy:
   fix the noise (isolate, pin CPU frequency, close other load) before trusting a difference.
5. Check machine load before heavy runs (the profile load check); a loaded machine invalidates runs.

## 2. Budget

Write the budget in the spec with the owner, per user-facing path:

| Path | Metric | Budget | Source of the number |
|---|---|---|---|
| `GET /orders` | p95 latency at 50 req/s | 300 ms | SLO, user need |
| Home page | Largest Contentful Paint at p75 field data | 2.5 s | Web vitals threshold |
| Worker | items/s at p99 below 2 s each | 200 | queue inflow peak x 2 |
| App | Cold start | 1.5 s | product goal |

Budgets become thresholds in the load test and the gate (step 5). Changing a budget needs the owner.

## 3. Profile, then fix

1. Profile the reproduced workload with the adapter profiler (CPU sampling, allocation, I/O wait,
   flame graph). For services: a trace of a slow request first (where did time go: DB, network,
   CPU, lock wait).
2. Use the USE method on resources (utilization, saturation, errors) to see if the limit is a
   resource rather than code.
3. Fix the top item only. Typical causes, in order of frequency: N+1 queries, missing index, chatty
   network calls in a loop, unbounded result sets, serialization of large payloads, lock contention,
   synchronous I/O on the request path, allocation in tight loops, missing cache with clear
   invalidation.
4. Measure after with the same procedure. Keep the change only if the difference exceeds the noise.
5. Each optimization that adds complexity (cache, denormalization, concurrency) gets a comment with
   the measured gain and, if irreversible, a decision record.

## 4. Load tests without side effects

- Isolated environment or dry-run mode: no real emails, payments, notifications, third-party calls
  (stubs or sandboxes). Unique test data prefix and cleanup at the end.
- Open model (constant arrival rate) for services facing users, to avoid coordinated omission;
  closed model only for capacity of a fixed worker pool. State which one.
- Ramp up, hold, ramp down; record percentiles, error rate, saturation of each resource.
- Thresholds in the tool config equal to the budget; the run fails when a threshold fails.
- Never against production without a written plan, a time window and the owner's OK.

## 5. Regression gate

Two gates, both on the head the PR is judged on (the same head as CI and review):

- **Benchmark gate of hot paths** (every PR that touches a declared hot path). The profile declares
  `performance.hot_paths` and the budget file (`performance.budget`, JSON: unit, warmup, min_runs,
  noise_pct, and per path `p50`, `p95`, `p99`). `performance.bench_cmd` (empty: the adapter's bench tool,
  or `hyperfine` for a command) runs on the head and writes the samples with the head sha; then
  `"$SKILLS_DIR/observability/scripts/bench_budget.py" --results <samples.json> --budget <budget.json> --head <sha>`
  (the budget lives in the repository, so the PR under gate could loosen it: the script reads the
  budget of `origin/main` with git by default (matched by hot-path id, so a renamed file is still compared; outside git or with `--base-ref` equal to the head is exit 2, `--no-base` only for a first budget, never in CI), `--base-ref <ref>` names another base, `--base-budget
  <file>` a file; CI fetches the base first, a missing base is exit 2, never a skip). `bench: ok` is the only pass.
- **Load gate of hot routes**: a short k6 scenario whose thresholds equal the budget, in CI on a
  stable runner or nightly when too slow for every PR (the profile decides).
- **Regression against the baseline**: results saved as JSON; each metric is compared with the
  recorded baseline (`perf/baseline.json`) with a 10% tolerance (lower is
  better for latency and memory, higher for throughput); a regression beyond the tolerance or beyond
  the absolute budget fails. The baseline changes only on purpose, in a reviewed commit, with the
  reason (accepted regression or new hardware).

Keeping the measure stable (a gate that flips on noise gets ignored):

| Lever | Rule |
|---|---|
| Warmup | drop the first runs (JIT, caches, lazy loading); 5 by default, more for a JIT runtime |
| Runs | at least 30 kept samples; 20 to read a P95 and 100 to read a P99 (fewer cannot show the tail) |
| Noise | samples split in 5 consecutive blocks; spread of the block medians above `noise_pct` (default 10) is UNSTABLE, never a pass and never a retry until green: fix the bench. UNSTABLE twice on the same head after the fix is a runner problem: stop and give the owner the numbers (another runner class, a dedicated machine), never merge on it. The script prints `bench: UNSTABLE <k>` before `bench: FAIL <n>` (exit 1): that line is the signal to escalate, not to rerun |
| Machine | the same runner class for base and head, nothing else running, CPU governor fixed, no turbo when the runner allows it; record machine, runtime and data size in the results `env` |
| Data | fixed input of the size the budget states, seeded; no network in a microbenchmark |
| Units | one unit per file (`ns`, `us`, `ms`, `s`); the script converts results to the budget unit |

- A budget is set with the owner from a measurement of the base (P50, P95, P99 plus a margin the owner
  accepts), never from a wish. Loosening a budget is its own change with the reason and the owner OK,
  like a quality baseline (`quality-gate` Step 4).
- A FAIL is fixed in code (profile, fix the top item, measure again: section 3) or the budget change
  goes through the owner; never by dropping a path from the budget or raising `noise_pct` to pass.
- Frontend: bundle size budget per entry and web vitals lab budget in CI; field data reviewed weekly.

## 6. Checklist while building

- [ ] Symptom written with numbers and reproduced before any change.
- [ ] Budget for the touched path exists or was agreed in the spec.
- [ ] Profile attached; fix targets the top item.
- [ ] Before and after measured with the same procedure, runs repeated, noise reported.
- [ ] Load test isolated, without external side effects, thresholds = budget.
- [ ] Baseline and gate comparison updated when the path is covered.

## 7. Checklist while reviewing

- [ ] Claims of "faster" carry before and after numbers, sample count and environment.
- [ ] New queries in loops (N+1), unbounded queries, missing pagination: findings.
- [ ] New cache: invalidation rule, size bound, TTL and a test for staleness.
- [ ] k6 threshold output read; any regression has an owner-approved reason or blocks.
- [ ] Optimization did not change behavior (tests green, same output).

## 8. Signals it does not fit

- No user-facing or cost symptom and the path is not hot: do not optimize; write clear code.
- A one-off script run by hand.
- The bottleneck is a third party you cannot change: then timeouts, caching or async (see
  `distributed-systems`), not micro-optimization.

## 9. Tests that are born

| Change | Test |
|---|---|
| Performance fix | Benchmark or load scenario reproducing the symptom, with threshold = budget; fails on the old code |
| N+1 fix | Test asserting query count for the operation (constant, not proportional to N) |
| New cache | Test of hit, miss, invalidation and bound |
| Hot route added | Load scenario in the suite with budget thresholds |
| Frontend page | Bundle size budget and lab web vitals in CI |

## 10. Output

```
Symptom: <path, metric, value, environment>
Budget: <metric <= value> | Before: p50/p95/p99 = a/b/c (n=..., spread ...%) | After: ...
Profile: <top item> | Fix: <what> | Gate: k6 thresholds -> OK (or regression accepted: reason)
```

Sources: `references/performance-sources.md`.

## Performance (method: `references/performance.md`)

1. Measure before changing: percentiles (p50, p95, p99, max), never averages; same data shape and
   concurrency; warm-up excluded; 3 to 5 runs, median and spread. Spread above 10% is noise: fix it
   first. Record machine, versions, data size and commit with every number.
2. Budget per user-facing path in the spec, with the owner (metric, value, source of the number).
   Budgets become thresholds in the load test and the gate; changing one needs the owner.
3. Profile the reproduced workload (a trace of a slow request first, USE on resources), fix only the
   top item, measure again; keep the change only if the gain exceeds the noise. Added complexity
   (cache, denormalization, concurrency) carries a comment with the measured gain.
4. Load tests without side effects: isolated environment or stubs, unique data prefix and cleanup,
   open model for user-facing services; never against production without plan, window and owner OK.
   The profile (average, stress, spike, soak, breakpoint) follows the risk the test answers
   (`test-strategy/references/performance-tests.md`); the pass criterion comes from the SLO.
5. Gate: k6 thresholds equal the budget; the comparison with the baseline (10% tolerance) is a second
   check (section 5);
   the baseline changes only in a reviewed commit with the reason.
