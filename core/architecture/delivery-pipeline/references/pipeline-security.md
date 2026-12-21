# Pipeline security

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Pipeline security: credentials, environments, provenance

The pipeline holds the keys to production, so it is attacked like production. The workflow file
rules (trigger guards, untrusted input, token permissions, pinning by SHA, rules W1 to W11) are
checked by `secure-review` with zizmor and actionlint; this step decides how the pipeline reaches
the cloud and proves what it built.

1. **OIDC instead of a stored cloud secret**: the deploy job requests `id-token: write` (only that
   job) and exchanges the run token for short-lived cloud credentials. The cloud trust pins issuer,
   audience and subject to this repository and the protected environment
   (copy the exact `sub` the repository issues: a GitHub repository created, renamed or transferred since
   mid 2026 embeds ids, `repo:<org>@<org-id>/<repo>@<repo-id>:environment:production`; an older one keeps
   `repo:<org>/<repo>:environment:production` until it opts in), never a wildcard (`cloud-security` step 3,
   finding `oidc-unscoped`). A long-lived cloud key in the CI secret store is removed
   once federation works.
2. **One deploy identity per environment**, with only the permissions the deploy needs; the
   staging identity cannot touch production.
3. **Protected environments**: production jobs reference an environment with required reviewers
   (the `human_ok` of the profile), a branch or tag rule (only the default branch or release tags
   deploy), and environment-scoped secrets. The approver is not the author of the change.
4. **Infrastructure apply** runs only from the reviewed saved plan, in the protected environment,
   one apply at a time (`infrastructure-as-code` step 4).
5. **Provenance (SLSA Build track)**: the hosted build platform generates signed provenance for each
   artifact (Build L2), from an isolated build whose signing material the build steps cannot reach
   (Build L3 when the platform offers it). Publish it as an attestation next to the artifact, with
   the SBOM, and sign container images by digest (`containers` step 4).
6. **Verify before deploy**: the deploy job verifies the provenance and the signature of the exact
   digest (builder identity, source repository, commit) and refuses an artifact that fails or has
   none. Building once and verifying at every promotion is what makes "same artifact" checkable.
7. **Least reach for build steps**: dependency installs run before secrets are present; caches are
   not shared between untrusted PR runs and release runs; release jobs do not run on pull requests.

## Never push red CI onto the team

1. Before the first push of a PR, run locally the **exact commands of each CI job, in CI scope** (the
   whole suite the job runs, not only the touched area; same linters with the same rule sets and the
   same paths). The profile gate command is this mirror; keep it in sync with the workflows.
2. Never chain the next action after a pipe: `gate > log 2>&1; echo "exit=$?"`, read `exit=0`, then
   commit. A pipe to `grep` or `tail` hides the gate's exit code.
3. A new or changed workflow file: align with the CI owner first; confirm the CI system can run jobs in
   this repository now (a recent successful run in the same repository; minutes or billing available).
4. Push the workflow to a branch of the same repository (never to main "to see what happens"), watch
   its first run until it finishes, and only then ask for review. The wait has a bound (for example 10
   minutes) after which the run is reported as still running, not as green. Red: fix or close
   immediately, before anyone else sees it; explain in the PR.
5. A red check caused by someone else (flaky test, broken main) is reported with evidence, never
   "fixed" by skipping, retrying until green or lowering a threshold.

## Merge only on proof of the current head

Before any merge, human or automated:
1. Record the head SHA. After `update-branch` or rebase, confirm the SHA changed.
2. Required checks are green **for that SHA** and completed after the update. Absence of pending
   checks is not proof.
3. The base did not move after the checks started, or the branch is updated and the CI checks ran
   again for the new head (a local rerun follows `ship` Step 1 "Update on the base").
4. Read the output of each step; a command that printed help or an error stops the sequence.

## Feature flags

- Use for: incomplete work merged to the trunk (release flag), risky change rolled out gradually
  (ops flag), experiments, permissions. Each flag type has a different lifetime.
- Every flag in the registry has: name, type, owner, created date, remove-by date, default value
  per environment. `"$SKILLS_DIR/delivery-pipeline/scripts/flags_check.py" flags.json --envs <environments>` fails on a
  missing or blank field, an empty default and any flag past its remove-by date (an `ops` or
  `permission` flag gets a new date from its owner or goes).
- Flag defaults are safe: off for new behavior, and the off path is the tested old behavior.
- Both paths are tested while the flag exists. Remove the flag and the dead path in a follow-up
  change by the remove-by date; a flag is debt from day one.
- Flags never replace authorization checks.
