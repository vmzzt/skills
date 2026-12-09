# Tools: supply-chain

A new or upgraded dependency is checked by mature tools. The skill gathers their output into the
decision; it does not run its own malice heuristics or sandbox.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Known vulnerabilities and known malicious packages (OSV `MAL-` records) | OSV-Scanner | v2.7.1 |
| License of every package that enters or goes up | OSV-Scanner `--licenses` | v2.7.1 |
| Health of the source project (maintenance, branch protection, signed releases) | OpenSSF Scorecard | latest release |
| SBOM | `sbom.sh` of this skill (wraps a mature generator) | |

## Install

```bash
brew install osv-scanner scorecard      # or the release binaries
```

## Fast lane (local)

A dependency that is new to the project is always slow lane. The fast lane only covers a lockfile that
did not change. To confirm nothing new entered:

```bash
git diff --name-only origin/main... | grep -E '(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|poetry\.lock|uv\.lock|requirements.*\.txt|Cargo\.lock|packages\.lock\.json|go\.sum)$'
```

Any output means the lockfile changed: move to the slow lane.

## Slow lane (CI gate and review)

```bash
osv-scanner scan source -r .                                   # vulnerabilities and MAL- records
osv-scanner scan source -r --licenses="MIT,Apache-2.0,BSD-2-Clause,BSD-3-Clause,ISC" .   # license allowlist
scorecard --repo=github.com/<owner>/<project>                  # needs GITHUB_AUTH_TOKEN with read scope
```

In CI, the `deps` job of `templates/ci/security.yml` runs OSV-Scanner on every change to a manifest
or lockfile. Install in CI with scripts disabled when the ecosystem allows it (`npm ci --ignore-scripts`,
`pip install --require-hashes`).

## Reading the result

- OSV-Scanner exit 1: a vulnerability, a malicious package (`MAL-` id) or a license outside the list.
  `MAL-` is never accepted: remove the package and rotate any secret present on the machine that
  installed it.
- Scorecard prints a 0 to 10 score per check. A low score is a question for the human, not a block.

## Only a human decides

- Whether the package is needed at all (fewer dependencies is the default answer).
- Accepting a license outside the list, and a low Scorecard project.
- Accepting a vulnerability with no fixed version (written exception with an end date).

## Sources (checked 2026-12-09)

- https://google.github.io/osv-scanner/usage/scan-source
- https://google.github.io/osv-scanner/usage/license-scanning (`--licenses`, SPDX ids, data from deps.dev)
- https://github.com/ossf/scorecard
- https://osv.dev (malicious package records `MAL-`)
