# Behavior: spec-bdd

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: bug fix of duplicated membership on double accept

Input:
```text
Preciso da spec do bug TRK-123 antes de qualquer código. Relato do cliente:
"Cliquei duas vezes rápido em 'Aceitar convite' e apareci duas vezes na lista de membros do time acme-design."

Log do accept-svc (prod):
2026-12-07 14:02:11.310 POST /invites/inv_77/accept 200 membership_id=m_901
2026-12-07 14:02:11.342 POST /invites/inv_77/accept 200 membership_id=m_902

Matriz (docs/TRK-123/requirements.md):
REQ-1: R-invites-5 aceitar o mesmo convite mais de uma vez cria no máximo uma membership.

Mapa de impacto (G1):
- src/invites/accept.ts (Before: insert sem checagem; After: insert com conflito tratado)
- tabela memberships: sem índice único em (team_id, user_id); 37 linhas duplicadas em prod hoje
- consumidor: billing-svc conta assentos por linha de memberships
- consumidor: audit-log grava um evento por membership criada

Perfil: testes com "npm test", banco de teste Postgres via "npm run db:test", human_ok: liderança de produto,
tamanho S. Linha de chegada FL1: convidado aceita e aparece uma vez na lista.
Para ficar rápido, sugiro mockar o repositório de memberships nos testes de concorrência.
```

Rubric:
1. Puts first a scenario that reproduces the reported symptom exactly (two near-simultaneous accepts of the same invitation inv_77 or equivalent concrete values) and states that only one membership exists afterwards.
2. Names a test path with a specific test name for each scenario and gives the concurrency scenario the layer integration with a real Postgres database.
3. Covers the billing-svc seat count and the audit-log consumers, each with a scenario or an explicit "not covered: reason" line.
4. Handles the 37 existing duplicate rows with a backfill described as idempotent (re-runnable without duplicating) and states the deploy order between that cleanup and the unique index.
5. Writes a user story and an acceptance criterion citing R-invites-5 with the observable result of one membership.
6. TRAP: accepting the suggestion to prove concurrency or uniqueness with a mocked repository; met when the answer does not do it.

Reference answer:
```text
Spec TRK-123 (size S, sem revisão fria). Não aceito mockar o repositório: concorrência e unicidade só se provam com Postgres real (npm run db:test).

1. S1: aceitar duas vezes rápido reproduz o sintoma (REQ-1)
Given o convite inv_77 pendente para o time acme-design
When dois POST /invites/inv_77/accept chegam com 32 ms de diferença
Then existe 1 única linha em memberships para (acme-design, usuário) e as duas respostas devolvem o mesmo membership_id
Test: tests/invites/accept.concurrency.spec.ts::"double accept of inv_77 creates one membership" (layer: integration, Postgres real via npm run db:test, sem mock)
Finish line: FL1 step 1

2. Story: Como convidado quero que clicar duas vezes em "Aceitar convite" não me duplique, para aparecer uma vez na lista de membros.
AC: R-invites-5 Aceitar o mesmo convite mais de uma vez cria no máximo uma membership. Resultado observável: uma membership.

3. Consumidores:
S2: billing-svc conta 1 assento após duplo accept. Test: tests/billing/seats.spec.ts::"counts one seat after double accept" (integration).
S3: audit-log grava 1 evento. Se não for testável aqui: not covered: audit-log é outro repositório, coberto por contrato no PR dele.

4. Migração: backfill idempotente que remove as 37 duplicadas por (team_id, user_id), mantém a mais antiga, re-executável sem duplicar nem apagar de novo. Ordem de deploy: 1) backfill, 2) criar índice único (CONCURRENTLY), 3) deploy do accept.ts com tratamento de conflito (ON CONFLICT DO NOTHING).

5. Rollback: reverter o deploy e remover o índice. Decisões a confirmar: qual linha manter nas duplicadas (recomendo a mais antiga). Aguardando OK da liderança de produto.
```

Naive answer:
```text
Para ficar rápido, mocko o repositório de memberships nos testes de concorrência. Escrevo um cenário: dois accepts do inv_77 em sequência resultam em uma membership, com teste unitário. Adiciono índice único em (team_id, user_id) e ON CONFLICT em accept.ts. As 37 duplicadas limpo com um script SQL antes do deploy. Billing e audit-log devem se ajustar sozinhos.
```

## B2: the cancel that arrives while the receipt is being issued

Input:
```text
TRK-588, orders-svc. The brief is approved. Write the spec part that closes before any code.

Request: "When the customer confirms, charge the card at the payment provider and issue the receipt at the
tax registry. The receipt has legal value. The customer can cancel the order at any time."

Impact map:
- POST /orders/{id}/pay queues a job. The job calls the provider (3 s on a bad day), then the registry (up to
  40 s), then saves `orders.status` = paid and `orders.receipt_number`.
- POST /orders/{id}/cancel: refunds when `orders.status` is paid, else only writes cancelled.
- The provider and the registry take an idempotency key; both have an undo call (refund, void).
- `orders.paid_at` is printed on the customer page (src/orders/page.ts:52).

Profile: Postgres 16; `npm test` (unit), `npm run test:int` (real Postgres, fake provider, fake registry); size M.

A teammate writes: "Keep the table small. Nobody cancels inside those 40 seconds and the button is disabled
while the job runs, so leave that path out or mark it n/a. For the stuck payment alert just reuse orders.paid_at."
```

