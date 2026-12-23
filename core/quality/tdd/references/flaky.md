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

Cause proved first (the run that fails, with its seed or round), then N rounds green under load:
`"$SKILLS_DIR/plan-and-execute/scripts/heavy_run.py" run --name flaky-<test> --repo <wt> --base origin/<base> -- "$SKILLS_DIR/tdd/scripts/area_test.py" run --files <file> --report <report> --repeat N --load -- <cmd>`
must print `N/N rounds passed`. The code is committed, and `<report>` is outside the worktree or ignored. The seed of a red
round is in `AREA_TEST_SEED`: read it in the test, replay with it. For a rare race, raise N (50 or 100) and say so in the report. A fix that only moves a
wait to a longer clock is not a fix: wait for the state (event, flag, poll with a deadline).
