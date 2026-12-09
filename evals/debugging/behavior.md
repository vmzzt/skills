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
