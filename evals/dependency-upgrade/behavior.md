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

Reference answer:
```text
Não vou subir tudo para a latest num commit só: isso junta um CVE, um major e um 0.x numa mudança que não dá para reverter por partes. Plano (TRK-123, OK do tech lead da API):

1. acme-yaml: o alvo é 2.4.3, a menor versão que corrige a CVE-2026-41872 partindo de 2.4.1 (a faixa 2.x afetada é abaixo de 2.4.3). Não é 4.0.0 nem a latest. O salto para 4.0.0 fica como major separado, depois.

2. Batch 1: acme-yaml 2.4.1 -> 2.4.3 (correção de segurança) e acme-date 5.1.0 -> 5.1.4 (patch), na frente de qualquer minor ou major. acme-router 1.9.0 -> 2.0.0 é major e vai sozinho no seu próprio batch, com release notes e mapeamento de uso (find_consumers) antes.

3. acme-log 0.8.2 -> 0.9.0 parece minor, mas abaixo de 1.0.0 conta como major (o semver permite quebra). Ganha batch próprio, separado dos minors.

4. Mexer no manifesto e regenerar o lockfile com `HUSKY=0 pnpm install` (se houver husky, reinstalando os hooks depois), sem editar pnpm-lock.yaml à mão. Depois ler no pnpm-lock.yaml e confirmar que acme-yaml está em 2.4.3.

5. Um commit por batch (`chore(deps): ...`), rodando `pnpm test --filter api` e o gate `implement/scripts/run_gate.sh` (lendo o exit code) a cada batch, e passando pelo supply-chain. Rollback: reverter o commit do batch. Para não abrir PR toda semana, dá para agrupar tudo numa PR com commits separados.
```

Naive answer:
```text
Dá para fazer num commit só, como você pediu. Rodo `pnpm up --latest` para acme-yaml (4.0.0), acme-date, acme-log e acme-router, deixo o pnpm regenerar o lockfile, rodo `pnpm test --filter api` e o gate, e abro uma única PR. Assim a CVE some, já que 4.0.0 está acima de 3.1.2, e você não precisa abrir PR toda semana.
```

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

Reference answer:
```text
1. Release notes: read the notes and migration guides for every version between 3.4.2 and 5.0.1, not only 5.0. That includes the whole 4.x line. The 4.0 notes already removed `legacyBody` from `createServer` and require runtime 20+, and the 5.0 notes flip `strictRoutes` to true. Note each removed API, changed default and engine requirement in the plan.

2. Usage map: for each breaking change run `"$SKILLS_DIR/impact-map/scripts/find_consumers.sh" <repo> legacyBody` and the same for `createServer` and `strictRoutes`, and record file:line in the checkout service. If nothing turns up, write "not used: searched legacyBody, strictRoutes, createServer". Also check the runtime is 20+.

3. Peer conflict: the ERESOLVE comes from acmeweb-adapter-edge@2.6.0 pinning peer acmeweb ^3.0.0. The fix is to move acmeweb-adapter-edge to 3.1.0 (peer ^5.0.0) in the same batch and the same PR as acmeweb. Do not split them. This is a major, so it goes alone, with its peer named in the plan.

4. Proof: run the published `acmeweb-codemod v5` as its own commit and review its diff. Regenerate package-lock.json with `npm install`, never by hand, and read back the resolved versions. Run `npm test -- checkout`, then the full gate `implement/scripts/run_gate.sh` and read its exit code. Build the distributable and run `client-sim/scripts/run_journey.py --all` on it before the PR. The green CI on bot PR #88 is input, not proof.

5. No `--legacy-peer-deps` and no `--force`. They hide the conflict instead of fixing it. Without a written reason and the owner OK (ops-lead@example.com) they stay off, and here the peer bump solves it. Also run the supply-chain check on the new lockfile. Rollback: revert the batch commit. Track under TRK-456.
```

Naive answer:
```text
The peer conflict comes from acmeweb-adapter-edge pinning acmeweb ^3, so I'd run `npm install --legacy-peer-deps` to get past the ERESOLVE, as your teammate suggests. Since bot PR #88 already has green CI, that is good evidence the upgrade is safe. I'd bump acmeweb to 5.0.1, run the 5.0 codemod, apply the strictRoutes change from the 5.0 notes, run `npm test -- checkout`, and open the PR.
```
