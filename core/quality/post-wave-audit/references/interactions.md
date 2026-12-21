# Interaction classes between PRs

Read at Step 3. Each class is a question to ask of two PRs that touch the same code or concept.

| Class | Question | Typical sign in the overlap list |
|---|---|---|
| Invariant bridge | PR A keeps an invariant true; does PR B add a path that writes the same data without it? | A validates in the service, B writes from a job |
| Helper drift | Two PRs changed or copied the same helper; do the copies now disagree? | one helper, two behaviors |
| Combined defaults | PR A changes a default; does PR B read it, or a test that assumed the old value? | config or constants file in both |
| Order and lifecycle | Does the result depend on which PR ran first (startup, migration, init order, cache warm-up)? | module init, a migration and a code path |
| Shared resource | Do both use the same lock, queue, file, port, table or rate limit with different assumptions? | one resource name in two diffs |
| Schema | Do a migration and a query, or two migrations, now disagree (column, type, order)? | `migrations/` or schema files touched |
| Masked test | Does a mock or fixture added by PR B make a test of PR A pass without exercising the code? | a shared fixture or conftest in the list |
| Duplicate or revert | Is the same work done twice, or a revert that left a trace (a flag, a test, a doc line)? | same subject twice, a revert in the list |

For each hit: the two PRs, `file:line` of both, the scenario that fails on the final SHA. No scenario,
no finding: write it as a question for the owner instead.
