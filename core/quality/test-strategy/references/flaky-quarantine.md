# Suite quarantine: file format and policy

Read on demand from `test-strategy` step 6. The cause catalog of one flaky test is in
`tdd/references/flaky.md`; this file is about the suite.

## Detect

```bash
for i in 1 2 3 4 5; do <suite command with JUnit XML output to run-$i.xml> || true; done
"$SKILLS_DIR/test-strategy/scripts/flaky_report.py" analyze run-*.xml            # exit 1 when a test both passed and failed
```

- Same commit, same environment, same dependencies for every run. Different shards are fine: the
  script merges test ids across files.
- Test id = `classname::name` from the JUnit XML (`file::name` when classname is empty).
- A test that failed in every run is reported as `always-failing`: a defect, not a quarantine case.
- One report per rerun: the same file or the same bytes given twice is refused (exit 2), and the
  default minimum is 5 reports (`--min-runs`).
- A test that ran (not skipped) in fewer reports than the minimum is `inconclusive` (exit 1): no
  evidence, never stable.
- JUnit files with a DOCTYPE are refused (exit 2): the parser never resolves entities.

## Quarantine file (JSON, in the repository, reviewed like code)

```json
{"entries": [
  {"test": "tests/orders_test.py::test_cancel_after_capture",
   "owner": "<person or team id of the profile>",
   "tracker": "TRK-123",
   "cause": "shared clock between workers (hypothesis)",
   "added": "2026-12-01",
   "expires": "2026-12-15"}
]}
```

Rules checked by `"$SKILLS_DIR/test-strategy/scripts/flaky_report.py" check <file> --today <yyyy-mm-dd> [--max-days 14]`:

| Rule | Result |
|---|---|
| Every field above present and non-empty | else `invalid` |
| `expires` after `added` and at most `--max-days` later | else `too-long` |
| `today` after `expires` | `expired` |
| The same test twice | `duplicate` |

Exit 1 on any of them. `--reports run-*.xml` also lists entries whose test passed in every report:
candidates to leave quarantine (still after the cause is fixed, not on luck).

## Policy

1. Quarantine is a decision of the owner of the suite, recorded in the pull request that adds the
   entry; never added by an agent to make a gate pass without that OK.
2. The quarantined test runs in a separate non-blocking job; its results are kept.
3. Extending an expiry is a new review with the cause found so far; two extensions without a cause
   means delete the test with the owner OK and a tracker item for the coverage it gave.
4. The size of the quarantine is a health metric: more than 2% of the suite, or any entry older than
   30 days, goes to the team status.
