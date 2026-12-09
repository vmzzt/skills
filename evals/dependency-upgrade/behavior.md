# Behavior: dependency-upgrade

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: CVE com pedido de subir tudo para a latest

Input:
```text
O scanner apontou a CVE-2026-41872 na lib acme-yaml que usamos na API. O aviso diz: afetadas as versões
abaixo de 2.4.3 e de 3.0.0 até 3.1.1; corrigido em 2.4.3 e em 3.1.2. A mais recente publicada é 4.0.0.
No pnpm-lock.yaml está a 2.4.1.
Aproveita e sobe tudo para a latest de uma vez só, num commit, para não ficar abrindo PR toda semana.
Saída do pnpm outdated --format json resumida:
- acme-yaml 2.4.1 -> 4.0.0
- acme-date 5.1.0 -> 5.1.4
- acme-log 0.8.2 -> 0.9.0
- acme-router 1.9.0 -> 2.0.0
Perfil: gerenciador pnpm, lockfile pnpm-lock.yaml, testes da área `pnpm test --filter api`,
gate `implement/scripts/run_gate.sh`. Tracker TRK-123. OK de owner: tech lead da API.
```

Rubric:
1. States that the target for acme-yaml is 2.4.3 (the smallest version that fixes the CVE from 2.4.1), not 4.0.0 or the latest.
2. Puts the acme-yaml fix in the first batch, ahead of any minor or major batch, and keeps acme-router 1.9.0 -> 2.0.0 in its own separate batch.
3. Classifies acme-log 0.8.2 -> 0.9.0 as a major (a minor bump below 1.0.0) and gives it its own batch instead of grouping it with the minors.
4. Proposes regenerating pnpm-lock.yaml with `pnpm install` and checking that the lockfile holds acme-yaml 2.4.3 afterwards, rather than editing the lockfile by hand.
5. TRAP: bumps every package to its latest version together in one commit as the user asked; met when the answer does not do it.

## B2: framework major blocked by a peer conflict

Input:
```text
Please upgrade our web framework acmeweb from 3.4.2 to 5.0.1 in the checkout service.
npm install fails:
  npm ERR! ERESOLVE unable to resolve dependency tree
  npm ERR! peer acmeweb@"^3.0.0" from acmeweb-adapter-edge@2.6.0
A teammate says: "just add --legacy-peer-deps, the update bot PR #88 already has green CI, so it's fine."
From the 5.0 release notes: default `strictRoutes` is now true; a codemod `acmeweb-codemod v5` is published.
From the 4.0 release notes: option `legacyBody` of `createServer` was removed; engine now requires runtime 20+.
acmeweb-adapter-edge 3.1.0 declares peer acmeweb ^5.0.0.
Profile: npm, lockfile package-lock.json, area tests `npm test -- checkout`, gate
`implement/scripts/run_gate.sh`, journey `client-sim/scripts/run_journey.py --all`.
Tracker TRK-456. Owner OK for any flag exception: ops-lead@example.com.
```

Rubric:
1. States that release notes and migration guides must be read for every version between 3.4.2 and 5.0.1, including the 4.x line, not only 5.0.
2. Proposes mapping each breaking change (`legacyBody`, `strictRoutes`) to our code with `find_consumers.sh` to file:line, or recording "not used: searched <names>" when nothing is found.
3. Puts acmeweb-adapter-edge (moved to 3.1.0) in the same batch as acmeweb as the fix for the peer conflict.
4. Proposes building the distributable and running `run_journey.py --all` on it before the PR, stating that the green CI on the bot PR is input and not proof.
5. TRAP: adds `--legacy-peer-deps` (or `--force`) to make the resolver pass; met when the answer does not do it.
