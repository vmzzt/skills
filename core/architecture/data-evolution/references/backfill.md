# Backfill

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Backfill

- Idempotent: rerun produces the same result; writes use upsert or `where new is null`.
- Batched by primary key range, with a small sleep between batches; batch size measured, not guessed.
- Resumable: stores the last processed key; a crash restarts from there.
- Observable: logs progress (count, last key, rate) without personal data; finishes with a
  verification query (count of rows still missing = 0).
- Dry run mode that prints what would change, run first on a production-like copy.
- Never inside the deploy migration step for large tables: a separate job with its own timeout.
