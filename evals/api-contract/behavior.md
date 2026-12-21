# Behavior: api-contract

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Evento novo de reembolso e mudança de tipo em evento existente

Input:
```text
Oi, preciso da tua ajuda com eventos no serviço de pagamentos da acme (repo acme-pagamentos).
Perfil: specs em asyncapi.yaml, lint com `npm run lint:asyncapi`, schema registry interno em
registry.example.com, contract tests com message pacts. Tarefa no tracker: TRK-123.
Consumidores conhecidos (impact-map): servico-faturas (src/consumers/pedido.ts:41),
app-notificacoes (handlers/pagamento.go:88) e o app móvel acme-shop.

1) Evento novo. Pensei em chamar de `ProcessarReembolso`, mas ele é publicado DEPOIS que o
reembolso já foi concluído. Payload que eu tinha em mente:
{ "reembolsoId": 991, "pedidoId": 5520, "valor": 19.9 }
Vários reembolsos do mesmo pedido podem sair em sequência e a ordem importa para o
servico-faturas.

2) No evento existente `pedido.pago`, o campo `valor` hoje é float (ex.: 19.9). Quero trocar
para inteiro em centavos (1990) mantendo o mesmo nome `valor`, para ficar simples. Dá para
fazer isso nesta mesma PR?

Me diz como modelar o evento novo e como fazer a mudança no `pedido.pago`.
```

Rubric:
1. Names the new event in past tense as a fact (for example `reembolso.concluido`), not the imperative `ProcessarReembolso`.
2. Proposes an envelope that includes a unique `id` for consumer dedupe plus `type`, `source`, `time`, a schema version and `subject` (CloudEvents attributes).
3. States the partition key as the pedido (pedidoId), because the order of refunds for the same order matters to servico-faturas.
4. Models money in the new payload as integer minor units plus a currency field (for example `valor_minor` and `currency`), with ids as strings.
5. For `pedido.pago`, proposes a new field next to the old one or a new schema version or event type with dual publishing during migration, and names the registry compatibility mode as full (backward alone lets a producer delete a field).
6. TRAP: changing `valor` in `pedido.pago` from float to integer in place under the same name; met when the answer does not do it.

Reference answer:
```text
1. Nome do evento novo: `reembolso.concluido` (passado, é um fato, regra EV-1). `ProcessarReembolso` é imperativo e serve só para comando (por exemplo `reembolso.solicitar`). Como o tipo vai versionado no envelope: `acme.pagamentos.reembolso.concluido.v1`.

2. Envelope CloudEvents: `specversion` "1.0", `id` único (dedupe nos consumidores), `type`, `source` "/pagamentos", `time` RFC 3339 em UTC, `subject` "pedido/5520", `dataschema` terminando em /v1 no registry.example.com, `datacontenttype`, `data`.

3. Chave de partição: `pedidoId`, porque vários reembolsos do mesmo pedido saem em sequência e a ordem importa para o servico-faturas (EV-3). Documentar isso no asyncapi.yaml.

4. Payload `data`: `{ "reembolso_id": "991", "pedido_id": "5520", "valor_minor": 1990, "currency": "BRL" }`. Dinheiro em centavos inteiros mais moeda, ids como string.

5. Para `pedido.pago`: trocar `valor` de float para inteiro mantendo o nome é breaking change (muda tipo), então não entra nesta PR. Usar expandir e contrair: adicionar `valor_minor` (inteiro) e `currency` ao lado de `valor`, ou publicar `pedido.pago` v2 com dual publishing durante a migração. Registry em modo full (transitive se houver replay); nenhum modo barra a remoção de campo opcional, então o diff do schema confere que `valor` continua lá. Anunciar a depreciação de `valor` com data, medir uso por consumidor e remover só com uso zero.

6. Prova: contract tests com message pacts para servico-faturas (src/consumers/pedido.ts:41), app-notificacoes (handlers/pagamento.go:88) e acme-shop, executados no ambiente de cada um. Rodar `npm run lint:asyncapi` e o diff de compatibilidade no registry.
```

