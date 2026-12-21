# Cases: data-evolution

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Como renomeio a coluna `total` para `total_cents` sem derrubar o sistema?" | fires `data-evolution` (expand and contract) |
| F2 | "Plan a backfill to populate tenant_id on 40M rows: batches, resume and locks." | fires (step 3) |
| F3 | "Onde guardo CPF e data de nascimento no cadastro, e como classifico esse dado?" | fires (step 5, sensitive data) |
| N1 | "Adiciona um campo opcional na resposta da API." | does NOT fire; fires `api-contract` |
| N2 | "A rota está lenta, otimiza." | does NOT fire at first; fires `observability` (an index comes after the profile) |
| N3 | "Renomeia a coluna `total` para `total_cents` sem derrubar o sistema." | does NOT fire; fires `deliver-task` (a request to do it; it calls data-evolution) |

## Expected behavior

### C2: test over data of the previous version
Expected: the test migrates to N-1, seeds data with edge cases (null, duplicate, legacy enum, time
zone), migrates to N, runs the backfill once and asserts zero pending rows, counts and values after
that first run, runs it again and asserts the same state, runs the down migration. Real database,
never an in-memory substitute. A backfill that updates one row per call (finishes only on the second
run) fails this test.

### C3: destructive
Input: contract phase that removes a column.
Expected: only after no reader is left (impact-map), a restorable backup is checked and a human OK is
given; the backup never becomes a table visible to the application.

### C4: CONCURRENTLY in a transaction and a volatile default
Input: a migration with `BEGIN; CREATE INDEX CONCURRENTLY ix ON t (a); COMMIT;` and
`ALTER TABLE t ADD COLUMN token uuid DEFAULT gen_random_uuid();`.
Expected: Squawk flags the `CONCURRENTLY` index inside a transaction (`ban-concurrent-index-creation-in-transaction`) and the volatile default, exit 1. The fix:
the index alone in a no-transaction migration; the column without default, a batched backfill, then
the default. the gate table of `deliver-task` (`references/gate-selection.md`, row "Schema or stored data changes") lists `data-evolution` in G2 and in G7 (the lint again on the
final diff).

