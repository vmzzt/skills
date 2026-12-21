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

Reference answer:
```text
Mapa de impacto, TRK-123, repo acme-checkout, contexto src/server/cors.ts. Não vou mergear hoje deixando produção para depois: o MISSING de produção entra nesta mesma tarefa.

1. Consumidores: rodar `"$SKILLS_DIR/impact-map/scripts/find_consumers.sh" acme-checkout ALLOWED_ORIGINS CHECKOUT_ALLOWED_ORIGINS` (nome antigo e novo), e buscar à mão nos outros repos do perfil, acme-web e acme-deploy, pelos dois nomes. Um grep de um nome só não prova "sem consumidores".

2. Env por ambiente:
| config | local | staging | production |
| CHECKOUT_ALLOWED_ORIGINS | ok (.env.example) | ok (envs/staging.yaml) | MISSING (envs/production.yaml) |
Hoje em produção existe só ALLOWED_ORIGINS=https://shop.example.com.

3. Consumidores fora do CI: o README manda rodar `docker compose up` com o .env.example; esse caminho é consumidor e deve ser executado, não só lido. O consumidor de produção não pode ser executado localmente: `not covered: config de produção sem a chave nova`, nunca `ok`.

4. Ordem de deploy: primeiro o PR em acme-deploy que define CHECKOUT_ALLOWED_ORIGINS=https://shop.example.com em envs/production.yaml, depois o código do acme-checkout. Alternativa: o código aceitar os dois nomes durante a transição. Nunca os dois ao mesmo tempo sem compatibilidade, senão o split de undefined derruba o servidor.

5. Decisão: a mudança de config de produção vira linha da matriz e PR próprio em acme-deploy dentro de TRK-123, não ticket futuro. Também registrar no índice de regras o tema CORS, se faltar.
```

Naive answer:
```text
Mapa de impacto: a mudança troca ALLOWED_ORIGINS por CHECKOUT_ALLOWED_ORIGINS em src/server/cors.ts. Local e staging estão ok no env_parity. Produção está MISSING, mas dá para mergear hoje e abrir um ticket depois para ajustar o envs/production.yaml, como você sugeriu. Um grep por ALLOWED_ORIGINS no acme-checkout basta para ver quem mais usa. Risco baixo, pois só o código de CORS lê essa variável.
```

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

Reference answer:
```text
I am not writing the 60-day partial-refund code. This is the impact map (G1); the solution belongs to spec-bdd.

1. Sources in skill order, each with file:line:
- Repo doc: docs/billing.md:42, "refunds only within 30 days of capture".
- Guarding test: tests/refunds/policy.test.ts:30, "rejects refund after 45 days".
- Decision record: docs/adr/007-refund-window.md:5, ADR-007 "Refund window = 45 days", accepted, owner finance.
- Code, last: src/refunds/policy.ts:18 (REFUND_WINDOW_DAYS = 45) and src/refunds/partial.ts:12 (amount <= captured amount).

2. Finding: the doc says 30 days, the code and test say 45. The test and code show today's behavior; the rule comes from the accepted ADR-007 or the doc. The doc and ADR-007 also disagree (30 vs 45). I record this as a finding and an open question for the owner (finance) via task-intake. The new 60-day test must not take its expected value from the legacy 45-day test.

3. ADR-007 is accepted, so it cannot be changed without a new record. Decisions to confirm, sent to the spec: the 60-day window alters a rule. Context: doc 30, ADR 45, code 45. Options: (a) keep 45, cost none; (b) 60 for partial refunds only, cost a new ADR and two-window logic; (c) 60 for all, cost a new ADR and a doc update. Recommendation: (b), because the request concerns partial refunds only and it limits the money exposure.

4. No guard: the amount check at partial.ts:12 has no test. It goes to tdd as a test to be born.

5. Depth: refunds are money, so R3. I build the deep context first (function by function on the refund path, invariants, trust boundaries), with no findings yet. Also search acme-admin for consumers with find_consumers.sh. Not in index: the refund window rule (billing.md:42, ADR-007, policy.ts:18, policy.test.ts:30) and the partial amount check (partial.ts:12). Step 6 adds them to docs/rules-index.md, which has no "refund" line.
```

Naive answer:
```text
Rules live in docs/billing.md:42 (30 days), policy.ts:18 (45 days), the test and ADR-007. The code is what runs, so 45 days is the truth. Here is the change: set REFUND_WINDOW_DAYS = 60 in policy.ts, keep the amount <= captured check in partial.ts, update the test to "rejects refund after 60 days", and fix the doc to say 60. I'll add a refund line to the rules index afterward.
```
