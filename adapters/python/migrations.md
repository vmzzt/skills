# Migrations: Python (Alembic, Django)

Squawk (`data-evolution/references/tools.md`) lints PostgreSQL SQL only. An ORM migration is linted through the
SQL the ORM prints for it. Run from the project root, against a database at version N-1 when the
tool needs one. A migration without its SQL linted is `not covered`, never clean.

## Alembic (offline mode, no database needed)

```bash
alembic history | head -3                                   # previous and new revision ids
alembic upgrade <previous_revision>:<new_revision> --sql > migration.sql
squawk migration.sql                                        # PostgreSQL; other engines: read by hand
alembic downgrade <new_revision>:<previous_revision> --sql > rollback.sql   # read it: step 4 rollback
```

- `op.execute("...")` with SQL built in Python appears literally in the offline output; a value read
  from the database at run time does not, so read the Python of a data migration by hand too.
- `--sql` prints `BEGIN` and `COMMIT` around the file: an index built `CONCURRENTLY` needs
  `with op.get_context().autocommit_block():` in the migration, or Squawk flags it (`require-concurrent-index-creation` in a transaction).

## Django

```bash
python manage.py showmigrations <app>                       # the name of the new migration
python manage.py sqlmigrate <app> <migration_name> > migration.sql
squawk migration.sql                                        # PostgreSQL; other engines: read by hand
python manage.py sqlmigrate <app> <migration_name> --backwards > rollback.sql
```

- `sqlmigrate` needs the database settings but runs no migration. `RunPython` steps print as a
  comment: their data change is read in the code (step 3, backfill rules).
- `atomic = False` in the migration is the no-transaction marker for `AddIndexConcurrently`.
