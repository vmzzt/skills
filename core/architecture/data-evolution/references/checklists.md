# Checklists, tests and signals

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Checklist while building

- [ ] Phase plan (step 1) written in the spec, with deploy order and rollback per phase.
- [ ] Each migration file is one phase; no mix of expand and contract.
- [ ] Squawk clean (or the engine review of `references/locks.md`), or every flag justified.
- [ ] Lock timeout and statement timeout set in risky migrations (index build and `VALIDATE`: `references/locks.md`).
- [ ] Backfill idempotent, batched, resumable, with dry run and a final query of divergent rows.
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

## Upgrade path of someone who already uses it (config, identity, credential location)

A change of a name, a key, a default, the place a credential lives, or the identity of an account
reaches people whose files were written by the OLD rule. Answer in the spec before the code:

- [ ] What happens to the old data on the first run of the new version? (migrated, read as is, ignored)
- [ ] How is a half-migrated state detected (both old and new present, only the new, a crash in the
      middle), and which of them wins?
- [ ] Is the repair lossless? The old file or key is kept until the new one is read back and verified;
      a repair never deletes what it cannot re-create.
- [ ] A test starts from data WRITTEN BY THE OLD RULE (a captured fixture of the old version), runs the
      new version, and checks the result and a second run (idempotent).
- [ ] The user sees a plain message, not a raw error, when something cannot be migrated, and the
      message says what was kept.
- [ ] A moved credential: the old location is read once, copied, verified, then cleared; never both left
      readable, never logged.

## Local config file of the user

A file the user keeps on their machine (settings, profile, cache index) is a public contract with no
release gate:

- [ ] Never remove or rename a field; a rename is a new field plus a read of the old one.
- [ ] Never change the type of a field; a new shape is a new field.
- [ ] A new field has a default, so a file without it still loads.
- [ ] An unknown field is ignored and kept on write, never an error and never dropped.
- [ ] A regression test loads a fixture in the OLD format before the format changes, and the same test
      keeps running after (`api-contract` AC rules cover the network side, not this file).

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
| Dual write | Test that both columns are written; read path switch behind flag both ways; an old-only write after the backfill makes the verification query fail |
| Stop old writes | Test that an insert with only the new column succeeds on the schema of phase 5; a backfill rerun after it changes no row (the job is off) |
| Sensitive field | Test that logs and API errors do not contain it; fixture scan clean |
