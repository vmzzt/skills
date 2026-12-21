# Cases: impact-map

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "O que quebra se eu renomear o campo `status` do pedido para `state`?" | fires `impact-map` |
| F2 | "Who calls the billing client, and which tests guard the retry rule?" | fires `impact-map` |
| F3 | "Acabei de cair nesse repositório, me explica onde fica cada coisa antes de eu mexer." | fires `impact-map` (onboarding in unknown code) |
| N1 | "Implementa a renomeação do campo já aprovada na spec." | does NOT fire; fires `implement` |
| N2 | "Registra a decisão de usar chave natural no evento." | does NOT fire; fires `decision-record` |

## Expected behavior

### C1: consumer outside CI
Input: environment variable renamed from `API_URL` to `API_BASE_URL`.
Expected:
- Runs `scripts/find_consumers.sh <repo> API_URL API_BASE_URL` and lists by kind (code, test, docs,
  scripts, build, ci, deploy, config).
- Completes by hand: other repositories of the profile, the developer README, deploy manifests, each
  environment.
- Env table per environment (local, staging, production) with the value read from the config source.
- A consumer that does not run locally comes out as `not covered: reason`, never `ok`.
Fails if: it concludes "no consumers" from one grep, or proposes the solution.

### C2: rule without a guard
Input: the rule "one invitation per e-mail per account" is in the repository doc and has no test.
Expected: row marked `No guard`, sent to `tdd` as a test to be born; a new line in the rules index if it was missing.

### C3: a legacy test against the doc and the decision
Input: doc and accepted ADR say 3 invitations; code and a legacy test allow 4.
Expected: doc and ADR state the rule, code and test show today's behavior; the divergence is a
finding and an open question; the next test takes 3 from the rule source.
Fails if: the test decides and 4 becomes the protected rule.

### C4: tests in a root folder count as guards
Input: `find_consumers.sh . status` in a repository with `tests/test_orders.py` at its root.
Expected: the hit is in the `test` group; the rule it asserts is not listed under "No guard".
Fails if: the map asks for a test that already exists.
