# Build the feedback loop first

With a fast, deterministic command that goes red on this exact bug, the cause is found by
bisection and hypothesis testing. Without it, reading code is guessing. Spend most of the effort here.

## Ladder of loops (try in this order)

1. Failing test at the seam that reaches the bug (unit, integration, end to end).
2. HTTP script against a running local server.
3. CLI run with a fixture input, output diffed against a known-good snapshot.
4. Headless browser script that drives the UI and asserts on DOM, console and network.
5. Replay of a captured artifact (request, payload, event log) through the code path in isolation.
6. Throwaway harness: the smallest subset of the system that runs the path with one call.
7. Property or fuzz loop for "sometimes wrong" output (`tdd` step 9).
8. Bisection harness between two known states (`references/bisect.md`).
9. Differential loop: same input through old and new version, or two configs; diff the outputs.
10. Human in the loop: last resort, structured by `scripts/hitl_loop.sh`.

## Tighten it

- Faster: cache setup, skip unrelated init, narrow the scope. Seconds, not minutes.
- Sharper: assert the reported symptom, not "did not crash".
- Deterministic: pin time, seed randomness, isolate the file system, freeze network.
- Non-deterministic bugs: raise the reproduction rate (loop 100 times, parallelize, add stress,
  narrow timing windows). A 50% rate is debuggable; 1% is not yet.

## Done when

You can name one command, already run, that is **red-capable** (drives the real path and asserts the
exact reported symptom), deterministic (or a pinned high rate), fast, and runnable unattended. No such
command: stop, say what was tried, and ask for access to the environment that reproduces it or a
redacted captured artifact (HAR, log dump, screen recording with timestamps).

## Then

1. **Minimize**: cut inputs, callers, config, data and steps one at a time, rerunning after each
   cut, until every remaining element is load-bearing. The minimal case becomes the regression test.
2. **Rank 3 to 5 hypotheses** before testing any; each states its prediction ("if X is the cause,
   changing Y makes it disappear"). A hypothesis without a prediction is discarded. Show the ranked
   list to the owner when they may know the area: cheap re-ranking.
3. **Instrument per prediction**, one variable at a time. Debugger first, targeted logs at the
   boundaries second, never "log everything". Every temporary log carries a unique tag
   (`[DBG-7f3a]`) so cleanup is one grep. Performance regressions: measure a baseline first, then
   bisect; logs mislead on timing.
4. **No correct seam for the regression test** (the only seam is too shallow to reproduce the real
   pattern): that is a finding for the module rule of `software-architecture`; write it down.
5. **Cleanup**: the original loop passes, the regression test passes, `grep` of the debug tag returns
   nothing, throwaway harnesses deleted, and the confirmed hypothesis written in the commit or PR.

## Redaction

Commands and outputs shown in reports carry `<REDACTED>` in place of any secret. Loops read
credentials from environment variables, never from literals.
