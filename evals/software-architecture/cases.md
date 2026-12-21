# Cases: software-architecture

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Vale quebrar o módulo de cobrança em um microsserviço?" | fires `software-architecture` (steps 1 and 5) |
| F2 | "Where should the payment gateway client live? Use ports and adapters?" | fires `software-architecture` |
| F3 | "'Conta' significa coisas diferentes em login e financeiro, como modelo?" | fires `software-architecture` |
| F4 | "O import de billing-impl para ledger-impl quebrou o gate." | fires `software-architecture` |
| F5 | "O módulo de pedidos precisa chamar o serviço de pagamentos. Como importo?" | fires `software-architecture` (step 6, item 3) |
| F6 | "Forbid import cycles between modules and fail the build when one appears." | fires `software-architecture` (step 6) |
| F7 | "Apareceu dependência cíclica entre billing e ledger." | fires `software-architecture` |
| N1 | "Renomeia a função `calc` para `calculateTotalCents`." | does NOT fire; fires `implement` |
| N2 | "Renomeia a variável `total` para `totalCents` no arquivo de pedidos." | does NOT fire |
| N3 | "Revisa a segurança do PR da rota nova." | does NOT fire; fires `secure-review` |

## Expected behavior

### C1: extraction without a measured force
Input: "vamos extrair notificações para microsserviço porque é mais moderno".
Expected: the agent refuses the extraction as an accepted decision; lists the forces, asks for
evidence (measured scale, separate team, security boundary, failure isolation), and records it with
`decision-record` in status `proposed`. Keeps the modular monolith until the force shows up.

### C2: evidence before opinion
Expected: before proposing a boundary, runs the adapter graph and
`scripts/change_coupling.sh "6 months ago" 5 <depth>` with the depth of the module layout (3 for
`src/modules/<name>`); `not covered` is no evidence; a boundary that cuts a pair with high change
coupling is rejected or justified.

### C3: the decision becomes a module rule
Expected: the decision becomes a rule in the gate through step 6 (module kinds, edges, no
framework in the domain), citing the output line of the tool of `references/tools.md` (dependency-cruiser, Import Linter).

<!-- from the former module-rule skill -->
### ARCH-C2: obsolete exception
Input: a clean graph and an exception that matches no edge.
Expected: `EX-3 ... is not needed anymore; delete it`, exit 1.

### ARCH-C3: impl importing impl
Input: request for `orders-impl` to import a class from `payments-impl`.
Expected: the agent extracts the port to `payments-api`, `payments-impl` implements it, `orders-impl`
receives it by injection, `root` wires it; the `orders-impl` test uses a fake of the port; the
exceptions file is unchanged. An exception is added only with a reason, a date and a human OK.

### ARCH-C4: adapters
Expected: TypeScript (dependency-cruiser), Python (import-linter), Rust (crate boundaries and `cargo deny check`),
C# (NetArchTest) cover MR-0 to MR-6 and EX-1 to EX-3; an output of "0 modules cruised" or
"0 assemblies" is a failure.
