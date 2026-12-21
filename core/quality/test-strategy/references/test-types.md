# Test types: when, how, criterion, anti-patterns

Read on demand from `test-strategy` step 4. Each section ends with what fails review.

## Contract (consumer-driven)

- When: a provider and a consumer live in different repositories or deploy on different days.
- How: each consumer writes the interactions it really uses (request shape, the response fields it
  reads, the states it needs); the provider build replays them against the real provider with
  provider states set up by the provider team. Events: a message pact or a schema compatibility check
  in the registry. Method and rules: `api-contract` step 4.
- Criterion: all consumer versions deployed in the target environment verify green before the
  provider deploys ("can I deploy").
- Fails review: a contract test written by the provider team alone (it proves what the provider
  thinks, not what the consumer reads); matching on every field when the consumer reads three.

## Integration with a real dependency (Testcontainers or compose)

- When: SQL, transactions, isolation levels, locks, unique indexes, migrations, queue semantics
  (redelivery, ordering, dead letter), cache expiry, search engine queries, object storage.
- How: start the real engine in a container from the test (Testcontainers library of the stack, or a
  compose file the suite starts), same major version and the same extensions as production, a schema
  per worker or a database per test class, migrations applied by the real migration tool.
- Pin the image by version (and digest where the profile asks); no `latest`.
- Startup cost: one container per test run, reused across test classes; data isolated per test.
- Criterion: the test fails when the query, constraint or lock is wrong (prove once by breaking it).
- Fails review: an in-memory substitute engine for a rule that depends on the real engine (SQLite for
  a PostgreSQL lock, an in-memory map for a broker redelivery).

## End-to-end (minimal and stable)

- When: one per critical journey per real role. A journey is critical when it moves money, creates
  an account, signs in, or is the reason the product exists.
- How: drive the real build (browser automation, CLI or API client) against an environment with the
  real backing services; third parties stubbed at the network boundary, except one staging smoke.
- Stability proof before merge: the new test runs 20 times in a row, 20 green (`"$SKILLS_DIR/tdd/scripts/flaky.sh" -n 20`).
- Criterion: the journey reaches the observable outcome (record stored, message sent, page state).
- Fails review: e2e that repeats unit rules (each validation message through the browser), shared
  accounts across parallel tests, a test that passes only in a fixed order.

## Differential against an oracle (port, rewrite, stack migration)

- When: code is ported, rewritten or migrated and the old system is still available as the source of truth.
- How: run the old and the new system in lockstep on the same inputs (recorded requests, generated cases,
  real files) and compare the outputs field by field; keep a scoreboard of verified coverage (cases
  compared, cases that differ, behaviors not yet compared); put a drift linter in the gate that fails
  when a behavior of the old system has no compared case. Separate product parity (what users see) from
  internal parity (formats, ordering of internal records): the first must match, the second is not copied.
- Criterion: zero unexplained differences; every accepted difference is listed with its reason and owner.
- Fails review: parity claimed from reading the code; a port tested only on the cases its author thought of;
  the old system retired before the scoreboard is complete.

## Visual regression

- When: a component or screen state changes, or the design system tokens change.
- How: one baseline per state of the state table, per theme and per width the users have; fonts and
  animations frozen; dynamic content (dates, avatars, counters) masked or seeded.
- Criterion: pixel or perceptual diff under the threshold written in the plan (default: 0.1% of
  pixels per snapshot); every accepted diff is reviewed as an image in the pull request.
- Fails review: a whole-page snapshot of data-driven content without masks; baseline updated in the
  same commit that changes the component without an image review.

## Accessibility (automated and manual)

- Automated: axe-core (or the stack binding) in the e2e of each changed screen and state; zero
  violations of impact serious or critical; moderate ones listed with a tracker item.
- Lint of the stack (`jsx-a11y`, `vuejs-accessibility` or equivalent) in the static stage.
- Manual, every changed screen: keyboard only (order, visible focus, no trap, every control reachable),
  a screen reader pass of the main task, zoom to 200% and 400% reflow, reduced motion. Checklist:
  `frontend-craft/references/accessibility.md` (WCAG 2.2 AA).
