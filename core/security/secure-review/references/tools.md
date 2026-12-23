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

Run only what the change touches, from the root of the repository, with the branch under review checked out and committed.

```bash
target=origin/main                                    # the base branch of the PR, fetched
base="$(git merge-base "$target" HEAD)"               # empty: the scans below refuse to run
trusted="$(mktemp -d)"                                # scanner config as the base has it, never the branch's copy
git show "${base:?no merge base}:.gitleaks.toml" >"${trusted:?no temporary folder}/gitleaks.toml" 2>/dev/null \
  || printf '[extend]\nuseDefault = true\n' >"$trusted/gitleaks.toml"
# review: every commit of the branch, what a merge itself typed (--remerge-diff) and files marked binary (--text) included
head="$(git rev-parse HEAD)"; git_dir="$(git rev-parse --absolute-git-dir)"
(cd "${trusted:?no temporary folder}" && gitleaks git -v --redact --config gitleaks.toml --gitleaks-ignore-path . --ignore-gitleaks-allow \
  --log-opts="--remerge-diff --text ${base:?no merge base}..$head" "$git_dir")
gitleaks git -v --staged --redact                     # author, before the commit: the staged diff only
git archive "${base:?no merge base}" .semgrep | tar -x -C "$trusted"   # the rules path of the repository, as the base has it
semgrep scan --metrics=off --disable-nosem --x-ignore-semgrepignore-files --config "${trusted:?no temporary folder}/.semgrep" --error --baseline-commit "${base:?no merge base}"   # only findings the branch adds
osv-scanner scan source -r .                          # when a manifest or lockfile changed
zizmor --offline .github/workflows && actionlint      # when a workflow changed
```

- A review always runs the `--log-opts` line. With nothing staged, `--staged` prints "no leaks found" on a
  branch full of secrets. It scans the git folder, not the checkout, so a `.gitleaksignore` of the branch
  is not read. `--remerge-diff` (git 2.35 or later) leaves out what a merge brought from the target.
- `0 commits scanned` on that line is `not covered: gitleaks, empty or wrong range`, also with "no leaks
  found" and exit 0: gitleaks exits 0 when git refuses the range.
- A `.gitleaks.toml` that extends a file by `path` stops with a load error: copy that file from the base
  (`git show "$base:<path>"`) to the same path under `$trusted`, never from the checkout.
- `Targets scanned: 0` in semgrep while code changed is `not covered: semgrep`, also with exit 0.
- A branch that changes what a scanner skips (`.gitleaks.toml`, `.gitleaksignore`, `.semgrepignore`,
  `osv-scanner.toml`, `zizmor.yml`, `actionlint.yaml`, `.gitattributes`, or a new `gitleaks:allow`, `nosemgrep` or
  `zizmor: ignore` comment) is a finding
  that blocks until a human accepts it; the
  gitleaks and semgrep lines ignore the comments, so an accepted one shows again: check its reason.
- No semgrep rules in the repository: `--config p/default`, still with `--metrics=off`, and the report says
  "registry rules, not pinned".
- Commit before a `--baseline-commit` scan: an uncommitted change may or may not be read.

## Slow lane (CI gate)

Copy `templates/ci/security.yml` of this repository into `.github/workflows/`. Each job runs only when
its paths change, with a read-only token, every action pinned by commit SHA and every binary checked
by sha256. The `secrets` job takes the gitleaks config from the base, like the line above. Make the jobs
required in branch protection: then a red job blocks the merge.

## When a tool cannot run

A condition that does not hold is not a blocker and not a pass: do the trade, then copy the line, filled, to "Not covered".

| Tool | Runs only when | Accepted trade | Line for "Not covered" |
|---|---|---|---|
| ZAP baseline | the change answers somewhere that is ours: staging, the distributed build, or a local run on 127.0.0.1 with synthetic data | a request matrix by hand: each changed route with no session, another owner, another role, an invalid body and a replay, with the status expected and seen (read-only task: the guard at file:line that gives it); plus mutation of the security code | `not covered: ZAP, nothing running to test; request matrix (<n> rows) and <m> mutants of the security code instead` |
| CodeQL | its license covers this repository (an open source codebase, or a paid GitHub Advanced Security license) and it supports the language | semgrep with flow: a `mode: taint` rule from each changed input to its sinks (`static-analysis.md`) | `not covered: CodeQL, no license for this repository; semgrep taint (<n> rules) instead` |
| mutation of security code | the tests of the guard run here | read-only task: the guard removed on paper, with the name of the test that would fail; no such test is a finding | `not covered: mutation, <reason>; guard and test read: <test>` |
| any other scanner of this skill | it is installed | the files it reads, read by hand against its rule list | `not covered: <tool>, not installed; read by hand: <files>` |

Installing a tool to clear a line is a change of the machine: only with the owner OK, never inside a review.

## Reading the result

- gitleaks: exit 1 and one finding per secret; exit 0 counts only with the commits scanned above 0. A real secret is revoked and rotated first, then removed
  from history; deleting the line is not enough.
- Semgrep: `--error` gives exit 1 on any finding. Each finding has rule id, file:line and a message.
  Triage each as true positive (fix), false positive (`# nosemgrep: <rule-id>` with a one-line reason
  in the same PR), or accepted risk (human, see below).
- OSV-Scanner: exit 1 when a vulnerability is found; the table lists package, version, advisory id and
  the fixed version when one exists. Exit 127 (error, for example no network) or 128 (no package source
  found) is `not covered: osv-scanner, <reason>`, whatever the summary line says.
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
- https://github.com/github/codeql-cli-binaries/blob/main/LICENSE.md (checked 2026-12-22: analysis and CI only for an
  open source codebase, or under a paid GitHub Advanced Security license)
