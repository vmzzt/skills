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
