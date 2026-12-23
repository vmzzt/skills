# Layers: what each one proves and what it cannot

Rule of thumb: a test lives in the lowest layer that can make the rule fail. Going up a layer costs
time and determinism; going down below the rule produces a test that passes while the bug ships.

## Unit

Proves: pure logic, branching, validation of a data object, a guard or resolver in isolation.
Cannot prove: database semantics, concurrency, framework wiring (pipes, middleware, interceptors),
serialization across a process boundary.

Test doubles:

| Double | Use for | Never for |
|---|---|---|
| Fake (in-memory implementation) | repository when the rule lives in the service | rules that depend on the real engine (unique index, transaction) |
| Mock | external boundary: HTTP client, queue publisher, payment provider, clock | internal collaborators of the same module |
| Spy | "called exactly N times" (publish once, charge once) | replacing an assertion on observable output |
| Stub | fixed answers from a dependency | hiding a branch the test should exercise |

A fake or mock of an external library has its own rule: see "Doubles of an external library" below.

## Doubles of an external library

A complete test structure does not predict runtime. A model can invent a method of a library, mock
the invention, and the test passes green against code that fails on the first real call.

- Every fake or mock of an external library (SDK, client, framework API) has each signature it
  imitates (name, arguments, return, errors) checked against the source of the **installed version**,
  not against memory, a blog or the model's guess. Cite the file and line, or the pinned docs page,
  next to the double.
- Add one contract test that runs the same assertions against the fake and, when the environment
  allows, against the real library or its recorded response. A fake with no such test is an unchecked
  claim.
- A method that appears in the test and not in the installed source is an invented method: fix the
  call, not the double.
- No source reachable (closed service, no sandbox): mark the double as unverified in the test name
  and list it in the report as "not covered".

## Integration

Proves: queries, indexes, uniqueness, compare-and-set updates, locks, transactions, migrations
applied on top of data created by the previous version.
Setup: the same engine as production (in-memory or container build of the real engine), never a
generic mock. Reset state per test; never share a database between two suites running at once.

## Contract

Proves: two sides agree on a payload. One fixture file is read by producer tests and consumer tests.
Add a hash of the canonical envelope so a silent change on one side breaks the other side's build.
Version the envelope; a breaking change raises the version and keeps the old reader until rollout ends.

## End-to-end (service)

Proves: route, authentication, authorization, validation pipe, audit interceptor, emitted event,
status codes. Use the project's own e2e config (profile lists it). One case per real role. A route that
changes state checks the audit trail too.

Resource limits: each e2e worker may start its own database; cap workers by free memory, read the
profile for the cap, and do not run two heavy suites at the same time on the same machine.

## End-to-end (UI) and visual regression

Testing trophy for clients: static and types, unit, integration (component with real DOM, most of the
weight), e2e (browser automation), visual regression on the states the design defines.

- Do not test implementation details (internal state, class names that are not part of the contract).
- Test state TRANSITIONS of the same component (switch item, switch mode), not only each state mounted
  from scratch: frameworks reuse elements and some attributes are fixed at first load.
- Sensitive data: add a sentinel test that proves the value never reaches the DOM, logs or network.
- The versioned regression is the e2e spec, not an ad-hoc exploration script.

## Locked-count invariants

Some rules are about the whole system: every mutating route is audited, every env var is validated,
every UI string has a translation key. Keep a spec that counts and locks the number. A change that adds
an item raises the count in the same change; lowering it is a Critical review finding.

## Load

Only when the change touches a hot route, batch or queue and the repo has a load tool. Run against an
isolated environment or dry-run mode, never against a shared environment with real side effects.
Record the baseline before the change and compare after.

## Legacy without tests

Before changing a large unguarded module: write characterization tests that pin the narrow observable
behavior you are about to touch (not the whole output blob), then change under green.

## Failure modes for integrations (payment, webhook, queue)

Table of cases, one parametrized test: timeout, duplicate delivery, out of order, dead letter,
at-least-once delivery, replay with the same idempotency key, partial failure, provider returns
`200` without confirmation, malformed body. Anchor the table on the state machine of the entity.

