# Migrations: C# (EF Core)

Squawk (`data-evolution/references/tools.md`) lints PostgreSQL SQL only. An EF Core migration is linted through
the script EF generates. A migration without its SQL linted is `not covered`, never clean.

```bash
dotnet ef migrations list                                   # previous and new migration names
dotnet ef migrations script <PreviousMigration> <NewMigration> -o migration.sql
squawk migration.sql                                        # PostgreSQL; other engines: read by hand
dotnet ef migrations script <NewMigration> <PreviousMigration> -o rollback.sql
```

- Squawk reads PostgreSQL only. On SQL Server there is no mature migration linter: read the script
  against `data-evolution/references/orm-sql.md`; an online index is `CREATE INDEX ... WITH (ONLINE = ON)`
  and needs an edition that supports online operations.
- `migrationBuilder.Sql("...")` text appears in the script; a data change made in C# code does not,
  so read it by hand (step 3).
- `--idempotent` wraps each step in a check of the history table; lint the plain script.
