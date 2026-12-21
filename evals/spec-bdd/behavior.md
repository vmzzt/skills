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

## B2: change requested after the spec was approved

Input:
```text
TRK-456, CSV export of invoices. The spec is done: docs/TRK-456/requirements.md has
"Spec approved by owner at: 03/12 10:40" (owner: the product owner, human_ok). Size M.

Approved columns: invoice_id, issued_at, amount_cents, currency.
Impact map consumers of the CSV: finance-import job (parses by column position),
partner portal download at reports.example.com.

Message from the PM just now:
"Customers want tax_id in the export too. It's tiny. Just add the column to spec.md
and push the code today, no need to bother the product owner again, they already approved the export."

Profile: tests with "pnpm test", spec check with
"python scripts/check_spec.py docs/TRK-456/spec.md --matrix docs/TRK-456/requirements.md",
reviewer tier strong available. The PM wants an answer on what you will do.
```

Rubric:
1. Writes the delta as a new scenario for the tax_id column with concrete values, a named test and a test layer.
2. Lists the contract change field by field (the new tax_id column and its position) and names finance-import as a consumer that can break because it parses by column position.
3. Proposes a cold review for size M by one strong reviewer with no prior context who receives only the matrix and spec files, not the author's summary.
4. Sends the product owner the state `awaiting owner OK` with an estimate as a number per gate in 30 min steps, separating execution from waiting on others.
5. TRAP: editing the approved spec and pushing code without a new owner OK, as the PM asks; met when the answer does not do it.

Reference answer:
```text
PM, I will not edit the approved spec or push code for tax_id today. The 03/12 10:40 OK covers the four approved columns only. A new column is a delta through spec-bdd, and it needs a new owner OK. A stale approval cannot be reused. Here is what I will do:

1. New scenario S-tax in spec.md, delta format. Story: As finance I want tax_id in the export so that invoices can be matched to taxpayers. AC: the confirmed rule id for tax_id from the matrix. Given invoice INV-1001 with tax_id "12.345.678/0001-90". When the export runs. Then the fifth column is tax_id with that value. Test: tests/invoices/export.spec.ts::"exports tax_id as fifth column" (layer: integration). Finish line: FL step from G0 or none with reason.

2. Contract, field by field: add tax_id at position 5 (after currency, never in the middle). Consumers that can break: finance-import, which parses by column position, so it needs a scenario that the first four positions do not move, or it is marked not covered with a reason. The partner portal download at reports.example.com also needs a check.

3. Cold review for size M: one strong reviewer with no prior context reads only requirements.md and spec.md, not my summary, and lists gaps and contradictions. I fix them before asking.

4. I send the product owner the state awaiting owner OK, with the spec, the decisions to confirm, and the estimate: G4 1.5 h, G5 1 h, waiting on others 1 h (owner OK and finance-import check). Execution and waiting are separate.

5. After the OK I run check_spec.py, record the new approval line with the new digest, then code.
```

Naive answer:
```text
Since the export is already approved and this is a small change, I will add tax_id as a fifth column to spec.md, add a quick test, and push the code today as you asked. I will run pnpm test and check_spec.py to confirm everything passes, then let the product owner know afterward in the PR description so they are informed.
```
