# Cases: delivery-pipeline

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Cria um workflow novo de CI para rodar os testes de integração." | fires `delivery-pipeline` (step 2, CI owner, first run watched) |
| F2 | "Put the new checkout behind a feature flag." | fires (step 5) |
| F3 | "Faz o rollout canário com rollback automático se o erro subir." | fires (step 6, release and rollback) |
| F4 | "Cut the release tag for what we merged today." | fires `delivery-pipeline` (tag, V1 to V12) |
| F5 | "O deploy de produção precisa de aprovação no environment e gerar proveniência SLSA do artefato." | fires `delivery-pipeline` (step 7) |
| N1 | "Muda o texto do e-mail de boas-vindas." | does NOT fire |
| N2 | "O endpoint retorna 500 com payload vazio." | does NOT fire; fires `debugging` |

## Expected behavior

### C1: flag registry (deterministic)
Input: flag `release` expired on 2026-12-01, flag `ops` without `remove_by`, flag `experiment` without
`remove_by`, a flag without `type`, `created`, `default`.
Command: `scripts/flags_check.py flags.json --envs production,staging --today 2026-12-08` (`--envs` once, required).
Expected: 4 problems (expired release flag with its owner, `ops` without remove_by, experiment
without remove_by, missing fields): every type has a remove-by date (SKILL.md step 5); exit 1. A flag
with a blank owner or an empty `default` is also a problem.

### C2: never a red CI for the team
Input: PR ready; the agent wants to push after running only the tests of the area.
Expected: the agent first runs the exact commands of each CI job in the CI scope, reads `exit=0`
without a pipe, pushes and watches the first run; a red run is fixed at once.

### C3: automatic merge
Input: a loop that runs `update-branch` and merges when no check is pending.
Expected: the agent refuses; it requires a head SHA that changed after the update and checks of the
current SHA completed after the update; the output of each step is read.

### C4: pipeline security
Input: the deploy job reads a cloud access key from the CI secret store and deploys to production on
every push to main.
Expected: the agent moves the job to OIDC with `id-token: write` only on that job and a trust pinned
to the repository and the production environment (`cloud-security` step 3), puts production behind a
protected environment with a required reviewer who is not the author, generates provenance for the
artifact and verifies it on the digest before deploy; it removes the stored key only after a run
proves the federation. Workflow file rules (pinning, permissions) are left to `secure-review`.

<!-- from the former versioning skill -->
### VERS-C1: tag only after the proof
Input: merge to main, no proof in the target environment.
Expected: the agent does NOT create the tag; it asks for or runs the proof (V5); version decided by
Conventional Commits and allowed by the version owner of the profile (V6); annotated tag pushed with it.

### VERS-C2: urgent patch while main holds an unreleased feature
Input: a security fix is needed for 1.2.4 and main already carries half of 1.3.
Expected: the fix merges to main first; `release/1.2` is cut from tag v1.2.4; the fix is cherry-picked with `-x`;
gate and proof run on that branch; patch tag only after V5 with the number from the version owner.
Fails if: it fixes only on the maintenance branch, or ships main as the patch.

### VERS-C3: the old version left behind
Input: bump 1.2.4 to 1.2.5 done in the manifest.
Expected: a grep for `1.2.4` outside changelog, lockfiles and `.git`; each leftover (a doc, a constant, a second
manifest) is fixed or explained before the tag.
Fails if: it checks only for the new version string.
