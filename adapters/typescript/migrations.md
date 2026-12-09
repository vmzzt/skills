# Migrations: TypeScript (Prisma, TypeORM)

Squawk (`data-evolution/references/tools.md`) lints PostgreSQL SQL only. An ORM migration is linted through its
SQL. A migration without its SQL linted is `not covered`, never clean.

## Prisma (the migration is already SQL)

```bash
npx prisma migrate dev --create-only --name <change>        # writes prisma/migrations/<ts>_<change>/migration.sql
# lint only the migrations this branch adds (committed since the base, or new in the work tree)
new=$(git diff --name-only --diff-filter=A origin/main...HEAD -- 'prisma/migrations/*/migration.sql'
      git ls-files --others --exclude-standard -- 'prisma/migrations/*/migration.sql')
squawk $new
```

- Only the new migrations are linted: one already applied is history, and editing it changes nothing in
  a database that ran it. Linting the whole folder fails every branch on an old `DROP COLUMN` and teaches
  the team to ignore the lint. No new migration: `$new` is empty and there is nothing to lint. Use the base branch of the profile in place of `origin/main`.

- `--create-only` writes the file without applying it: edit the SQL (expand phase only, `CONCURRENTLY`
  in its own migration) before `prisma migrate deploy`.
- `schema.prisma` alone is not a migration; `db push` skips migrations and is never used on a shared
  database.

## TypeORM

A generated migration holds its SQL in `queryRunner.query(...)` calls; a hand-written one may build
it with the query builder. Run it on a disposable database with query logging and lint the log:

```bash
# data source of the disposable database with logging: ["query"] (or logging: true)
npx typeorm migration:run -d <data-source> > typeorm.log 2>&1
sed -n 's/^query: \(.*\)$/\1;/p' typeorm.log > migration.sql
squawk migration.sql                                        # PostgreSQL; other engines: read by hand
npx typeorm migration:revert -d <data-source>               # proves the down path (step 6)
```

- `transaction: false` on the migration class is the no-transaction marker for `CONCURRENTLY`;
  without it TypeORM wraps the run in `START TRANSACTION` and Squawk flags it (`require-concurrent-index-creation` in a transaction).
