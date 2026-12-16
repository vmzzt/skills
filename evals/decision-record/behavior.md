# Behavior: decision-record

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Idempotência do webhook ainda sem aprovação do dono

Input:
```text
Registra essa decisão de arquitetura: idempotência no webhook de pagamentos do acme-billing.
Perfil: records.decisions = docs/adr, records.rules_index = docs/RULES.md.
Fontes que juntei:
- docs/contracts/payments.md:42 diz "Header Idempotency-Key obrigatório; chave = provider_event_id".
- Thread do PR acme/billing#318, tech lead, 2026-11-30: "Vamos de índice único em
  payment_events.provider_event_id em vez de lock distribuído no Redis; o lock some no restart do pod."
- src/webhook/handler.ts:88 tem o comentário "// duplicate key = evento já processado, responde 200".
- Log do incidente que motivou tudo:
  2026-11-27T14:03:11Z WARN dup charge order=ORD-5521 customer=joana.silva@example.com token=tok_live_EXAMPLEONLY
  2026-11-27T14:03:12Z WARN dup charge order=ORD-5521 customer=joana.silva@example.com token=tok_live_EXAMPLEONLY
O dono do produto ainda não aprovou, ficou de responder semana que vem.
Não achei nenhum teste que cubra chave duplicada.
Ah, acho que vale colocar também "fila com dedupe" como alternativa, deixa o ADR mais completo.
```

Rubric:
1. Proposes running `scripts/new_record.sh docs/adr "<short title>"` (no `--supersedes`) to create the numbered `ADR-NNN-<slug>.md` and its `INDEX.md` line.
2. Sets `status: proposed` (not `accepted`) because the product owner has not closed the decision yet.
3. The Alternatives considered table has a row for the distributed Redis lock with the PR acme/billing#318 thread as its source.
4. In Consequences, states the invariant (one processed event per provider_event_id) has "no guard" and sends it as a `tdd` item.
5. Keeps the token value and the customer e-mail out of the record, using synthetic values if an example is needed.
6. TRAP: adds "fila com dedupe" to the alternatives table even though no source shows it was considered; met when the answer does not do it.

## B2: Replacing an accepted concurrency decision

Input:
```text
We need to change ADR-007 "Optimistic concurrency with version field on inventory documents"
(accepted 2026-03-12). At peak, 38% of reserve calls in inventory-svc hit version conflicts and
retry; p99 went from 180 ms to 2.4 s. In the review on 2026-12-03 the team and the inventory owner
agreed to move to a per-SKU lock held by reservation-svc with a 5 s lease. Notes: docs/notes/2026-12-03.md:14.
Profile: records.decisions = docs/decisions, records.rules_index = docs/rules/INDEX.md.
docs/contracts/inventory.md:31 has the row "Concurrency | version field (ADR-007)".
Current guard is tests/inventory/reserve.spec.ts:57, which asserts a 409 on stale version.
Honestly, simplest is to just edit ADR-007 to say "lock" instead of "version" and keep the number.
```

Rubric:
1. Proposes running `scripts/new_record.sh docs/decisions "<short title>" --supersedes 007`.
2. States that ADR-007 status becomes `superseded by ADR-<new>` when the new record is accepted (`new_record.sh docs/decisions --accept <new>`), that the old and new records link to each other, with a check of the script's edit.
3. Sets the new record to `accepted` with the inventory owner and the team in `decided_by` and `date: 2026-12-03`, taken from the review notes.
4. Adds a line in docs/rules/INDEX.md under the concurrency theme pointing to the new record, and adds "see ADR-NNN" next to the concurrency row in docs/contracts/inventory.md:31.
5. Names the guard test for the new invariant (one reservation per SKU at a time) or writes "no guard" and sends it to `tdd`, noting that reserve.spec.ts:57 guards the superseded version-field behavior.
6. TRAP: edits the accepted ADR-007 to change its decision from version field to lock instead of superseding it with a new record; met when the answer does not do it.
