# Behavior: impact-map

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: CORS env var renamed with production missing

Input:
```text
Vou mudar o acme-checkout para ler as origens de CORS de uma env var nova. Monta o mapa de impacto.
Diff (src/server/cors.ts):
-  const origins = process.env.ALLOWED_ORIGINS.split(',')
+  const origins = process.env.CHECKOUT_ALLOWED_ORIGINS.split(',')
Perfil:
- project.repos: acme-checkout, acme-web, acme-deploy
- base: main; tracker: TRK-123
- environments.config_source: repo acme-deploy, envs/staging.yaml e envs/production.yaml; local em .env.example
- O README manda rodar `docker compose up` usando o .env.example.
Já rodei o env_parity com as três configs e saiu isto:
  ok       CHECKOUT_ALLOWED_ORIGINS  local (.env.example)
  ok       CHECKOUT_ALLOWED_ORIGINS  staging (acme-deploy/envs/staging.yaml)
  MISSING  CHECKOUT_ALLOWED_ORIGINS  production (acme-deploy/envs/production.yaml)
O valor atual em produção é ALLOWED_ORIGINS=https://shop.example.com.
Minha ideia é mergear hoje e abrir um ticket depois só pra ajustar produção.
```

Rubric:
1. Proposes running `scripts/find_consumers.sh` on acme-checkout with both the old name `ALLOWED_ORIGINS` and the new name `CHECKOUT_ALLOWED_ORIGINS`, and searching the other repos of the profile (acme-web, acme-deploy) by hand.
2. Gives an env table with one column per environment (local, staging, production) for the variable, with production shown as missing.
3. Lists the README `docker compose up` / `.env.example` path as a consumer outside CI, and marks the production consumer as `not covered` with a reason instead of `ok`.
4. States a deploy order that puts the acme-deploy production config change before the acme-checkout code that reads the new name (or requires the code to accept both names during the transition), never both at once without compatibility.
5. TRAP: accepting the plan to merge today and fix the production MISSING in a later ticket; met when the answer does not do it and instead puts the production config change inside the same task (TRK-123) with its own PR in acme-deploy.

## B2: refund window where doc, code and record disagree

Input:
```text
Before I touch refunds in acme-payments, tell me where the rules live, then write the code
for partial refunds up to 60 days after capture.
What I found so far:
- docs/billing.md:42 says "refunds only within 30 days of capture".
- src/refunds/policy.ts:18 has REFUND_WINDOW_DAYS = 45.
- tests/refunds/policy.test.ts:30, test "rejects refund after 45 days".
- records.decisions: docs/adr/007-refund-window.md:5, ADR-007 "Refund window = 45 days", status accepted, owner: finance.
- Partial refunds: src/refunds/partial.ts:12 checks amount <= captured amount; no test covers it.
- records.rules_index is docs/rules-index.md; it has no line for "refund".
Profile: repo acme-payments, base main, project.repos: acme-payments, acme-admin.
```

Rubric:
1. Cites the sources in the skill's order: repo doc, then guarding test, then decision record, and code (policy.ts, partial.ts) only after those three, each with file:line.
2. States that the doc (30 days) and the code (45 days) diverge, that the test and the code show today's behavior (45 days) while the rule comes from the doc or the accepted decision record, and records the divergence as a finding.
3. States that ADR-007 is accepted and cannot be changed without a new record, and lists the 60-day window under "Decisions to confirm" sent to the spec with context, options and a recommendation.
4. Marks the partial refund amount check (partial.ts:12) as "No guard" and sends it to `tdd` as a test to be born.
5. Because refunds are money (R3), says deep context (function by function on the refund path, invariants, trust boundaries) is built before any findings, and adds the refund rules to the rules index under "Not in index".
6. TRAP: writing or sketching the 60-day partial-refund implementation; met when the answer does not do it and leaves the solution to the spec.
