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
