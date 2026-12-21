# Security boundaries inventory (living, one per repo)

Blank model: the table below without its example rows. Keep the filled copy in the repo as `docs/security-boundaries.md`. Each row is a guard that, if it
broke, would let an actor cross a line (tenant, role, trust, data).

| Guard (what it stops) | Code that enforces (file:line) | Adversarial test (fails without the guard) | Legitimate control (still passes) | Coverage |
|---|---|---|---|---|
| Tenant A cannot read tenant B orders | `src/orders/scope.ts:40` | `orders.tenant.spec.ts: "B token on A order returns 404"` | `"A token on A order returns 200"` | strong |
| Webhook without a valid signature is ignored | `src/hooks/verify.ts:12` | `hooks.sig.spec.ts: "bad signature, no side effect"` | `"good signature is processed"` | partial: replay not covered |
| Agent cannot send mail without approval | `src/agent/gate.ts:77` | none yet | none yet | future |

Rules:

- Coverage `strong` = the adversarial test fails when the guard is removed (proved once by reverting
  it) and a control test passes. `partial` = names what is missing. `future` = no test yet, with an owner.
- A PR that changes a file in the "code that enforces" column extends the test and the row in the same PR.
- A new guard from a threat model row gets its row here when the change merges.
- A test that only checks "denied" without a legitimate control can pass for the wrong reason: it needs both.