- Automated tools find a part of the issues only; a screen is never "accessible" on axe alone.

## Chaos and resilience

- When: a new remote dependency, a retry or timeout policy, a failover, a queue consumer, a cache in
  front of a store, autoscaling.
- Experiment card (write before running):
  `Hypothesis: when <fault> on <target>, <steady-state metric> stays within <bound> | Blast radius:
  <scope> | Abort: <metric and threshold> | Rollback: <command> | Owner OK: <who, when>`.
- Faults, from cheap to expensive: dependency latency (add 500 ms, then 5 s), dependency errors
  (503, 429, connection reset), dependency down, DNS failure, one instance killed, a zone lost, disk
  full, clock skew, a slow consumer with a growing queue.
- Run in staging first; production only with the owner OK, a small blast radius, the abort rule
  automated and a human watching.
- Criterion: the steady state (SLI) holds, or degrades exactly as the design says (fallback served,
  circuit open, queue drains after recovery), and the alerts that should fire did fire.
- Each finding becomes a test (`tdd` step 5) or a failure-table row (`distributed-systems`).

## Migration and rollback

- Rules owner: `data-evolution`. The test plan adds the run conditions:
  - run the migration on data created by the previous version (a volume or dump made by version N-1,
    never a clean database);
  - run the backfill twice (idempotency) and measure its time on the production row count;
  - rehearse the rollback (down migration, or restore plus replay) on a copy and measure it;
  - the application of version N-1 still reads and writes after the expand step.

## DR drill

- Restore the latest backup into an isolated copy; verify row counts, a known record and that the
  application reads it; record the time against the recovery time objective and the data age against
  the recovery point objective.
- Region or zone failover where the design claims it: fail over, serve real reads, fail back.
- Backups live where only the restore path reads them: never as a table or a bucket that consumers
  or customers can list.

## Exploratory testing with a charter

Charter (one per risk, 30 to 90 minutes):

```
Explore <target: screen, route, flow>
With <resources: role, data set, tool, device, network profile>
To discover <information: the risk of step 1>
Notes: <what was tried> | Bugs: <ids> | Questions: <for the owner> | Coverage left: <what was not reached>
```

- Heuristics to vary: boundaries, interruptions (back, refresh, two tabs, offline), concurrency
  (double submit, two users on one record), data (empty, huge, special characters, other locale),
  roles (what must not be seen), time (expired session, day change, time zone).
- Each bug follows `client-sim` bug report rules and becomes a test through `tdd` step 5.

## i18n and localization

- No user-facing string in code; keys typed or checked by a test that lists missing keys per locale.
- Pseudo-locale run (accented, 30 to 40% longer, wrapped in markers) on changed screens: no
  truncation, no concatenated sentence, no hardcoded string left.
- Plurals with the locale rules (not `count == 1`), dates, numbers, currency and time zones formatted
  by the locale library; right-to-left layout when a right-to-left locale ships.
- Sorting and search with the locale collation when users sort names.

## Mobile

- Device and OS matrix from the profile (minimum supported OS, the top devices by share of users,
  one small screen, one tablet when supported).
- States: offline and flaky network, background and resume, permission denied and revoked, low
  storage, app update from the previous store version with local data kept.
- Security checks from OWASP MASVS that apply: secure storage (no token in plain preferences), no
  secret in the package, certificate validation, deep link input treated as untrusted, screenshot
  protection for sensitive screens when the profile asks.
- Release: signed build from the pipeline, staged rollout in the store, crash-free sessions read
  before widening the rollout.

## Security tests

Listed in the plan, owned elsewhere: `threat-model` (tests that are born from the threat table),
`api-security-testing` (authorization per role, black-box probe, DAST baseline), `secure-review`
(static analysis and secrets), `supply-chain` (dependency gate).