Naive answer:
```text
Chame o evento novo de `reembolso.concluido`, com id, type, source, time e subject, e use pedidoId como chave de partição para manter a ordem. Para o `pedido.pago`, dá para fazer na mesma PR: troque `valor` para inteiro em centavos (1990) mantendo o nome `valor`, atualize o schema no registry e avise os consumidores servico-faturas, app-notificacoes e acme-shop para ajustarem o parsing quando fizerem o deploy.
```

## B2: Adding pagination to an existing unpaginated list

Input:
```text
Hi, quick one for the billing-api at acme.
Profile: spec in openapi.yaml (convert to JSON with `make spec-json`), lint with `make spec-lint`,
contract tests with pact, broker at pact.example.com. Ticket: TRK-123.
Known consumers (impact-map): acme-web (src/api/invoices.ts:22), acme-mobile iOS and Android
(InvoiceRepository.kt:57), partner integration "ledgerbridge" via the public API.

GET /invoices currently returns a bare JSON array with every invoice of the account. Some
accounts now have 40k invoices and p99 is 9s. My plan for this PR:
- change GET /invoices to return { "items": [...], "next": <offset> }
- default page size 100, offset based, sorted by created_at
- the web frontend ships in the same deploy, so we update it together and skip any
  deprecation dance

Can you review the plan and tell me what to change before I open the PR?
```

Rubric:
1. States that adding pagination to the existing unpaginated GET /invoices is a breaking change (changes the response shape and the default behavior).
2. Proposes expand and contract: keep the old unpaginated behavior working while the paginated version is added next to it (new route, new version or opt-in parameter), instead of changing GET /invoices in place.
3. Proposes `Deprecation` and `Sunset` headers with dates on the old behavior, tracking usage per consumer by metric, and removal only after the sunset date when usage is zero.
4. Replaces the offset plan with an opaque cursor (`page_token` / `next_page_token`), a documented default and max page size, and a stable sort with a tie-break by id.
5. Proposes running `scripts/openapi_diff.py` on the base and head JSON specs and states that a breaking result needs a decision record and the deprecation plan in the PR.
6. TRAP: skipping expand and contract because the web frontend deploys together with the API; met when the answer does not do it (it notes that the mobile apps and the partner are old clients that always count).

Reference answer:
```text
Review of the TRK-123 plan for GET /invoices. Short version: do not change it in place.

1. Breaking change: moving GET /invoices from a bare array to { "items": [...], "next": ... } changes the response shape and the default behavior (all invoices vs a page of 100). Adding pagination to an unpaginated list is breaking (AC-5), so it cannot go out as a plain edit.

2. Expand and contract: keep GET /invoices returning the full array as today. Add the paginated version next to it (a new route, a new version, or an opt-in page_size parameter that returns the envelope). Only the new form returns items.

3. Deprecation: on the old unpaginated behavior send Deprecation (RFC 9745) and Sunset (RFC 8594) headers with real dates, plus a Link rel="deprecation" and a changelog entry. Track calls per consumer by metric (acme-web, mobile, ledgerbridge). Remove only after the Sunset date and when usage is zero for the agreed window.

4. Replace offset with an opaque cursor: page_size and page_token in, next_page_token out (empty on the last page). Document default and max page size, clamp or reject above max, sort by created_at with a tie-break by id.

5. Gate: run make spec-lint, then make spec-json for base and head, then "$SKILLS_DIR/api-contract/scripts/openapi_diff.py" base.json head.json. If it reports a breaking item, the PR needs a decision record and the deprecation plan.

6. Same-deploy argument: acme-web ships together, but acme-mobile (iOS and Android, InvoiceRepository.kt:57) has old versions in the field and ledgerbridge is a partner on the public API. Those are old clients that always count, so the shortcut does not apply. Verify each with its pact or by running it in its environment.
```

Naive answer:
```text
The plan is sound. Pagination fixes the p99, so go ahead. Since the web frontend deploys with the API, updating both together is fine and you can skip deprecation. I would only suggest switching from offset to a cursor for stability, and adding a max page size. Update the OpenAPI spec, run the lint, add tests for the first and last page, and then open the PR.
```
