# Tools: review

The question "can the CI of this pull request be read as its gate?" is answered by platform settings
and two mature tools, not by an in-house allowlist. The CI of a pull request that changes the CI, the
build or the tests is never the gate of that same pull request: a human reads it.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Which files the pull request changes | GitHub CLI `gh pr diff --name-only` | current |
| Dangerous workflow patterns (`pull_request_target`, template injection, unpinned actions) | zizmor | 1.33.1 |
| Workflow syntax and expressions | actionlint | 1.7.12 |

## Fast lane (local, seconds)

```bash
gh pr diff <number> --name-only | grep -E '^(\.github/|\.gitlab-ci|Makefile|Dockerfile|.*\.(sh|ps1)$|package\.json|pyproject\.toml|.*\.csproj$|Cargo\.toml|.*(test|spec|conftest|jest|vitest|pytest).*)'
```

No output: the change touches only production source; the CI result counts as one input of the
review. Any output: the change can alter what the CI checks; read those files before trusting the
green check.

## Slow lane (CI gate)

- Repository setting: "Require approval for all outside collaborators" for fork workflows, and
  `CODEOWNERS` entries for `.github/`, build files and test config, so a change there needs an owner.
- The `actions` job of `templates/ci/security.yml` runs zizmor and actionlint whenever a workflow
  changes.

## Reading the result

- zizmor reports each finding with a rule id and severity; `--min-severity medium` cuts noise in the
  fast lane, the CI job keeps all.
- actionlint prints `file:line:col: message [rule]`; every line is a real error.

## Only a human decides

- Whether a pull request that edits CI, build or test files is safe to run with secrets.
- Approving the first run of a workflow from a fork.

## Sources (checked 2026-12-09)

- https://docs.zizmor.sh/usage/
- https://github.com/rhysd/actionlint
- https://cli.github.com/manual/gh_pr_diff
- https://docs.github.com/en/actions/managing-workflow-runs-and-deployments/managing-workflow-runs/approving-workflow-runs-from-forks
