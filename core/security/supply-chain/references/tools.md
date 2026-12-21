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
changed=$(mktemp); git diff --name-only origin/<base>... > "$changed" || echo "not covered: git diff failed"
grep -E '(package\.json|package-lock\.json|npm-shrinkwrap\.json|pnpm-lock\.yaml|yarn\.lock|bun\.lockb?|pyproject\.toml|poetry\.lock|pdm\.lock|uv\.lock|Pipfile(\.lock)?|requirements.*\.txt|Cargo\.(toml|lock)|\.csproj|packages\.lock\.json|go\.(mod|sum)|Gemfile(\.lock)?|composer\.(json|lock)|gradle\.lockfile)$' "$changed"
```

A lockfile in the output, or a manifest whose dependency section changed: move to the slow lane. A
`git diff` that failed is not covered, never "unchanged".

## Slow lane (CI gate and review)

```bash
osv-scanner scan source -r . --format json > osv-head.json     # vulnerabilities and MAL- records of the change
base="$(mktemp -d)/base" && git worktree add "$base" <merge base> && osv-scanner scan source -r "$base" --format json > osv-base.json
osv-scanner scan source -r --licenses="<allow list, comma separated>" .   # profile list; none: the allow row of sbom-license.md, whole
scorecard --repo=github.com/<owner>/<project>                  # needs GITHUB_AUTH_TOKEN with read scope
```

In CI, the `deps` job of `templates/ci/security.yml` runs OSV-Scanner on every change to a manifest
or lockfile. Install in CI with scripts disabled when the ecosystem allows it (`npm ci --ignore-scripts`,
`pip install --require-hashes`).

## Reading the result

- OSV-Scanner exit 1: a vulnerability, a malicious package (`MAL-` id) or a license outside the list.
  `MAL-` is never accepted: remove the package and rotate any secret present on the machine that
  installed it.
- OSV-Scanner exit 127 (error), 128 (no package found) or 129 (API failed): not covered, never clean.
- License violation: on the deny list it is BLOCK, any other one is REVIEW (`references/sbom-license.md`).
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
