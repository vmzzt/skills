# Coverage: useful signal or vanity

Read on demand from `test-strategy` step 7.

## What coverage says and what it does not

- Line or branch coverage says a line ran during some test. It does not say any assertion would
  fail if the line were wrong. Mutation testing says that (`tdd` step 8).
- High coverage with weak assertions is the most expensive kind of false confidence: the suite
  costs time and catches little.

## Useful measures

| Measure | How | Use |
|---|---|---|
| Changed-line coverage | coverage report filtered by the diff (the adapter command, or `diff-cover` style tools) | every changed line of production code runs in a test, or a written reason |
| Mutation score on changed files | `tdd` step 8 | survivors on changed lines are triaged one by one |
| Risk coverage | step 1 table of `test-strategy` | every score 6 or 9 risk has two test types with a criterion |
| Defect escape | bugs found after merge per area, per month | the area that leaks gets weight in its shape |
| Suite time and flaky count | CI summary, `flaky_report.py` | budget held, quarantine short |

## Ratchet, not target

- The global number goes into the `quality-gate` baseline and may not drop. A team target such as
  "80%" is not set as a goal; it invites tests written for the number.
- Exclusions (generated code, vendored code, migrations) live in one config file, reviewed; an
  exclusion added in the same change that drops coverage is a finding.

## Vanity patterns (fail review)

1. A test with no assertion, or one that asserts only "did not throw".
2. Snapshot of a whole page or a large object to raise coverage, accepted without reading.
3. Tests of getters, setters, constants or framework wiring counted as progress.
4. Mocking the unit under test so the lines "run".
5. Coverage raised by deleting hard-to-test code paths from measurement.