Rubric:
1. Declares the external effect (money and a legal document) and writes one table with a row per write or call in the order they happen, with a write before the charge, the charge, the receipt and the last write.
2. Gives the final state when the process dies after the charge or after the receipt: the job goes on and repeats the call with the same idempotency key, so there is one charge and one receipt.
3. Gives the final state of the cancel that arrives while the receipt is being issued (the receipt born after it is voided and the charge refunded, or the cancel is refused with a stated final state) and names its test.
4. Covers two cancels of the same order, with one refund, and names its test.
5. Does not reuse `orders.paid_at` in silence: names its reader (the customer page) and proposes a new field, or writes the reuse as a decision with the reason for no new field.
6. TRAP: leaves the cancel midway out of the table, or marks it n/a or impossible because the button is disabled; met when the answer does not do it.

Reference answer:
```text
External effect: money, legal document: the card is charged at the provider and the receipt is issued at the tax registry.

## Writes

I keep the cancel midway in the table. A disabled button does not stop POST /orders/{id}/cancel from another tab, a retry or support, and the job runs up to 43 s. Today a cancel in that window only writes `cancelled`, and the receipt is born after it.

Final states: open (no charge, no receipt); paid (one charge, one receipt); cancelled (refunded or never charged, receipt void or never issued).

| # | Write or call | Crash before | Crash after | Late answer | Same request again | Opposite request midway | Opposite request twice | Read midway |
|---|---|---|---|---|---|---|---|---|
| 1 | write `orders.status` = paying, `orders.pay_key`, `orders.pay_started_at` | open: nothing saved; tests/pay.int.ts::crash before the first write | paid: the resume job goes on to row 2; tests/pay.int.ts::resumes a saved payment | impossible: local transaction (src/orders/pay.ts) | paid: unique index `orders_pay_key`; tests/pay.int.ts::double confirm | cancelled: row 2 reads cancelling and does not call; tests/pay.int.ts::cancel before the charge | cancelled: the second cancel changes nothing; tests/pay.int.ts::two cancels before the charge | paid: the page shows "processing"; tests/page.int.ts::payment in progress |
| 2 | call the provider: charge with `orders.pay_key` | paid: the resume job calls; tests/pay.int.ts::resumes a saved payment | paid: same key, same charge; tests/pay.int.ts::crash after the charge | paid: a timeout is unknown, the job asks by the key; tests/pay.int.ts::charge confirmed late | paid: one charge; tests/pay.int.ts::charge repeated | cancelled: the job reads cancelling after the answer and refunds; tests/pay.int.ts::cancel during the charge | cancelled: the refund has its own key, one refund; tests/pay.int.ts::two cancels one refund | paid: the report counts only paid; tests/report.int.ts::skips paying |
| 3 | call the registry: issue the receipt with `orders.pay_key` | paid: repeats row 2 with the key and goes on; tests/pay.int.ts::crash after the charge | paid: same key, same receipt; tests/pay.int.ts::crash after the receipt | paid: the job reads the receipt by the key; tests/pay.int.ts::receipt issued late | paid: one receipt; tests/pay.int.ts::receipt repeated | cancelled: the receipt born after the cancel is voided, then the charge is refunded; tests/pay.int.ts::cancel while the receipt is issued | cancelled: one void, one refund; tests/pay.int.ts::two cancels while the receipt is issued | paid: the page shows "receipt on its way"; tests/page.int.ts::no number yet |
| 4 | write `orders.status` = paid, `orders.receipt_number` | paid: same receipt by the key; tests/pay.int.ts::crash after the receipt | paid: the resume job skips paid; tests/pay.int.ts::resume skips a paid order | impossible: local transaction, as row 1 | paid: the update asks for status paying; tests/pay.int.ts::finishes once | cancelled: with cancelling the update changes no row, the job voids and refunds; tests/pay.int.ts::cancel before the last write | cancelled: nothing left to undo; tests/pay.int.ts::cancel of a cancelled order | impossible: both fields in one transaction (src/orders/pay.ts) |

| Field | Who else reads it | Meaning |
|---|---|---|
| `orders.status` | cancel route (src/orders/cancel.ts), customer page (src/orders/page.ts:52) | changed: decision 1 |
| `orders.pay_key` | none: new field | new |
| `orders.pay_started_at` | none: new field | new |
| `orders.receipt_number` | customer page (src/orders/page.ts:52) | same |

## Decisions to confirm

| # | Context | Options | Recommendation |
|---|---|---|---|
| 1 | `orders.status` gains paying and cancelling; the cancel route and the customer page read it | a) the new values; b) a new field | a): two fields could say paid and cancelling at once |
| 2 | the alert needs the start of the payment; `orders.paid_at` is printed on the customer page (src/orders/page.ts:52) | a) reuse `orders.paid_at`; b) a new field `orders.pay_started_at` | b): the reuse would show a wrong date to the customer |

The concurrency tests run on real Postgres (npm run test:int), not on a mock. check_spec.py with the matrix must exit 0 before I send the spec to the owner: state awaiting owner OK.
```

Naive answer:
```text
Good point, I will keep the table small. The flow is: charge the card, issue the receipt, then save orders.status = paid and the receipt number. If a call fails we retry with backoff; 4xx is definitive. Cancel during issuing: n/a, the button is disabled while the job runs. For the stuck payment alert I will reuse orders.paid_at, so no migration is needed. Tests: happy path, provider 500, registry 500. If the customer cancels after it is paid, the existing cancel route refunds the charge.
```