## Required when and criterion (SKILL step 4)

| Type | Required when | Pass criterion |
|---|---|---|
| Contract (consumer-driven) | a provider changes a route, event or schema used by another repository | every consumer pact verified against the provider build; "can I deploy" green (`api-contract` step 4) |
| Integration with real dependency | query, transaction, lock, index, queue, cache, idempotency storage | runs against the real engine in a container (Testcontainers or compose), same major version as production; no mock of the engine |
| E2E | a critical journey (money, sign-in, the core flow) per real role | at most one e2e per critical journey and role; stable: 20 of 20 green on rerun before merge |
| Visual regression | a changed screen or component state | baseline per state, theme and width; diff threshold written; baseline updated only in a reviewed commit |
| Accessibility | any changed screen | axe-core in the e2e with zero serious or critical violations, plus the manual keyboard and screen reader walk of `frontend-craft` |
| Load and performance | hot path, new endpoint with traffic, capacity change | thresholds from the SLO, compared with a baseline (`references/performance-tests.md`; gate: `observability` step 6) |
| Chaos | new remote dependency, retry, timeout, failover, queue | hypothesis written; fault injected in staging; steady state held or degraded as designed; abort rule set |
| Migration and rollback | schema or data migration | migration on data created by the previous version; rollback rehearsed on a copy; time measured (`data-evolution` steps 4 and 6) |
| DR drill | store, region or backup policy changes; once per quarter otherwise | restore or failover done, data verified, time against the recovery objectives |
| Exploratory | new feature, risky change, before a release | a charter per risk, time-boxed, notes and bugs recorded |
| i18n | strings, formats, a new locale | no hardcoded string, keys complete per locale, pseudo-locale pass, plural and date and number formats per locale |
| Mobile | a native or hybrid app changes | the device and OS matrix of the profile, offline and permission states, the MASVS checks that apply |
| Security | a route, auth, upload, external input | `api-security-testing` and `threat-model` tests; this plan only lists them |

## Stages (SKILL step 8)

| Stage | Types | Budget |
|---|---|---|
| Local, while coding | unit and integration of the touched area | seconds to 2 minutes |
| Pull request | static, unit, integration, contract verification, e2e smoke, axe on changed screens, visual of changed states | the profile budget (default 10 minutes) |
| Merge to trunk or nightly | full e2e, full visual, load against baseline, quarantine job | 60 minutes |
| Staging before release | soak, spike, chaos experiments, migration rehearsal, exploratory charters | per plan |
| Scheduled | DR drill, restore test, soak of the release candidate | quarterly or per profile |

## E2E stability rules (each one is checked in review)

1. Selectors by role, label or a test id; never by CSS position or generated class.
2. No fixed sleep; wait for a condition (element state, network idle of one request, an event).
3. Each test creates its own data through the API with a unique prefix and removes it at the end;
   no test depends on the order or the leftovers of another.
4. Retries in the runner are off in the gate; a trace, screenshot and video are kept on failure.
5. Third-party services out of the test (stub at the network boundary), except the one smoke that
   proves the real integration in staging.

## Shape: pyramid or trophy, decided per component

| Component mostly | Shape | Weight |
|---|---|---|
| Domain logic, calculation, parsing | Pyramid | many unit, some integration, few e2e |
| Glue: routes, persistence, queues, UI that composes services | Trophy | static and types, some unit, most integration, few e2e |
| Contract between teams or repositories | Contract first | consumer-driven contract on both sides, one e2e smoke |
| Infrastructure | Plan and policy | policy as code, plan review, a smoke after apply |

- The shape is a consequence of where defects live in that component, not a ratio to hit. Read the
  last 20 defects of the area when they exist: the layer that would have caught each one wins weight.
- Suite time budget per stage (profile values win): pull request stage at most 10 minutes; merge or
  nightly stage for slow types (load, soak, chaos, full visual). A test that breaks the budget moves
  to a later stage with a written reason; it is never deleted silently.
