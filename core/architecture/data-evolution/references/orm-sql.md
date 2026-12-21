# Lint the SQL of an ORM migration

Squawk reads SQL only. For an ORM migration, print its SQL with the command below, lint it, and keep
both files in the evidence of the task; without the SQL the lint is `not covered`. Full recipes per language: the adapter
`migrations.md` (installed: `../_adapters/<language>/migrations.md`).

| Tool | How the SQL comes out | Lint |
|---|---|---|
| Alembic | `alembic upgrade <prev>:<new> --sql` (offline) | `... > migration.sql; squawk migration.sql` |
| Django | `python manage.py sqlmigrate <app> <migration>` | `... > migration.sql; squawk migration.sql` |
| Prisma | `npx prisma migrate dev --create-only` writes `migration.sql` | lint `prisma/migrations` |
| TypeORM | run on a disposable database with query logging; keep the `query:` lines | `squawk migration.sql` |
| EF Core | `dotnet ef migrations script <prev> <new> -o migration.sql` | `squawk migration.sql` |
| Flyway | SQL migrations `V<n>__<name>.sql` are SQL already; a Java migration runs on a disposable database with statement logging (PostgreSQL `log_statement = 'all'`) | lint the folder, or the logged statements |
| Liquibase | `liquibase update-sql --changelog-file=<changelog>` against a database at N-1 | `... > migration.sql; squawk migration.sql` |

Rules that hold for every tool:

- The SQL linted is the SQL of THIS change (from the previous migration to the new one), not the whole
  history: a flag in an old migration is noise that hides the new one.
- A data change written in the host language (Alembic `op.execute` with values read at run time,
  Django `RunPython`, EF Core C# code, a Flyway Java migration) does not appear in the SQL: read it by
  hand against step 3 (backfill) and say so in the output line `Lint: ... (code read: <file>)`.
- The no-transaction marker of each tool (Alembic `autocommit_block`, Django `atomic = False`,
  TypeORM `transaction: false`, Flyway `executeInTransaction=false`, Liquibase `runInTransaction="false"`)
  is required for `CONCURRENTLY`; without it Squawk flags the generated `BEGIN`
  (`ban-concurrent-index-creation-in-transaction`).
- A tool that cannot print SQL without a database runs against a disposable one at version N-1, the
  same one the migration test of step 6 uses.
