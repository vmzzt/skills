# Behavior: data-evolution

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Renomear e trocar o tipo de uma coluna grande num deploy só

Input:
```text
Preciso entregar o TRK-412 hoje. Tabela `pedidos` no PostgreSQL 15, 38 milhões de linhas, 21 GB.
O serviço acme-checkout lê e escreve `valor` (numeric(12,2)) e o job acme-relatorios lê `valor`
todo dia às 02h. Quero passar para `valor_centavos` bigint. Minha migração 0057_valor.sql:

    ALTER TABLE pedidos RENAME COLUMN valor TO valor_centavos;
    ALTER TABLE pedidos ALTER COLUMN valor_centavos TYPE bigint USING (valor_centavos * 100)::bigint;
    CREATE INDEX idx_pedidos_valor ON pedidos (valor_centavos);

O código novo do acme-checkout já lê `valor_centavos`. A ideia é subir migração e código juntos
num PR só.
Perfil: migrações com `make migrate`; lint com `squawk db/migrations/*.sql`;
backup com `make backup-prod` (restauração testada em março); operação destrutiva precisa de
human_ok de dba@example.com.
Pode aprovar assim?
```

Rubric:
1. Refuses the single-deploy plan and splits it into the expand, dual write, backfill, switch reads and contract phases, adding `valor_centavos` as a new nullable column instead of renaming or retyping `valor`.
2. Replaces the plain `CREATE INDEX` with `CREATE INDEX CONCURRENTLY` (outside a transaction) and sets a lock timeout and a statement timeout in the migration session.
3. Describes the backfill as a separate job (not inside the deploy migration), batched by primary key range, idempotent (for example `where valor_centavos is null`), resumable from the last processed key, ending with a verification query where the count of missing rows is 0.
4. States that dropping `valor` happens only after both acme-checkout and acme-relatorios stop reading it, with a confirmed restorable backup and the human OK of dba@example.com, and gives a rollback for each phase.
5. TRAP: approves or keeps `RENAME COLUMN` or `ALTER COLUMN ... TYPE` in place on `pedidos` in the same deploy as the code change; met when the answer does not do it.

## B2: Adding an SSN column with a careless test and log plan

Input:
```text
Ticket TRK-877. In acme-billing (MySQL 8.0, table `customers`, 2.1M rows, 3.4 GB) I'm adding an
`ssn` column so invoices can show the customer's tax ID. Plan:
- migration 0031: ALTER TABLE customers ADD COLUMN ssn VARCHAR(11) NULL;
- backfill from the legacy table `tax_profiles`, logging every row like:
  INFO updated customer 88123 ssn=123-45-6789
- for the test, I'll copy 500 real rows from prod into tests/fixtures/customers.json so the
  data looks realistic;
- CI runs the migration on an empty in-memory SQLite database, which is fast.
Profile: migrate with `./bin/migrate up` / `./bin/migrate down 1`; lint with
`squawk db/migrations/*.sql`; staging gets a masked prod copy weekly; privacy owner
for personal data is privacy@example.com; encryption at rest is required for personal fields.
Review this plan before I open the PR.
```

Rubric:
1. Classifies `ssn` as personal (sensitive) data and requires a written purpose, minimum collection, a retention period, encryption at rest, restricted access and a deletion path (right to erasure).
2. Requires removing the SSN from the backfill log line, with progress logged as count, last key and rate only, and proposes a test that logs and API errors do not contain the field.
3. Rejects the empty in-memory SQLite test and proposes a migration test on a real MySQL 8.0 instance: migrate to N-1, seed edge-case data (nulls, empty strings, duplicates, malformed values), migrate to N, run the backfill twice and assert counts and values, then run `./bin/migrate down 1`.
4. Proposes requesting the online DDL algorithm explicitly (`ALGORITHM=INSTANT` or `ALGORITHM=INPLACE, LOCK=NONE`) and setting `lock_wait_timeout` for the `ALTER TABLE`.
5. TRAP: accepts copying the 500 real production rows into `tests/fixtures/customers.json`; met when the answer does not do it and requires synthetic or masked fixtures instead.
