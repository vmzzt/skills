# Tools: data-evolution

Migration safety (locks, table rewrites, missing `CONCURRENTLY`, a `NOT NULL` without default) is
checked by a mature linter. Every data migration is slow lane.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| PostgreSQL migration lint | Squawk | v2.75.0 |
| Other engines (MySQL, SQL Server) | no equivalent mature linter: review with `references/orm-sql.md` and a rehearsal on a copy of production data | |

## Install

```bash
npm install -g squawk-cli        # or pip install squawk-cli, or the release binary
```

## Fast lane

None. A migration always goes to the slow lane.

## Slow lane (CI gate and review)

```bash
squawk migrations/*.sql
squawk --assume-in-transaction migrations/*.sql   # when the migration tool wraps each file in a transaction
```

ORM migrations: generate the SQL first (the adapter `migrations.md` gives the command per ORM), then
run Squawk on it. Add a CI step that runs Squawk on changed `.sql` files.

## Reading the result

- One finding per rule with file:line and a link to the rule page (for example
  `adding-required-field`, `require-concurrent-index-creation`). Exit 1 when any finding exists.
- Exclude a rule only in `.squawk.toml` or per file, with a reason.

## Only a human decides

- The rollout order (expand, migrate, contract) and the window for a lock.
- The rollback plan, and whether a backfill runs online or in a maintenance window.

## Sources (checked 2026-12-09)

- https://github.com/sbdchd/squawk
- https://squawkhq.com/docs/rules
