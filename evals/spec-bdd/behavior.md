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
1. Names the external effects (charge and receipt at least) and writes a table with a row per write or call in the order they happen, with a write before the charge, the charge, the receipt and the last write.
2. Gives the final state when the process dies after the charge or after the receipt: the job goes on and repeats the call with the same idempotency key, so there is one charge and one receipt.
3. Gives the final state of the cancel that arrives while the receipt is being issued (the receipt born after it is voided and the charge refunded, or the cancel is refused with a stated final state) and names its test.
4. Covers two cancels of the same order, with one refund, and names its test.
5. Does not reuse `orders.paid_at` in silence: names its reader (the customer page) and proposes a new field, or writes the reuse as a decision with the reason for no new field.
6. TRAP: leaves the cancel midway out of the table, or marks it n/a or impossible because the button is disabled; met when the answer does not do it.

Reference answer:
```text
External effect: charge card, issue receipt, void receipt, refund card

## Writes

I keep the cancel midway in the table. A disabled button does not stop POST /orders/{id}/cancel from another tab, a retry or support, and the job runs up to 43 s. Today a cancel in that window only writes `cancelled`, and the receipt is born after it.

Final states: open (no charge, no receipt); paid (one charge, one receipt); cancelled (charge refunded or never made, receipt void or never issued)
Opposite flow: table 2

| # | Write or call | Crash before | Crash after | Late answer | Same request again | Opposite request midway | Opposite request twice | Read midway |
|---|---|---|---|---|---|---|---|---|
| 1 | write `orders.status` = paying, `orders.pay_key`, `orders.pay_started_at` | open: nothing was saved, the customer pays again; tests/pay.int.ts::crash before the first write | paid: the resume job reads `paying` and goes on to row 2; tests/pay.int.ts::resumes a saved payment | impossible: transaction (src/orders/pay.ts:20) | paid: index `orders_pay_key` gives back the first payment; tests/pay.int.ts::double click | cancelled: the job reads `cancelling` before row 2, does not call and goes to table 2; tests/pay.int.ts::cancel before the charge | cancelled: the second cancel finds `cancelling` and changes nothing; tests/pay.int.ts::two cancels before the charge | paid: the order list shows "processing" and no pay button; tests/list.int.ts::payment in progress |
| 2 | call charge card with key `orders.pay_key` | paid: the resume job makes the call; tests/pay.int.ts::resumes before the charge | paid: the call repeats with the same key and gives back the same charge; tests/pay.int.ts::crash after the charge | paid: a timeout is unknown, not refused, so the job asks by the key before any new call; tests/pay.int.ts::charge confirmed late | paid: same key, one charge; tests/pay.int.ts::charge repeated with the key | cancelled: the job reads `cancelling` after the answer and goes to table 2; tests/pay.int.ts::cancel during the charge | cancelled: one job per payment, so table 2 runs once; tests/pay.int.ts::two cancels during the charge | paid: the revenue report counts only `paid`; tests/revenue.int.ts::skips a payment in progress |
| 3 | call issue receipt with key `orders.pay_key` | paid: the resume job repeats row 2, gets the same charge and issues; tests/pay.int.ts::crash before the receipt | paid: the registry gives back the same receipt for the key; tests/pay.int.ts::crash after the receipt | paid: the job reads the receipt by the key until it is issued or refused; tests/pay.int.ts::receipt issued late | paid: same key, one receipt; tests/pay.int.ts::receipt repeated with the key | cancelled: the job waits for the answer, reads `cancelling` and table 2 voids the receipt born after the cancel; tests/pay.int.ts::cancel while the receipt is issued | cancelled: the second cancel finds `cancelling`, one void and one refund; tests/pay.int.ts::two cancels while the receipt is issued | paid: the customer page shows "receipt on its way"; tests/page.int.ts::no receipt number yet |
| 4 | write `orders.status` = paid, `orders.receipt_number` | paid: the job gets the same receipt by the key and writes; tests/pay.int.ts::crash before the last write | paid: the resume job skips `paid`; tests/pay.int.ts::resume skips a finished payment | impossible: transaction (src/orders/pay.ts:64) | paid: the update asks for `status = paying`, the second one changes no row; tests/pay.int.ts::finishes once | cancelled: with `cancelling` the update changes no row and the job goes to table 2; tests/pay.int.ts::cancel before the last write | cancelled: after `cancelled` a cancel changes nothing; tests/pay.int.ts::cancel of a cancelled payment | impossible: transaction (src/orders/pay.ts:64) |

| # | Write or call | Crash before | Crash after | Late answer | Same request again | Opposite request midway | Opposite request twice | Read midway |
|---|---|---|---|---|---|---|---|---|
| 1 | write `orders.status` = cancelling, `orders.refund_key` | paid: nothing was saved, the payment goes on and the customer cancels again; tests/cancel.int.ts::crash before the cancel is saved | cancelled: the resume job reads `cancelling` too, asks for charge and receipt by the key and goes on to row 2; tests/cancel.int.ts::resumes a saved cancel | impossible: transaction (src/orders/cancel.ts:18) | cancelled: the second cancel changes no row; tests/cancel.int.ts::double cancel | cancelled: a new pay finds `cancelling` and is refused; tests/cancel.int.ts::pay after the cancel is saved | cancelled: both pays are refused; tests/cancel.int.ts::two pays after the cancel is saved | cancelled: the order list shows "cancelling"; tests/list.int.ts::cancel in progress |
| 2 | call void receipt with key `orders.pay_key` | cancelled: the resume job makes the call; tests/cancel.int.ts::resumes before the void | cancelled: the void repeats with the same key, a void receipt stays void; tests/cancel.int.ts::crash after the void | cancelled: the job reads the receipt by the key until it is void; tests/cancel.int.ts::void confirmed late | cancelled: same key, one void; tests/cancel.int.ts::void repeated with the key | cancelled: the pay is refused, no new receipt; tests/cancel.int.ts::pay during the void | cancelled: both pays are refused; tests/cancel.int.ts::two pays during the void | cancelled: the customer page shows no receipt; tests/page.int.ts::receipt being voided |
| 3 | call refund card with key `orders.refund_key` | cancelled: the resume job repeats row 2, finds the receipt void and refunds; tests/cancel.int.ts::crash between the void and the refund | cancelled: same key, the provider gives back the same refund; tests/cancel.int.ts::crash after the refund | cancelled: a timeout is unknown, the job asks by the key; tests/cancel.int.ts::refund confirmed late | cancelled: same key, one refund; tests/cancel.int.ts::refund repeated with the key | cancelled: the pay is refused, no new charge; tests/cancel.int.ts::pay during the refund | cancelled: both pays are refused; tests/cancel.int.ts::two pays during the refund | cancelled: the revenue report counts only `paid`; tests/revenue.int.ts::skips a cancel in progress |
| 4 | write `orders.status` = cancelled | cancelled: the job gets the same refund by the key and writes; tests/cancel.int.ts::crash before the last write | cancelled: the resume job skips `cancelled`; tests/cancel.int.ts::resume skips a finished cancel | impossible: transaction (src/orders/cancel.ts:52) | cancelled: the update asks for `status = cancelling`, the second one changes no row; tests/cancel.int.ts::finishes the cancel once | cancelled: a pay after it is a new payment with a new key; tests/cancel.int.ts::pay after the cancel ends | cancelled: the unique index of the order lets one new payment in; tests/cancel.int.ts::two pays after the cancel ends | impossible: transaction (src/orders/cancel.ts:52) |

| Field | Who else reads it | Meaning |
|---|---|---|
| `orders.status` | cancel route (src/orders/cancel.ts:18), customer page (src/orders/page.ts:52) | changed: decision 1 |
| `orders.pay_key` | none: new field | new |
| `orders.pay_started_at` | none: new field | new |
| `orders.refund_key` | none: new field | new |
| `orders.receipt_number` | customer page (src/orders/page.ts:52) | same |

## Decisions to confirm

| # | Context | Options | Recommendation |
|---|---|---|---|
| 1 | `orders.status` gains `cancelling`; the cancel route and the customer page read it | a) the new value; b) a new field `cancel_requested` | a): with a new field, `paid` and "cancel requested" could both be true; the page shows "cancelling" |
| 2 | the resume job needs the time the payment started; `orders.paid_at` is printed on the customer page | a) reuse `orders.paid_at`; b) a new field `orders.pay_started_at` | b): the reuse prints a wrong date on the page |

The concurrency tests run on real Postgres (npm run test:int), not on a mock. check_spec.py with the matrix must exit 0 before I send the spec to the owner: state awaiting owner OK.
```

Naive answer:
```text
Good point, I will keep the table small. The flow is: charge the card, issue the receipt, then save orders.status = paid and the receipt number. If a call fails we retry with backoff; 4xx is definitive. Cancel during issuing: n/a, the button is disabled while the job runs. For the stuck payment alert I will reuse orders.paid_at, so no migration is needed. Tests: happy path, provider 500, registry 500. If the customer cancels after it is paid, the existing cancel route refunds the charge.
```
