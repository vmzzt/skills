# Tools: deliver-task

The checks of a task are the CI of the project plus two templates of this repository. Which gates a
task needs is decided by the lane (fast or slow), not by a script.

| Layer | What runs | Where |
|---|---|---|
| Before the commit | gitleaks, private key detection, large files, no real `.env` | `templates/pre-commit-config.yaml` |
| On every pull request | secrets, dependencies, SAST, workflows, Dockerfile, IaC, each job only when its paths change | `templates/ci/security.yml` |
| Area gate | lint, typecheck and tests of the area | the adapter of the language and the project's own CI |

## Install in a project

```bash
pipx install pre-commit
cp "$SKILLS_REPO/templates/pre-commit-config.yaml" .pre-commit-config.yaml && pre-commit install
mkdir -p .github/workflows && cp "$SKILLS_REPO/templates/ci/security.yml" .github/workflows/
```

`$SKILLS_REPO` is the clone of this repository. Make every job of `security.yml` a required check.

## Fast lane

Run the area gate and the pre-commit hooks; the CI runs the rest. If any trigger of the slow lane
appears (new dependency, auth, payment, personal data, migration, infra, external API version,
vulnerability fix, ambiguous requirement, large change), stop and switch lanes.

## Slow lane

The full cycle of this skill, with every job of `security.yml` green and the review of each finding.

## Reading the result

A red job names the tool; the `references/tools.md` of the skill that owns it explains the output.

## Only a human decides

- The lane when the trigger list does not settle it.
- Any bypass of a red check.

## Sources (checked 2026-12-09)

- https://pre-commit.com/
- https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches
