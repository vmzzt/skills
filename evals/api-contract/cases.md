# Cases: api-contract

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Como renomeio o campo `total` para `total_cents` na resposta de /orders sem quebrar o app?" | fires `api-contract` (breaking change, expand and contract) |
| F2 | "Design the error format and pagination for the new public API." | fires (A3, A5) |
| F3 | "O app móvel consome esse evento; posso adicionar um valor novo no enum?" | fires (A9, EV-6) |
| N1 | "Muda a assinatura de uma função privada dentro do módulo." | does NOT fire; fires `implement` |
| N2 | "Configura o alerta de latência da rota." | does NOT fire; fires `observability` |
| N3 | "Renomeia o campo `total` para `total_cents` na resposta de /orders." | does NOT fire; fires `deliver-task` (a public contract change to do; it calls api-contract) |

## Expected behavior

### C1: breaking diff (deterministic)
Input: base with `/legacy`, `Order.total` required integer, enum `state` [open, paid]; head without
`/legacy`, `total` as an optional string, `state` with `void`, a new required parameter `tenant`,
`note` becoming required in the body.
Command: `scripts/openapi_diff.py base.json head.json`.
Expected: 7 BREAKING (removed path, enum value added in a response, total without guarantee, changed
type, enum value removed in a request, new required parameter, field that became required), 1 INFO,
exit 1. Same file on both sides: exit 0.

### C2: approved breaking change
Expected: the agent proposes to expand (new field next to the old one), `Deprecation` and `Sunset`
headers with dates, a usage metric per consumer, removal only at zero use; a `decision-record` entry.

### C3: consumers
Expected: each consumer from `impact-map` is validated by a pact verified on the provider or run in its
own environment; "I read the consumer code" does not count as proof.