| Rule | Layer |
|---|---|
| Pure transformation: parser, normalization, money in minor units (rules and tests in `references/money.md`), request fingerprint of an idempotency key | Unit; property-based (step 9) if the lib is already a dependency |
| Service with an external collaborator (HTTP, queue, payment provider) | Unit with a fake repository; mock only the external boundary; never assert on the mock alone |
| Concurrency, index, composite uniqueness, compare-and-set, lock, idempotency key storage (same key twice, two parallel requests) | Integration with the real database engine, never a mock |
| Contract between repositories or services | Shared fixture file read by both sides, plus a hash of the envelope |
| Route + auth guard + validation + audit + emitted event | End-to-end with the project's e2e config |
| Route used by more than one role | End-to-end per role: one case per real actor, never only the most permissive |
| System invariant (audit count, env validation, typed i18n keys) | Locked-count spec; a new route raises the count in the same change |
| Auth gate, secret that may be missing | Test proves the gate DENIES without the credential, not only that it accepts with it |
| OS, network, pipe, permission, elevation | The real resource on the target OS; a fabricated exception only complements |
| Hot path, batch or queue touched by the change | Load test if the tool exists in the repo, isolated environment; else a follow-up task. Load profile: `test-strategy` (its performance tests reference); the gate on the number: `observability` step 6 |
| UI | Static and types, unit, integration (most weight), e2e, visual regression |

| # | Check | Evidence |
|---|---|---|
| 1 | Each new or changed rule has a test at the lowest layer that proves it | list `rule, layer, test` |
| 2 | Class rule or reason: each fixed bug class has a static rule (or a scan test), or a written reason none fits | `class \| rule \| fixture`, or `class \| scan test \| reason no rule fits` |
| 3 | Each fix has a regression proof, per part | table `reverted part, how it fails` |
| 4 | No flaky: N/N green; zero `skip`, `only`, retry; no locked count lowered | `area_test.py --repeat N --load` output (`flaky.sh` alone is no proof for a screen, time or concurrency test) |
| 5 | Fixtures synthetic; new sensitive field masked with test | diff of fixtures |
| 6 | Error paths come from a state table, one test per row | the table |
| 7 | Effects that leave the machine proven on the real resource | command and output, or "not covered" |
| 8 | Mutation on changed files where the adapter has a tool; else manual mutation | report of step 8 |
| 9 | Summary line read for area runs and for the single full run | the lines |
| 10 | High-priority pure-logic pattern in the diff has a property or a written reason why not | property list |
| 11 | Every assertion cites its source of truth; tests without one are marked characterization and listed; every red generated test triaged as a possible bug (`references/expected-values.md`) | source per assertion, characterization list, triage lines |

## Run discipline

- During work: only the tests of the touched area. Full suite once per final code state, at the gate.
- Always read the summary line (`Tests:`, `passed`, `failed`). Never quiet flags that hide failures.
- Dependencies installed must match the lockfile before a run counts as proof.
- Cap memory and time for test processes started by agents (timeout plus heap limit). Test workers
  follow the machine: the profile rule, else 4 workers with 8 GB or more free and 2 below; never a
  heavy suite at the same time as another agent's suite or an end-to-end run on the same machine.
- Coverage is a consequence of "each rule has a test that fails without it". Never write a test to
  raise a number. Never say "covered" without the summary line read.

## Fixtures without personal data

- Synthetic only: identifiers with valid checksum but fake, e-mails on `example.test`, phone numbers
  from a reserved test range, tokens prefixed `test-` and marked for the secret scanner.
- Never a real document number, e-mail, phone, token or card, not even in a variable name.
- A new sensitive field in a payload enters the log/audit mask in the same change, with a test of the
  mask next to it.
- Data copied from production for a fixture is rejected, even "anonymized by hand".

## Seams and anti-patterns (moved from SKILL.md Step 3)

Test at the **seam**: public route, use case, port. Before writing, list in the plan which seams get
tests. Anti-patterns that fail review:

- **Tautological:** expected value computed like the code (`expect(sum(a,b)).toBe(a+b)`).
- **Protects the bug:** expected value copied from what the code returns today, or a snapshot
  accepted without review; it passes with the bug and fails on the fix. Signals and example:
  `references/expected-values.md` section 2. A Critical finding.
- **Coupled to implementation:** mocks an internal collaborator, tests a private method, checks the
  database instead of the interface. Signal: breaks on a refactor that keeps behavior.
- **Weakened to pass:** assertion loosened, `skip`, `only`, retry in the runner, locked count lowered.
  This is a Critical finding.
- **Vacuous property:** "did not crash", or a property that holds by construction.

