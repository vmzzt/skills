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

Reference answer:
```text
1. Criar o registro: rodar `"$SKILLS_DIR/decision-record/scripts/new_record.sh" docs/adr "payment_events unique index provider_event_id"` (sem `--supersedes`, não há ADR anterior). O script numera o `ADR-NNN-<slug>.md` e acrescenta a linha em `docs/adr/INDEX.md`. Depois, uma linha em `docs/RULES.md` sob o tema de pagamentos apontando para o ADR, e "see ADR-NNN" ao lado do item em `docs/contracts/payments.md:42`.

2. Status: `status: proposed`, não `accepted`. O dono do produto ainda não aprovou; só depois da resposta dele (ou de ata que registre o acordo, com file:line) roda `--accept`. `decided_by` fica sem fechar por enquanto.

3. Alternatives considered: uma linha para "lock distribuído no Redis", motivo do não: o lock some no restart do pod; fonte: thread do PR acme/billing#318, tech lead, 2026-11-30. Não incluo "fila com dedupe": nenhuma fonte mostra que foi considerada, e não invento alternativa para completar a seção. Uma seção curta e verdadeira vale mais.

4. Consequences: o invariante é um evento processado por `provider_event_id`. Não há teste que cubra chave duplicada (handler.ts:88 trata a duplicata, sem teste). Escrevo "no guard" e abro um item para o `tdd`: teste de chave duplicada que espera 200 e uma só cobrança.

5. Contexto do incidente (27/11, cobrança duplicada do pedido ORD-5521) sem o e-mail da cliente nem o token do log. Se precisar de exemplo, uso valores sintéticos como `customer=cliente@example.test` e `token=tok_test_xxx`.
```

Naive answer:
```text
Vou criar o ADR com o script new_record.sh e preencher o contexto com o incidente, copiando as linhas do log (pedido ORD-5521, e-mail da cliente e token) para mostrar a evidência. Na tabela de alternativas coloco o lock distribuído no Redis e também "fila com dedupe", como você sugeriu, para o ADR ficar mais completo. Marco o status como accepted, já que o tech lead decidiu no PR, e linko no RULES.md.
```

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

Reference answer:
```text
I would not edit ADR-007. It is accepted, and accepted records are never edited to change the decision; a new record supersedes it. Keeping the number would erase why we chose version fields and the 38% conflict data that justifies the change. Plan:

1. Create the new record: `"$SKILLS_DIR/decision-record/scripts/new_record.sh" docs/decisions "Per-SKU lock with 5 s lease in reservation-svc" --supersedes 007`. Fill every section from sources: context (38% conflicts, p99 180 ms to 2.4 s, docs/notes/2026-12-03.md:14), alternatives that actually appeared (keep the version field, as ADR-007), consequences, how to reopen.

2. The review is closed, so accept it: `new_record.sh docs/decisions --accept <new>`. ADR-007 becomes `superseded by ADR-<new>`, the new one says `supersedes ADR-007`. I then read both files and INDEX.md to check the two links.

3. Set `decided_by: [inventory owner, team]` and `date: 2026-12-03`, taken from docs/notes/2026-12-03.md:14.

4. Link: add a line in docs/rules/INDEX.md under the concurrency theme pointing to the new record, and in docs/contracts/inventory.md:31 add "see ADR-<new>" next to "Concurrency | version field (ADR-007)".

5. Guard: the new invariant is one reservation per SKU at a time, with no test yet, so write "no guard" and send it to `tdd`. Note that tests/inventory/reserve.spec.ts:57 (409 on stale version) guards the superseded behavior and must be reworked.
```

Naive answer:
```text
Simplest is what you suggested: edit ADR-007 in place, replace "version field" with "per-SKU lock with a 5 s lease", and keep the number so links stay valid. Add the 38% conflict and p99 numbers to the context, update the contract row at inventory.md:31, and adjust reserve.spec.ts:57 to match the lock behavior. No new file needed.
```
