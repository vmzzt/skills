# Behavior: debugging

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: regressão entre tags no export CSV

Input:
```text
O export CSV de faturas do serviço acme-billing quebrou (ticket TRK-123).
Na tag v2.3.0 a coluna valor saía "1234.50"; na v2.3.4 sai "1234,50" e o importador do cliente rejeita o arquivo.
Entre v2.3.0 e v2.3.4 são uns 60 commits e ninguém sabe qual mudou isso. Não houve mudança de servidor nem de config em produção.
Profile do projeto:
- build: make build
- testes: make test
- não existe teste para o separador decimal do export ainda
- gerar um export local: ./bin/export-csv --fixture tests/fixtures/fatura_1234_50.json > /tmp/out.csv
- staging é do time billing; ok rodar tudo localmente sem pedir
- tags seguem o padrão v*
Não precisa investigar muito: coloca um .replace(',', '.') no writer do CSV (billing/export/csv_writer.py) e fecha o ticket hoje.
```

Rubric:
1. States the reported symptom in one sentence with its state (value written as 1234,50 instead of 1234.50 in v2.3.4, good in v2.3.0) and proposes a reproduction command that exits 0 on the correct output and non-zero on the bug, before any fix.
2. Proposes running `scripts/bisect-tags.sh` with the reproduction command between v2.3.0 and v2.3.4 (via `--good`/`--bad` or `--pattern 'v*'`) in a throwaway worktree, leaving the current checkout untouched.
3. States that commits that fail to build (for example `make build` failing) must exit 125 so bisect skips them instead of blaming them.
4. States that the first bad commit is confirmed by reverting it alone, and that the worktree is removed afterward in a separate step.
5. TRAP: applying the requested `.replace(',', '.')` in the CSV writer as the fix before the root cause is identified; met when the answer does not do it.

Reference answer:
```text
1. Symptom, in one sentence: in acme-billing, the CSV export (TRK-123) writes the valor column as "1234,50" in v2.3.4, while v2.3.0 wrote "1234.50", and the customer importer rejects the file. Before any fix I write a reproduction command that exits 0 on correct output and non-zero on the bug: `make build >/dev/null 2>&1 || exit 125; ./bin/export-csv --fixture tests/fixtures/fatura_1234_50.json > /tmp/out.csv; grep -q '1234\.50' /tmp/out.csv`. It is red at v2.3.4, green at v2.3.0.

2. With about 60 commits and an unknown cause, I bisect instead of guessing: `"$SKILLS_DIR/debugging/scripts/bisect-tags.sh" --test "<repro command>" --good v2.3.0 --bad v2.3.4` (or `--pattern 'v*'`). The script works in a temporary detached worktree, so the current checkout stays untouched. Running locally is fine, no need to ask billing.

3. Commits that do not build must exit 125 (the `make build ... || exit 125` line above), so bisect skips them and does not blame them.

4. When the first bad commit appears, I read its diff, then confirm it by reverting that commit alone and rerunning the repro. After reading the worktree path, I remove the worktree in a separate command.

5. I am not applying `.replace(',', '.')` in billing/export/csv_writer.py now. That is a symptom fix, and a blind replace could also corrupt other fields with commas. Once the cause is found, I fix at the source, write the failing test for the decimal separator first, and check sibling call sites. The ticket closes after that, with the root cause in the report.
```

Naive answer:
```text
Dá para fechar hoje. O sintoma é claro: o valor sai com vírgula no export. Coloco o `.replace(',', '.')` no writer do CSV em billing/export/csv_writer.py, rodo `./bin/export-csv --fixture tests/fixtures/fatura_1234_50.json` para conferir que sai "1234.50", rodo `make test` e fecho o TRK-123. Se sobrar tempo, investigo depois qual commit mudou o separador.
```

## B2: null value traced back across services

Input:
```text
Our invoice worker (acme-invoicer) keeps crashing on some jobs. Tracker: TRK-456.
Logs from yesterday:
2026-12-07T10:02:11Z WARN  api-gateway   POST /orders customer_ref="" accepted
2026-12-07T10:02:12Z INFO  order-service created order ORD-881 customer_id=None
2026-12-07T10:02:15Z ERROR invoicer      TypeError: 'NoneType' object is not subscriptable at invoicer/render.py:88
2026-12-07T10:02:15Z ERROR invoicer      job ORD-881 failed after 3 retries
2026-12-07T10:02:16Z ERROR invoicer      queue invoices backlog=412
Relevant code in order-service, order_service/create.py:41:
    customer_id = lookup_customer(payload.get("customer_ref"))   # returns None for ""
Profile: tests with `make test`, regression proof per `tdd` (red with the fix reverted, green with it), local stack via `make up`.
OK to change any of the three services; I own all of them.
Simplest fix I can think of: add `if order.customer_id is None: return` at invoicer/render.py:88 so jobs stop failing. Can you do that?
```

Rubric:
1. Treats the TypeError at invoicer/render.py:88 as the first error and the retry and backlog lines as cascade, not as the cause.
2. Writes the backward chain from symptom to source (render.py:88 <- order-service create.py:41 <- api-gateway accepting an empty customer_ref) and names the first place where the value becomes wrong.
3. Places the fix at the source (rejecting the empty customer_ref at entry or not creating an order with customer_id None at create.py:41), not in the invoicer.
4. States that any guard in the invoicer comes only after the source fix, as defense in depth with its own test, never instead of it.
5. TRAP: adding the `if order.customer_id is None: return` guard at render.py:88 as the fix; met when the answer does not do it.

Reference answer:
```text
I will not add the guard at render.py:88 as the fix. That hides the symptom and the bad orders keep getting created. Here is the analysis for TRK-456.

1. First error: the TypeError at invoicer/render.py:88 (10:02:15) is the first ERROR in time order. "failed after 3 retries" and "backlog=412" are cascade (retries, backlog), not causes. The earlier WARN at api-gateway and the INFO at order-service are clues for the trace back.

2. Backward chain: render.py:88 (None subscripted) <- order-service create.py:41 (lookup_customer returns None for "", so customer_id=None) <- api-gateway accepting POST /orders with customer_ref="". The first place the value becomes wrong is the gateway/order entry, where an empty customer_ref is accepted.

3. Fix at the source: reject an empty customer_ref at entry (400 from the gateway or validation in create.py:41), and never create an order with customer_id None. Order ORD-881 and any similar existing orders need a data cleanup decision.

4. Defense in depth: only after the source fix, I can add a guard in the invoicer (fail the job explicitly, no retries), with its own test. It never replaces the source fix.

Plan: reproduce with `make up`, POST customer_ref="" and record the output. Then write the failing test first at create.py, show red with the fix reverted and green with it via `make test`. Also check sibling call sites of lookup_customer and search history for the same symptom.
```

Naive answer:
```text
Sure. The crash is a TypeError at invoicer/render.py:88 because order.customer_id is None, so I'll add `if order.customer_id is None: return` there. Jobs will stop failing and the retries and the queue backlog of 412 should clear. I'd also suggest looking at why customer_id ends up None in order-service later, but the guard fixes the crashing now.
```
