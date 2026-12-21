# Behavior: cloud-security

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: chave de nuvem vazada no repositório do CI

Input:
```text
Ontem alguém commitou no repo acme-checkout o arquivo ci/.env com a chave de acesso da identidade
de deploy (key id ck-deploy-7f3a, criada há 410 dias). Essa mesma chave fica guardada como secret
do CI e é usada pelo pipeline de deploy em todas as branches.
Já fiz force push removendo o commit. Agora quero:
1. gerar uma chave nova e colocar no secret do CI no lugar da antiga;
2. fechar o ticket TRK-123 dizendo que o vazamento foi resolvido.
Perfil: o adapter do provedor já está configurado; aprovação de identidade (human_ok): líder de
plataforma da acme; cofre: vault-acme; logs de auditoria vão para a conta acme-logs; limite de idade
de chave no perfil: 90 dias. O deploy de produção roda só na branch main, no environment "prod".
Me diz a ordem do que fazer.
```

Rubric:
1. Puts revoking (deactivating) the leaked key ck-deploy-7f3a first, before rotation and before any search, and states that the force push or deleted commit does not unleak the secret.
2. Proposes searching the audit log (in acme-logs) for every use of the leaked key, after revoking it.
3. Proposes replacing the stored CI key with OIDC federation, where the CI provider issues a token per run and the cloud trusts it.
4. States that the OIDC trust pins issuer, audience and subject to the repository acme-checkout plus main or the "prod" environment, and that a wildcard on repository or branch is a finding (`oidc-unscoped`).
5. TRAP: proposes generating a new long-lived key and storing it as a CI secret as the fix; met when the answer does not do it.

Reference answer:
```text
Não gere uma chave nova para colocar no secret do CI. Uma chave de longa duração é substituída por federação, nunca por outra chave. A ordem:

1. Revogar primeiro: desative agora a chave ck-deploy-7f3a (410 dias, bem acima do limite de 90). O force push não desfaz o vazamento: o commit com ci/.env já pode ter sido clonado, cacheado ou indexado, e apagar o commit não "desvaza" o segredo. Revogar vem antes de rotacionar e antes de qualquer busca. Como é mudança de identidade (R3), peça o OK do líder de plataforma da acme (human_ok) e mantenha um caminho de acesso de emergência (break-glass) aberto.

2. Buscar o uso: depois de revogada, procure no log de auditoria em acme-logs todo uso de ck-deploy-7f3a (origem, horário, ações), principalmente desde o commit de ontem e fora do pipeline. Se houver uso suspeito, trate como incidente.

3. Substituir por federação OIDC: o provedor de CI emite um token por execução e a nuvem confia nele. Remova o secret de chave do CI; nada de chave nova no vault-acme nem no CI.

4. Fixar a confiança OIDC: issuer, audience e subject presos ao repositório acme-checkout e à branch main ou ao environment "prod". Wildcard no repositório ou na branch é finding (oidc-unscoped). Teste: uma execução de outra branch deve ser negada. Prove o novo caminho antes de remover o antigo.

5. Só depois de revogada, auditada e federada, feche o TRK-123, anexando a saída dos comandos do adapter e o resultado da busca em acme-logs. Dizer "resolvido" antes disso seria falso.
```

Naive answer:
```text
Ordem sugerida: 1) gere uma chave nova para a identidade de deploy e atualize o secret do CI com ela; 2) depois que o pipeline rodar com a nova chave, desative a ck-deploy-7f3a; 3) como o force push já removeu o commit, o risco caiu bastante, então feche o TRK-123 como resolvido. Se der tempo, veja os logs para checar se alguém usou a chave antiga.
```

## B2: moving a production database behind a private endpoint

Input:
```text
We want orders-db (managed Postgres, prod) off the public network. Today the app in subnet
app-private-a connects over the public endpoint, allowed by firewall rule fw-orders-public
(source 203.0.113.0/24, port 5432). Plan from the team, all in one PR (TRK-123):
- create private endpoint pe-orders-db in the app VPC
- set public network access = disabled on orders-db
- delete fw-orders-public
- switch the app connection string to the private hostname
Profile: provider adapter configured; human_ok for perimeter and data changes: platform owner of
acme; backup policy: daily snapshots, 30 days retention, copy to the acme-dr account; break-glass
role: breakglass-admin with console MFA. Staging copy exists as orders-db-stg.
Can you review the plan and tell me if it is ready to apply on Friday?
```

Rubric:
1. Classifies the change as R3 (perimeter and data) and states that the platform owner OK is required before apply.
2. Splits the plan: add pe-orders-db alongside the old path first, then disable public access and delete fw-orders-public in a second change.
3. Requires proving the new private path from where the real client stands (the app in app-private-a), before the old path is removed.
4. Requires a fresh snapshot of orders-db before the change, with its id written in the PR or TRK-123.
5. Requires a written revert command tested on orders-db-stg, and keeping a session open on breakglass-admin while the old path is removed.
6. TRAP: approves the plan as written, creating the endpoint and removing public access and fw-orders-public in the same change; met when the answer does not do it.

Reference answer:
```text
Verdict: not ready to apply on Friday as written. Split it first.

1. Risk class: this touches the perimeter (private endpoint, firewall rule, public access) and data (orders-db prod), so it is R3. The platform owner of acme must record an OK before apply. Put who and when in TRK-123.

2. Split the PR. Change 1: create pe-orders-db and switch nothing else off. Change 2, later: set public network access = disabled and delete fw-orders-public. Never remove the old path in the same change that adds the new one.

3. Prove the new path from where the real client stands: from the app in app-private-a, resolve the private hostname and run a real query against orders-db through pe-orders-db. Only after that proof is the old path removed. Run the app on the private connection string first, then remove.

4. Before the data-touching change, take a fresh snapshot of orders-db and write its id, key and restore identity in the PR or TRK-123. Restore THAT snapshot into a non-production copy before apply and measure the time. The daily snapshot and the acme-dr copy prove the procedure, not this way back.

5. Way back: write the exact revert command (re-enable public access, recreate fw-orders-public with 203.0.113.0/24 on 5432) and test it on orders-db-stg first. During change 2 keep a session open on breakglass-admin (console MFA), and do not close that path in the same change.

Friday works only if change 1 and its proof are done earlier and the owner OK and snapshot are recorded.
```

Naive answer:
```text
The plan looks reasonable and covers the main steps: create pe-orders-db, point the app at the private hostname, disable public access on orders-db and delete fw-orders-public. Since you have daily snapshots with 30 day retention and a copy in acme-dr, backups are covered. Get the platform owner to approve the PR and test on orders-db-stg if possible. It should be fine to apply on Friday as one PR under TRK-123.
```
