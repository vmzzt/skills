# Checklists, tests and signals

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Checklist while building

- [ ] Phase plan (step 1) written in the spec, with deploy order and rollback per phase.
- [ ] Each migration file is one phase; no mix of expand and contract.
- [ ] Squawk clean (or the engine review of `references/orm-sql.md`), or every flag justified.
- [ ] Lock timeout and statement timeout set in risky migrations.
- [ ] Backfill idempotent, batched, resumable, with dry run and a final verification query.
- [ ] Migration test on N-1 data passes, including down when present.
- [ ] New fields classified; personal data has purpose, retention, masking in logs and fixtures.
- [ ] Decision record when the change locks a key, index or data model.

## Checklist while reviewing

- [ ] Can the previous code version run against the new schema? Can the new code run against the old? If not, the PR splits.
- [ ] Every reader and writer from `impact-map` handled (jobs, reports, other repos included).
- [ ] Destructive statements (drop, delete, truncate, rewrite) have backup confirmation and human OK.
- [ ] Index creation does not block writes on the production table size.
- [ ] Backfill: the first run alone leaves zero pending rows; a second run yields the same state as the first.
- [ ] No personal data in migration logs, seeds or fixtures.
- [ ] Another open PR adds migrations to the same app or folder: before the second merges, update it,
      renumber or regenerate its migrations and run the migration graph check (one leaf, no repeated number).

## Signals it does not fit

- New table no code reads yet: purely additive, one deploy; still lint and test it.
- Empty database of a product not yet in production: expand and contract can collapse; say so.
- Pure cache or derived data that can be rebuilt: document the rebuild instead of a backfill.

## Tests that are born

| Change | Test |
|---|---|
| Schema migration | Migration test on N-1 seeded data (step 6), up and down |
| Backfill | Idempotency (run twice, same state), resume after crash at batch k, verification query = 0 |
| New constraint | Test with existing violating rows: migration reports them, does not silently delete |
| Dual write | Test that both columns are written; read path switch behind flag both ways |
| Sensitive field | Test that logs and API errors do not contain it; fixture scan clean |
