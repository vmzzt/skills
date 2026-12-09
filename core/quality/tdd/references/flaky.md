# Flaky test catalog

A test that fails 1 time in N is broken, not unlucky. Find which cause below applies, prove it, fix it.

| Cause | Signal | Fix |
|---|---|---|
| Fixed sleep | `sleep(500)` before an assertion; fails under load | Poll with a deadline (`waitFor`, loop until condition or timeout) |
| Shared module state | Fails only in a specific order; passes alone | Reset state in the fixture; find the polluter by bisecting the test list |
| Clock | Fails near midnight, month end, DST, or by timezone | Inject the clock; freeze time in the test |
| Random without seed | Different data per run | Seed the generator and print the seed on failure |
| Leaked child process or port | "address in use", database already running | Kill by the exact process pattern after the suite; allocate ports dynamically |
| Two suites of the same repo at once | Random database or file collisions | One suite per repo at a time; separate data directories per worker |
| Shared build output | Proof runs a binary that another worktree rebuilt in between | Each worktree uses its own build/target directory during proofs |
| Resource exhaustion | Fails only when the machine is busy; OOM kills | Cap workers by free memory; heap limit and timeout per test process |
| Network to a real third party | Fails when the provider is slow | Mock at the boundary in unit tests; keep a separate, opt-in live check |
| Order of async events | Assertion before the event is processed | Await the observable effect, not a timer |
| Stale dependencies | Different versions than the lockfile | Reinstall from lockfile before the run counts |

## Finding a polluter

Run the suspect test with each other test file before it, halving the list each time, until one file
makes it fail. Record the pair in the report.

## Proof

`"$SKILLS_DIR/tdd/scripts/flaky.sh" -n 10 -- <cmd>` must print `10/10 passed`. For a fix of a rare race, raise N (50
or 100) and say so in the report.

## Flaky tests

1. Run the file N times (default 10): `"$SKILLS_DIR/tdd/scripts/flaky.sh" -n 10 -- <test command>`. One failure in N is
   flaky.
2. Find the cause (catalog in `references/flaky.md`): fixed `sleep`, shared module state, clock or
   random without control, leaked child process, two suites of the same repo at once, a binary or build
   directory shared with another worktree.
3. Fix the cause. Never retry in the runner, never `skip`, never raise a timeout without a cause.
4. Proof: N out of N green, with the command and the count in the report.
5. Many flaky tests across the suite, or a test that must wait for its cause: quarantine with an
   owner and an expiry date by `test-strategy` step 6 (`flaky_report.py check`). This step owns the
   cause of one test; the quarantine list belongs to `test-strategy`.
