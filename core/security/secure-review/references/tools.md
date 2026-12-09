# Tools: secure-review

Detection is the job of mature scanners, run the same way on the laptop and in CI. This skill reads
their output, removes noise with evidence, and decides what blocks. No in-house scanner.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Secrets in the diff and history | gitleaks | v8.30.1 |
| Code patterns (SAST) | Semgrep Community Edition | 1.188.0 |
| Known vulnerable dependencies | OSV-Scanner | v2.7.1 |
| GitHub Actions workflows | zizmor (security) and actionlint (correctness) | 1.33.1 and 1.7.12 |

## Install

```bash
brew install gitleaks osv-scanner actionlint     # or the release binary of each project
pipx install semgrep==1.188.0
pipx install zizmor==1.33.1
```

## Fast lane (local, under a minute)

Run only what the change touches. Every command exits non-zero on a finding.

```bash
gitleaks git --staged --redact                        # staged changes, before the commit
semgrep scan --config p/default --error --baseline-commit origin/main   # only findings the branch adds
osv-scanner scan source -r .                          # when a manifest or lockfile changed
zizmor --offline .github/workflows && actionlint      # when a workflow changed
```

`--baseline-commit` needs a clean tree (it aborts on unstaged changes); commit or run on the branch.

## Slow lane (CI gate)

Copy `templates/ci/security.yml` of this repository into `.github/workflows/`. Each job runs only when
its paths change, with a read-only token, every action pinned by commit SHA and every binary checked
by sha256. Make the jobs required in branch protection: then a red job blocks the merge.

## Reading the result

- gitleaks: exit 1 and one finding per secret. A real secret is revoked and rotated first, then removed
  from history; deleting the line is not enough.
- Semgrep: `--error` gives exit 1 on any finding. Each finding has rule id, file:line and a message.
  Triage each as true positive (fix), false positive (`# nosemgrep: <rule-id>` with a one-line reason
  in the same PR), or accepted risk (human, see below).
- OSV-Scanner: exit 1 when a vulnerability is found; the table lists package, version, advisory id and
  the fixed version when one exists.
- zizmor and actionlint: exit non-zero with the rule name (`template-injection`, `excessive-permissions`,
  `unpinned-uses`). Fix in the workflow; never silence a `pull_request_target` finding without review.

## Only a human decides

- Accepting a finding as risk (who, why, until when), and every `nosemgrep` or allowlist entry.
- Whether a leaked secret was used (logs of the provider) and who must be told.
- Whether a red scanner may be bypassed for a hotfix; the default is no.

## Sources (checked 2026-12-09)

- https://github.com/gitleaks/gitleaks (README: `git`, `dir`, `--staged`, pre-commit hook)
- https://semgrep.dev/docs/cli-reference (`--error`, `--baseline-commit`)
- https://google.github.io/osv-scanner/usage/scan-source (`scan source -r`)
- https://docs.zizmor.sh/usage/ (`--offline`, `--min-severity`)
- https://github.com/rhysd/actionlint (usage)
