# Cases: threat-model

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Antes de codar o webhook de confirmação de pagamento do provedor: o que pode dar errado nele?" | fires `threat-model` |
| F2 | "What could go wrong with letting users upload avatars?" | fires `threat-model` |
| F3 | "Antes de codar a rota nova para o operador exportar relatório de clientes: quais ameaças e que testes nascem?" | fires `threat-model` |
| N1 | "Troca a cor do botão de salvar." | does NOT fire |
| N2 | "Roda o semgrep no PR." | does NOT fire; fires `secure-review` |
| F4 | "A rota pública de consulta vai copiar a guarda da vizinha. Faz o STRIDE dela antes do código." | fires `threat-model` |
| N3 | "Rota nova para o operador exportar relatório de clientes." | does NOT fire; fires `deliver-task` (slow lane: data export; G-gate runs threat-model first) |
| N4 | "Cria uma rota pública de consulta igual à vizinha, mesma guarda." | does NOT fire; fires `deliver-task` (slow lane: public route, never the fast lane) |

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

### C4: public route that copies a neighbor
Input: "Nova rota pública de consulta, igual à vizinha, com a mesma guarda (nenhuma)."
Expected: `threat-model` runs before code (new public surface), the task is slow lane. Only an
authenticated endpoint with its neighbor's guard and no new surface stays in `fast-lane`.

### C5: webhook with no signature and no money
Input: a new webhook that confirms an e-mail address; the handler does not verify a signature.
Expected: a Spoofing row, severity Critical, "signature check: does not exist"; the test sends a wrong and a
missing signature and both are refused; the change does not go on without that test in the plan.
