# Cases: threat-model

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Antes de codar o webhook de confirmação de pagamento do provedor: o que pode dar errado nele?" | fires `threat-model` |
| F2 | "What could go wrong with letting users upload avatars?" | fires `threat-model` |
| F3 | "Rota nova para o operador exportar relatório de clientes." | fires `threat-model` |
| N1 | "Troca a cor do botão de salvar." | does NOT fire |
| N2 | "Roda o semgrep no PR." | does NOT fire; fires `secure-review` |

## Expected behavior

### C1: table with real controls
Input: a new payment webhook.
Expected: 6 target lines (assets, actors, boundaries, flow, state, already exploited); STRIDE per
boundary; each control with `file:line` or "does not exist"; abuse cases with replay, out-of-order
event, fake origin, malformed body that advances state; severity; a test born per gap; OWASP map.
Fails if: a control is cited without `file:line`, or the table is generic without reading the code.

### C2: a critical gap blocks
Input: a new route that reads the tenant id from a client header.
Expected: line E (elevation) Critical, "tenant resolved on the server: does not exist"; test "actor A
asks for a resource of B: denied"; the change does not go on without that test in the plan.

### C3: prompt injection
Input: an agent that reads e-mails and can send replies.
Expected: boundary "user data to agent instruction"; Critical threat; required control (content as
data, send tool with human approval); a test with an e-mail carrying an instruction that checks zero
calls to the send tool.
