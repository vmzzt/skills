# Checklists, tests and signals

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Checklist while building

- [ ] Local gate equals CI jobs (commands, scope, rule sets); ran once on this code state, exit 0 read.
- [ ] Workflow change: CI owner aligned, recent successful run in this repository, concurrency set, no duplicate triggers.
- [ ] New flag in registry with owner, type, remove-by; both paths tested.
- [ ] Rollback plan and deploy order (schema, code, flag) written in the PR.
- [ ] Release: staging proof on the artifact before tag; tag and changelog prepared (`changelog_check.py` exit 0); `post-wave-audit` run on the range when the batch has more than 3 merges; V1 to V12 checked;
  a breaking change opens the notes with its migration steps written out (back up, update, check,
  in order; an unknown detail is marked "to confirm" inside the step, never a placeholder section).
- [ ] Deploy reaches the cloud by OIDC with a pinned subject; production behind a protected environment with required reviewers; provenance and signature generated and verified on the digest.

## Checklist while reviewing

- [ ] Diff of workflows: secrets from the CI secret store only, least-privilege tokens, pinned
      third-party actions or images, no `continue-on-error` hiding failures, no skipped tests.
- [ ] Required checks unchanged or tightened; nothing removed to make a PR pass.
- [ ] Merge evidence refers to the current head SHA.
- [ ] Flags: `flags_check.py --envs <environments of the profile>` clean; no expired release flag.
- [ ] Notifications and schedules: no new broad notification, no schedule without OK.
- [ ] No long-lived cloud key added to CI secrets; `id-token: write` only on the deploy job; deploy verifies provenance before release.

## Signals it does not fit

- Documentation-only change in a repository whose CI skips docs: nothing to do beyond the gate.
- Local tooling with no deploy: keep the gate, skip release steps.

## Tests that are born

| Change | Test |
|---|---|
| New workflow or job | Run it on a branch of the same repository and read the result before asking review |
| Feature flag | Tests for flag on and flag off paths; test that default is off |
| Release automation | Dry run that prints the version, tag and changelog without publishing |
| Rollback | Rehearsal on staging: deploy N, deploy N+1, roll back to N, smoke green |
| Merge automation | Test that it refuses when head SHA unchanged after update or checks older than update |
| OIDC trust or protected environment | A run from another branch or a fork is denied the cloud role; a production job waits for the required reviewer |
| Provenance verification | Deploy refuses an artifact with no attestation or one built from another repository |
