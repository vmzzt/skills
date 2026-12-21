---
name: delivery-pipeline
description: >-
  Keeps commit to production fast, green and quiet, and owns versioning and releases: CI mirroring
  local gate, artifact built once, feature flags with owner and removal date, canary,
  rollback, semver tags only after proof and owner OK, release notes, OIDC deploy with protected
  environments, SLSA provenance. Use for CI workflows, putting a feature behind a flag, releases, tags; making
  production deploy on its own is deliver-task. Gatilhos: "CI", "pipeline", "feature flag",
  "release", "cria a tag", "marca a versão", "changelog", "rollout canário". A
  commit that broke something: debugging.
---

# delivery-pipeline

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Deploys should be boring: small, frequent, reversible, observed. The pipeline is shared
infrastructure: a red run or a noisy notification costs every person who watches the repository, not
only the author.

Roles: `mechanical` reads run logs, checks flags and tags; `standard` edits workflows under review;
`strong` designs rollout and rollback. Changes to shared CI follow the profile's owner rule.

## Step 0. Inputs

1. Project profile: `gate.pre_pr` (local mirror of CI), `gate.ci_reads`, `environments.staging`,
   `environments.production`, `pr.promotion`, `commit.version_file_owner`, `human_ok` (production deploy,
   tag). Required checks: read them from the platform. Tag prefix (default `v`), CI owner and notification
   routing: House rules of the profile, else ask once.
2. Current workflows and the last successful runs on the default branch (read them; do not assume).
3. The flag registry (file in the repo, or the flag service export).

## Step 1. Pipeline shape

| Stage | Contains | Rule |
|---|---|---|
| Commit stage (every push to a PR) | Lint, type check, unit and integration tests, module rule, security scans, build | Same commands as the local gate; target under 10 minutes including queue |
| Artifact | Built once, versioned by commit, signed or checksummed | Never rebuilt per environment; configuration comes from the environment |
| Acceptance (staging) | Deploy artifact, migrations (`data-evolution`), smoke, end-to-end, contract verification (`api-contract`) | Runs on the exact artifact that will go to production |
| Release | Progressive rollout to production, watch signals, finish or roll back | Owner OK where the profile requires |

Concurrency: a new push to the same PR cancels the previous run. Triggers do not duplicate (not both
`push` and `pull_request` on the same branch for the same jobs). Caches keyed by lockfile hash.

## Step 2. Never push red CI onto the team

Before the first push, run locally the exact commands of each CI job in CI scope (the profile gate
mirrors them); read `exit=0` without a pipe before committing. A new workflow: align with the CI owner,
push it to a branch of the same repository, watch its first run to the end within a bound, and fix or
close a red run before anyone sees it. A red check caused by someone else is reported with evidence,
never skipped, retried until green or loosened (`references/pipeline-security.md`).

## Step 3. No notification noise

Failure notifications go to the author and the owner route only; no scheduled job without the owner
OK and an end condition; CI experiments in a fork or scratch repository; bot PRs batched; status lists
only your open items.

## Step 4. Merge only on proof of the current head

Record the head SHA and confirm it changed after an update; required checks green for that SHA and
finished after the update (no pending checks is not proof); the base did not move since, or the
checks ran again; read the output of each step (`references/pipeline-security.md`).

## Step 5. Feature flags

Every flag in the registry has name, type, owner, created and remove-by dates and a default per
environment (`"$SKILLS_DIR/delivery-pipeline/scripts/flags_check.py" flags.json --envs <environments>` fails on a missing or blank
field, an empty default or a flag past its date, of any type); default off
with the old path tested; both paths tested while it exists; removed by its date; never a
replacement for authorization (`references/pipeline-security.md`).

## Step 6. Release, tag and rollback

1. Validate on the artifact before tagging: staging smoke and end-to-end pass on the exact build.
   Never tag first and test after. When only the CI artifact can be tested, publish a prerelease
   that stable channels do not pick up, validate, then promote.
2. Before the tag, a batch of more than 3 merges passes `post-wave-audit` (the combined state, not PR by PR), and
   `"$SKILLS_DIR/delivery-pipeline/scripts/changelog_check.py" CHANGELOG.md --previous <changelog at the last tag>` exits 0.
   Version and tag by `references/versioning.md` (rules V1 to V12): semantic version proposed by
   Conventional Commits since the last tag, confirmed by the version owner of the profile; annotated
   tag on the merge commit, only after the build is proven on the target and with the owner OK when
   `human_ok` lists it; never move or delete a published tag; agents never invent a new X.Y.Z.
   Installed products: install on a clean machine and update from the PREVIOUS release through the
   real update flow before the tag. Signing and publishing to an update channel: two separate,
   explicit orders of the version owner.
3. Progressive rollout: canary or percentage steps, each held long enough to see the SLO signals
   (`observability`); automatic halt and rollback on burn-rate alert or error spike.
4. Rollback plan per release, written in the PR before merge: redeploy previous artifact, flip flag,
   or forward-fix only when rollback is impossible (data contract; see `data-evolution`). Measure
   time to roll back; practice it.
5. After production deploy: watch the run, smoke the real route or screen, confirm the version
   served. Merged is not working.
6. Measure delivery, never estimate it, with the tool of `references/tools.md` (Apache DevLake, or a
   count from `gh run list` and the incident files): the five DORA metrics:
   deployment frequency (tags of the profile pattern), change lead time
   (median and p90 from commit to tag), change fail rate (incidents with `Caused by deploy: <tag>`),
   failed deployment recovery time (`[start]` to `[mitigated]` of an incident caused by a deploy) and
   deployment rework rate (unplanned deploys an incident names in `Fixed by deploy: <tag>`). A metric
   without data prints `n/a` with the reason; report it as missing, never as zero. Compare a team with
   itself over time, not with others.

## Step 7. Pipeline security: credentials, environments, provenance

The pipeline holds the keys to production. Workflow file rules (W1 to W11) are `secure-review`; here,
each item is proven (full text: `references/pipeline-security.md`):

1. OIDC instead of a stored cloud secret; the trust pins issuer, audience and subject to this
   repository and the protected environment, never a wildcard (`cloud-security` step 3).
2. One deploy identity per environment, least permissions; staging cannot touch production.
3. Protected environments with required reviewers who are not the author, branch or tag rules,
   environment-scoped secrets; infrastructure applies only the reviewed saved plan.
4. Signed provenance (SLSA Build L2, L3 when offered) and SBOM published with the artifact; images
   signed by digest (`containers` step 4); the deploy verifies them and refuses an artifact without.
5. Installs run before secrets exist; no cache shared between PR and release runs; release jobs never
   run on pull requests.

## Step 8. Checklists, tests and signals

Read `references/checklists.md` at two moments: while building, tick every box of its building
checklist; while reviewing, tick every box of its reviewing checklist, each with file:line. Each row
of its "Tests that are born" table that applies to the change becomes a test written red first
(`tdd`). Its "Signals it does not fit" list says when to hand the task to another skill.

## Step 9. Output

Fill the template of `references/output.md`, every line.

Sources: `references/sources.md`.
