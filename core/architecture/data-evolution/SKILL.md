---
name: data-evolution
description: >-
  How to change schema and stored data with zero downtime and a way back: expand and contract,
  idempotent resumable backfills, indexes without long locks, deploy order, rollback first,
  sensitive data classified, migration test on old data. Use for the plan or the technique, no
  change asked yet. A request to DO it (add a column with backfill, move data to a new table,
  encrypt a stored field) is deliver-task, which calls this. Gatilhos: "como renomear coluna sem
  downtime", "plano de backfill", "índice sem lock", "onde guardo o CPF", "zero downtime".
---

# data-evolution

Code deploys are reversible in seconds; data changes are not. Every schema change must work while
old and new code run at the same time, every data change must be rerunnable, and the way back is
written before the first commit.

Roles: `mechanical` runs the migration lint and the migration test; `standard` writes the backfill
and tests; `strong` designs the phase plan and reviews anything that deletes or rewrites data.
Destructive data operations need a human OK in the profile (`human_ok`), always.

## Step 0. Inputs

1. Project profile: `stack.notes` (engine and version), `environments.config_source`, `human_ok` (who
   approves destructive operations). Migration command, backup and restore procedure: the repository or
   the House rules of the profile, else ask once.
2. `impact-map`: every reader and writer of the table, collection or field (file:line, including
   jobs, reports, analytics exports, other repos).
3. Size of the data (row count, table size) in production or a recent copy. Lock behavior depends on it.

## Step 1. The rule: expand, migrate, contract

Never change a structure in one step that old code cannot read or write. Split into deploys:

| Phase | Schema | Code | Old code still works? |
|---|---|---|---|
| 1 Expand | Add new column, table or index (nullable or with default; no constraint that old writes violate) | Unchanged | yes |
| 2 Dual write | (none) | Writes old and new; reads old | yes |
| 3 Backfill | (none) | Job copies old to new, idempotent, in batches | yes |
| 4 Switch reads | (none) | Reads new (behind a flag); still writes both | yes, and rollback is flipping the flag |
| 5 Stop old writes | First, in its own deploy: old column accepts absence (`DROP NOT NULL`, or a default no constraint refuses) | Then writes only new | old code gone from all instances; the flag of phase 4 no longer goes back (old column is stale) |
| 6 Contract | Drop old column, add NOT NULL or constraint after validation | Unchanged | n/a |

Rename = add new + dual write + backfill + switch + drop old. Type change = same. Never `RENAME
COLUMN` or `ALTER TYPE` in place on a table that running code uses.

Deploy order is declared in the PR: schema before the code that reads it; code stops using a column
before the schema drops it. Never both in one deploy unless the migration is purely additive.

## Step 2. Locks and indexes

Know which statements take a strong lock on the engine (`references/locks.md`): on large tables build
indexes concurrently, add constraints not validated then validate, avoid rewrites; set lock and
statement timeouts in the migration session (statement timeout off for a concurrent index build and `VALIDATE`; lock timeout off only for the build); one index per migration, an invalid index dropped before
a retry; prove a new query uses its index (`EXPLAIN` before and after).

Lint every migration with Squawk (PostgreSQL; `references/tools.md`); every finding is fixed or
justified in the PR, in G2 and again in G7. An ORM migration is linted on the SQL it prints
(`references/orm-sql.md`); another engine is reviewed with `references/locks.md` and a rehearsal. A
migration whose SQL was not linted is `Lint: not covered (<tool>)`, never OK.

## Step 3. Backfill

Starts after every instance dual-writes and never runs after phase 5 (it would copy the stale old
column over new rows). Idempotent (`where new is distinct from f(old)`), batched by
key range with a measured size, resumable from the last key, observable without personal data, closed
by a verification query (divergent rows, `new is distinct from f(old)`, = 0) run again right before the
read switch, dry run first on a production-like copy, and a separate job for large tables
(`references/backfill.md`).

## Step 4. Rollback (written before the first commit)

For each phase: how to go back and how long it takes. Prefer forward-compatible phases where rollback
is redeploying the previous code. Down migrations exist for additive phases. Data deleted in contract
cannot come back without a backup: before contract, confirm a restorable backup or an archive of the
dropped data, and its restore was tested once. Backups never become new tables visible to the
application or its clients: they are dumps in a controlled place.

## Step 5. Sensitive data

Classify every new field (public, internal, personal, sensitive personal, secret). Personal data has
a written purpose, minimum collection, retention, encryption where required, restricted access, no
place in logs, exports or fixtures, and a deletion path. Secrets are hashed or encrypted with a
managed key. Lower environments get masked or synthetic copies. Moving personal data across systems or
regions needs the owner OK (`references/sensitive-data.md`).

## Step 6. The migration test (on data from the old version)

On data of the old version, never an empty database: migrate to N-1, seed production-shaped edge
cases (nulls, max lengths, duplicates the new constraint rejects, legacy enum values), run migration N
and the backfill with the deploy commands, assert counts, values, constraints and both old and new
queries, run the down migration, then time it on a masked production-shaped copy. Steps and template:
`references/migration-test.md`.

## Step 7. Checklists, tests and signals

Read `references/checklists.md` at two moments: while building, tick every box of its building
checklist; while reviewing, tick every box of its reviewing checklist, each with file:line. Each row
of its "Tests that are born" table that applies to the change becomes a test written red first
(`tdd`). Its "Signals it does not fit" list says when to hand the task to another skill.

## Step 8. Output

Fill the template of `references/output.md`, every line.

Sources: `references/sources.md`. Lock table: `references/locks.md`. ORM SQL: `references/orm-sql.md`.
