# Migration test template (language neutral)

```
test "migration N preserves and transforms data from version N-1":
    db = fresh_database()
    migrate(db, to = N - 1)
    seed_v_prev(db)          # production-shaped rows, edge cases below
    before = snapshot_counts(db)
    migrate(db, to = N)
    run_backfill(db)                             # ONE run, as the deploy runs it
    assert pending_rows(db) == 0                 # the first run alone finishes the work
    assert snapshot_counts(db) == before         # no row lost or duplicated
    assert transformed values match expectations for each edge case
    first = snapshot_rows(db)
    run_backfill(db)                             # second run: idempotency
    assert snapshot_rows(db) == first            # same state, nothing left for the second run
    assert old_version_queries(db) still succeed # expand phase compatibility
    assert new_version_queries(db) succeed
    if has_down(N):
        migrate(db, to = N - 1)
        assert state equals seeded state
```

Edge cases to seed (pick those that apply): null, empty string, whitespace, max length, unicode,
duplicate that a new unique constraint rejects, orphan foreign key, legacy enum value, timestamp at
DST change and at UTC midnight, very large number, soft-deleted row, row belonging to another tenant.

Real database engine in the test (container or ephemeral instance of the production version), never
an in-memory substitute: lock and constraint behavior is what is being tested.

## The migration test (on data from the old version)

A migration that passes on an empty database proves nothing. The test:

1. Create the schema at the previous version (migrate up to N-1).
2. Seed data shaped like production for version N-1: edge cases included (nulls, empty strings,
   max lengths, duplicates the new constraint would reject, legacy enum values, timezone edges).
3. Run migration N, then the backfill ONCE, with the same commands the deploy runs; record both exit
   codes in the test output.
4. Assert after that first run: zero pending rows, row counts preserved, values transformed
   correctly, constraints hold, old code's queries still work (expand phase), new code's queries
   work. Then run the backfill again and assert the state is identical to the state after the first
   run (a backfill that needs a second run to finish fails here).
5. Run the down migration (when it exists) and assert the N-1 state again.
6. Run it on a recent production-shaped copy (masked) with timing; record duration and locks.

Template: `references/migration-test.md`.
