# Locks and safe alternatives (relational engines)

Check the documentation of your engine version; behavior changes between versions. Examples below are
for PostgreSQL and MySQL/InnoDB, the most common cases. Adapters or profiles add their engine.

| Operation | Risk | Safer alternative |
|---|---|---|
| `CREATE INDEX` (PostgreSQL) | Blocks writes for the whole build | `CREATE INDEX CONCURRENTLY` (outside a transaction; check for invalid index after failure) |
| `DROP INDEX` (PostgreSQL) | Strong lock | `DROP INDEX CONCURRENTLY` |
| `ALTER TABLE ... ADD COLUMN ... DEFAULT <constant>` | PostgreSQL 11+: metadata only. Older: full rewrite | On old versions: add nullable, backfill, then set default |
| `ADD COLUMN ... DEFAULT <volatile>` (`random()`, `gen_random_uuid()`, `clock_timestamp()`, `nextval()`; on PostgreSQL 11 and later a constant or stable default such as `now()` is not rewritten) | Table rewrite | Add nullable, backfill in batches, then set the default (Squawk `adding-field-with-default`) |
| `ALTER COLUMN TYPE` | Usually full rewrite with exclusive lock | New column, dual write, backfill, switch, drop |
| `ALTER COLUMN SET NOT NULL` (PostgreSQL) | Full scan under exclusive lock | Add `CHECK (col IS NOT NULL) NOT VALID`, `VALIDATE CONSTRAINT`, then SET NOT NULL (12+ uses the check) |
| `ADD FOREIGN KEY` | Validates under lock on both tables | `ADD CONSTRAINT ... NOT VALID`, then `VALIDATE CONSTRAINT` |
| `ADD UNIQUE` constraint | Builds index under lock | `CREATE UNIQUE INDEX CONCURRENTLY`, then `ADD CONSTRAINT ... USING INDEX` |
| `RENAME COLUMN` / `RENAME TABLE` | Fast, but breaks running code | Expand and contract; or a view for transition |
| `DROP COLUMN` | Fast, but breaks code still reading it | Stop reading first (ORM ignore), deploy, then drop |
| MySQL `ALTER TABLE` | Depends on ALGORITHM=INSTANT/INPLACE/COPY | Request `ALGORITHM=INSTANT` or `INPLACE, LOCK=NONE` explicitly so it fails instead of copying; online schema change tools for large tables |
| Any DDL waiting for a lock | Queues every later query behind it | `SET lock_timeout = '3s'` (PostgreSQL) or `lock_wait_timeout` (MySQL); retry with backoff |

Document stores: index builds can still be heavy (build on secondaries or rolling); schema lives in
code, so expand and contract applies to readers: readers accept both shapes before writers change.

## Locks and indexes

- Know which statements take a strong lock on your engine (`references/locks.md`). On large tables:
  create indexes concurrently or online; add constraints as not validated, then validate separately;
  avoid table rewrites (type change, volatile default on old engines).
- Set a lock timeout and a statement timeout in the migration session, so a blocked migration fails
  fast instead of queueing every query behind it. Exception: `CREATE INDEX CONCURRENTLY` and `VALIDATE
  CONSTRAINT` run long by design, so `SET statement_timeout = 0` (or a limit measured on a copy); the
  index build also takes `SET lock_timeout = 0`: it waits for older transactions without blocking
  writes, and either timeout leaves an invalid index.
- One index per migration on large tables; a failed concurrent build leaves an invalid index: the
  migration checks and drops it before retrying.
- New query pattern: prove the index is used (`EXPLAIN` on production-like data) before and after.

Lint every migration with Squawk (PostgreSQL; commands in `references/tools.md`): drop, rename,
type change, table rewrite, NOT NULL without default, index without `CONCURRENTLY`, missing lock
timeout. Every finding needs a fix or a written justification in the PR, in G2 on the plan and again
in G7 on the final diff. An ORM migration is linted on the SQL it prints (`references/orm-sql.md`);
another engine has no mature linter: review with `references/locks.md` and a rehearsal on a copy. A
migration whose SQL was not linted is written `Lint: not covered (<tool>)`, never OK.
