# Backfill

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Backfill

- Starts only after every instance dual-writes: an old instance still up writes only the old column.
- Idempotent: rerun produces the same result; writes use upsert or `where new is distinct from f(old)`
  (MySQL: `not (new <=> f(old))`). `where new is null` never repairs a row that diverged and never ends
  when `f(old)` is null.
- Batched by primary key range, with a small sleep between batches and a pause while
  replica lag or lock waits pass the limit of the profile; batch size measured, not guessed.
- Resumable: stores the last processed key; a crash restarts from there.
- Observable: logs progress (count, last key, rate) without personal data; finishes with a
  verification query that counts divergent rows, not only missing ones (`new is distinct from f(old)`
  = 0), run again right before the read switch.
- Dry run mode that prints what would change, run first on a production-like copy.
- Never inside the deploy migration step for large tables: a separate job with its own timeout.
