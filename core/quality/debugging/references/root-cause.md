# Root-cause tracing

## Backward trace

1. Start at the symptom: the line that throws, the wrong value on screen, the failing assertion.
2. Ask: which value is wrong here, and where did it come from (argument, field, response, config)?
3. Go to the caller or producer of that value. Is it already wrong there?
4. Repeat until you reach the first place where the value becomes wrong. That is the root cause.
5. If the trail crosses a process or network boundary, switch to boundary instrumentation (SKILL step 3).

Write the chain in the notes: `symptom <- caller <- producer <- source`. The fix goes at `source`.

## Typical sources

| Symptom | Frequent real source |
|---|---|
| Works locally, fails in CI | different OS, locale, timezone, file system case, line endings, env var missing, stale cache |
| Works in CI, fails for a user | user environment (OS, permissions, non-admin account, proxy), data created by an older version |
| Fails after a dependency bump | transitive major change (driver, serializer), default changed, peer dependency mismatch |
| Fails after infra upgrade | volume owned by a different user, old data format, removed config key |
| Fails only under load | race, missing lock, pool exhaustion, unbounded retry |
| Wrong data on screen | cache key shared by two screens, stale read after a write, error hidden by last good data |
| Intermittent test | see `tdd/references/flaky.md` |

## Defense in depth (after the source fix)

Once the source is fixed, consider one guard per layer that the bad value crossed:
validation at the entry, an invariant check in the domain, a constraint in the database, an alert in
observability. Each guard gets its own test. Guards never replace the source fix.

## Condition-based waiting

Timing bugs are fixed by waiting for the condition, never by a longer sleep:

```
deadline = now + timeout
while not condition():
    if now > deadline: fail("condition X not reached in <timeout>")
    sleep(small interval)
```

## Finding which test pollutes another

Bisect the list of test files that run before the failing one: run the first half plus the failing
test; if it fails, the polluter is in that half; repeat. Record the pair and fix the shared state.

## Multi-component systems: instrument each boundary

When the flow crosses components (client, API, service, database, queue, CI, build, signing):

1. For each boundary, log what enters and what leaves, and which config or environment value is seen
   (print presence of a secret as SET or UNSET, never its value).
2. Run once. The evidence shows WHERE it breaks.
3. Investigate only that component.

Remove the temporary instrumentation before the change is delivered, or keep it as structured logging
if the path had no observability.
