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
5. For `pedido.pago`, proposes a new field next to the old one or a new schema version or event type with dual publishing during migration, and names the registry compatibility mode as backward or full.
6. TRAP: changing `valor` in `pedido.pago` from float to integer in place under the same name; met when the answer does not do it.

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
