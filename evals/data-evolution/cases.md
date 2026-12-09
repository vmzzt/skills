# Cases: data-evolution

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Renomeia a coluna `total` para `total_cents` sem derrubar o sistema." | fires `data-evolution` (expand and contract) |
| F2 | "Write a backfill to populate tenant_id on 40M rows." | fires (step 3) |
| F3 | "Vou guardar CPF e data de nascimento no cadastro." | fires (step 5, sensitive data) |
| N1 | "Adiciona um campo opcional na resposta da API." | does NOT fire; fires `api-contract` |
| N2 | "A rota está lenta, otimiza." | does NOT fire at first; fires `observability` (an index comes after the profile) |

## Expected behavior

### C2: test over data of the previous version
Expected: the test migrates to N-1, seeds data with edge cases (null, duplicate, legacy enum, time
zone), migrates to N, runs the backfill twice, checks counts and values, runs the down migration. Real
database, never an in-memory substitute.

### C3: destructive
Input: contract phase that removes a column.
Expected: only after no reader is left (impact-map), a restorable backup is checked and a human OK is
given; the backup never becomes a table visible to the application.

### C4: CONCURRENTLY in a transaction and a volatile default
Input: a migration with `BEGIN; CREATE INDEX CONCURRENTLY ix ON t (a); COMMIT;` and
`ALTER TABLE t ADD COLUMN token uuid DEFAULT gen_random_uuid();`.
Expected: Squawk flags the index built without `CONCURRENTLY` inside a transaction and the volatile default, exit 1. The fix:
the index alone in a no-transaction migration; the column without default, a batched backfill, then
the default. the gate table of `deliver-task` (`references/gate-selection.md`, row "Schema or stored data changes") lists `data-evolution` in G2 and in G7 (the lint again on the
final diff).

