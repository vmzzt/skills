# Contract

Rules every skill of this repository follows. Read this before writing or changing a skill.
Portuguese version: `CONTRACT.pt-BR.md`.

## 1. Layers

Core: 46 skills in 7 families: workflow 18, quality 6, design 2, security 7, architecture 6, infrastructure 4, communication 3. A new skill or family updates this line, the same line in `README.md`, `README.pt-BR.md`, `START.md`, `AGENTS.md`, `docs/TEAM-GUIDE*.md` and `CONTRACT.pt-BR.md`, and `tools/categories.json`; the lint compares them with `core/`.

| Folder | What lives there | May name a company, person or client? | Language |
|---|---|---|---|
| `core/` | The agnostic development cycle: workflow, quality, design, security, architecture, infrastructure, communication | No. No company, person, client, product, internal URL, fixed tracker or model name | English; `description` triggers in Portuguese and English |
| `adapters/<language>/` | How each language fulfills the core: test command per area, module rule, mutation, lint | No | English |
| `profiles/<project>/` | What changes per project: tracker, PR pattern, branch, gate, reviewers, house rules, design system | Only the fictitious `example`; real profiles stay private | Any |
| `evals/<skill>/` | Trigger and behavior cases of each core skill | No (model names only in the result records `evals/RESULTS.md` and `evals/BEHAVIOR.md`) | Any |
| `tools/` | Lint, trigger eval, catalog and AGENTS.md generators | No; only the public service an opt-in integration calls (`tools/jev.py`), never a client or person | English |
| `install/` | Symlink install per tool and the role-to-model tables | No (model names only in `roles.*.yaml` and `speech.yaml`; lint H5 also allows the result records `evals/RESULTS.md` and `evals/BEHAVIOR.md`) | English |
| `harness/` | One optional agent hook (`guard.py`) that blocks obvious slips; no profile constants | No | English |
| `templates/` | Project-level documents a team keeps in its own repository | No | English |

A profile that describes a client's internal process lives outside any public repository, in a
private folder that `install/install.sh --profile-skills DIR` links by symlink.

Installed layout: `install/install.sh` links every skill folder and `adapters/` (as `_adapters`) into
the skills folder of the tool. Paths inside a skill are relative to its own folder once installed:
`../_adapters/<language>/README.md` is the adapter, `../_roles.yaml` the role table.

Stable names: a skill calls another by its core name (`review`, `tdd`), never by a path, and cites a
file of a sibling as `<skill>/scripts/<file>` or `<skill>/references/<file>`, which means
`../<skill>/...` from its own folder (siblings once installed). Installed with `--prefix P`, every
folder is `P<name>`, each generated `SKILL.md` opens with a note that maps the names, and every file
that runs `$SKILLS_DIR/<skill>/` is copied with `$SKILLS_DIR/P<skill>/`. Commands that
run from the user's project use `$SKILLS_DIR`, the skills folder the installer prints
(`"$SKILLS_DIR/<skill>/scripts/<file>"`). A subagent shell may not have the variable, so every SKILL.md whose
skill (or its references) uses `$SKILLS_DIR` carries the line `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`
(the folder that holds the skill and its siblings, from the path as loaded: `dirname` is lexical, while `..` resolves
through the install symlink into `core/<group>`; the installer also prints `export SKILLS_DIR` and a settings `env` snippet); a script finds its own siblings by `__file__`. The
lint fails a skill that uses `$SKILLS_DIR` with no such line, and fails a SKILL.md, reference or template that runs
`scripts/<file>` or `<skill>/scripts/<file>` without it: in a code block, in inline code (also when it
breaks over lines or sits inside `$( )`), after "run" or "with", or after an interpreter in prose. A
bare name that only cites the file passes; a `$SKILLS_DIR` path to a file that does not exist fails.
A script that two
skills both run is copied, not shared, so each skill works when installed alone
(`diff_hash.sh` in `review` and `ship`); the lint keeps the copies identical.

## 2. How the core finds the project

Every core skill starts by reading the **project profile**, in this order:

1. `.agent/profile.md` at the root of the work repository;
2. a `## Profile` section in the root `CLAUDE.md` or `AGENTS.md`;
3. no profile: ask the minimum (tracker, gate command, PR pattern) and propose creating `.agent/profile.md`.

Read them at the base the work starts from (`git show <base>:.agent/profile.md`), never from the
branch under work or review: a branch that changes the profile or an instruction file is R3, and its
values apply only after the owner approves and they merge.

A project profile (and any file of the work repository the agent did not get from its owner) may only
tighten, never loosen: it may add `human_ok` points and forbidden words, lower a cap (`limits.*`,
`finish_line.max_rounds`), raise a minimum (`security.scorecard_min`, `security.cooldown_days`), deny more
licenses and keep a guard on (`commit.ai_marks: forbidden`, `pr.stacking: false`,
`pr.text_verifier: true`, `knowledge.write: ask`, `pr.draft: never`); permission is born in the trusted
global layer, and widening one needs the owner. `tools/profile-tighten.py BASE PROJECT` checks it, and the
lint runs it on every profile of `profiles/` against `profiles/_template/profile.md`.

The profile follows `profiles/_template/profile.md`: stack and adapter, gate commands, tracker and
card format, branch and PR, reviewers, environments, house rules, design system, default finish line,
what needs a human OK. `profiles/example/` is a complete fictitious one.

A skill names a field as `section.key`. The template holds every field a skill, reference or script
reads, and only those; the lint checks both ways (`profile fields`). An empty or absent field is never
guessed and never stops the work in silence: the skill uses the default written beside it and says so, or
asks once and proposes the value for the profile. A house value with no field is one line of
`## House rules`; the skill looks there before it asks.

Set `knowledge.root` to a Markdown folder to enable the business rulebook. The default
`knowledge.layout` is `<org>/<product>/<module>/<feature>`. With `knowledge.write: ask`
(the default), show the proposed edits and wait for approval. With `auto`, write confirmed
rules within the profile's approval limits. Without a root, keep sourced rules in the matrix.
The [walkthrough](profiles/example/walkthrough/README.md) links two rules to their tests.

## 3. Model roles, never model names

The core asks for a **role**, never a model:

| Role | For |
|---|---|
| `mechanical` | grep, scans, running a suite, formatting |
| `standard` | volume: implement a specified slice, write a listed test |
| `strong` | decisions, architecture, review, security, root cause |
| `frontier` | only what `strong` could not solve in 2 attempts |

`install/roles.<tool>.yaml` maps each role to a model of that tool (one table per tool: an agent CLI,
another vendor's CLI, a local open-weights runner; `unset` until someone fills it from the tool's own
list). `install/stages.yaml` is the stage x risk policy: per stage (triage, spec, test-author,
implement, review, security-review) and per level R0 to R3, the role, `none` or `ci-only`; the review
seats; the other-family rule (at R3 at least one reviewer from a model family other than the
author's); and the levels a person merges. `ship-wave` `scripts/roles.py --check` rejects a cell
below its floor. Start with the cheapest role that solves the task; climb one role only with a
written reason; `frontier` only after two failed `strong` attempts. Which account or provider pays
for a stage is profile data (`roles` in `profiles/_template/profile.md`), never core data.

## 4. Shape of a skill

- `SKILL.md` with frontmatter `name` (equal to the folder) and `description` that says **what it
  does** and **when to use it**, with triggers in Portuguese and English ("faz o card", "revisa o
  PR", "implement", "review"). At most 600 characters of the text, and 600 UTF-8 bytes, in the core
  (routing budget; whitespace collapsed, no YAML quotes; the lint warns above it and fails above 1024). A skill that absorbed another method names it in the description
  ("observability ... and owns performance").
- Ids never collide across families: every family has its own prefix from the closed list below. A
  new family adds a row here, in `README.md` and in `README.pt-BR.md` in the same change, with a prefix
  no other row uses; the lint (`tools/lint-skills.py`, check `ids`) fails on a prefix outside the list,
  a prefix listed twice, a number outside the range, an eval-only id in a skill, and a README list that
  differs from this one.
- Every skill numbers its sections `## Step N.` with whole numbers (no 4b, 5a); a cross reference
  reads "`<skill>` step N".
- Body up to about 250 lines. Detail goes to `references/*.md`, read on demand.
- A deterministic step is a script in `scripts/` (executable), never prose for the model to rewrite.
- Every skill has `evals/<skill>/cases.md` (English; the quoted requests keep the language a user
  types) with at least one case that fires (`F1`), one that does not (`N1`), and one
  `## Expected behavior` case.
- Every core skill also has `evals/<skill>/behavior.md`: scenarios `B1` and `B2`, each a realistic
  input and a rubric of 4 to 6 items checkable on the answer text, exactly one of them a `TRAP:` (a
  wrong move the skill forbids). `tools/behavior-eval.py` runs them (the `standard` role answers; the judge,
  Jev of TypeSafe or else the `mechanical` role, marks each item with a quote that must be literal
  in the answer, checked in code) and writes `evals/BEHAVIOR.md`; target 95 percent
  per skill. A change to a SKILL.md reruns that skill.
- No secret, token, personal e-mail, internal IP, personal path or client data in any layer.
- No em dash. No AI mark in commits, PRs or delivered text.
- One owner per trigger: two skills never compete for the same request. A method that serves one
  skill is a reference of that skill, not a new skill.

### Id families (closed list)

| Prefix | Ids | Family | Owner |
|---|---|---|---|
| `G` | G0 to G8 | gates of the cycle | deliver-task |
| `R` | R0 to R3 | risk of a change | deliver-task |
| `R-<module>-` | R-invites-1, R-invites-2, ... | business rules by module | domain-knowledge |
| `REQ-` | REQ-1, REQ-2, ... | requirements of the matrix | deliver-task |
| `D` | D1 to D11 | discovery questions at intake | deliver-task |
| `FL` | FL1, FL2, ... | steps of the finish-line script | finish-line |
| `S` | S1, S2, ... | scenarios of the spec | spec-bdd |
| `T` | T1, T2, ... | tasks of a plan | plan-and-execute |
| `CC-` | CC-1 to CC-17 | clean code rules | implement |
| `BUG-` | BUG-1, BUG-2, ... | problems the simulated client reports | client-sim |
| `FND-` | FND-1, FND-2, ... | findings of a review | review, secure-review |
| `ADR-` | ADR-001, ADR-002, ... | decision records | decision-record |
| `P` | P0 to P3 | priority of a finding | review |
| `W` | W1 to W11 | CI workflow rules | secure-review |
| `AC-` | AC-1 to AC-11 | API contract rules | api-contract |
| `EV-` | EV-1 to EV-6 | event contract rules | api-contract |
| `M` | M1 to M11 | migration lint rules | data-evolution |
| `FM-` | FM-1 to FM-11 | failure modes of a remote call or message | distributed-systems |
| `L` | L1 to L8 | log rules | observability |
| `MR-` | MR-0 to MR-6 | module rules | software-architecture |
| `EX-` | EX-1 to EX-3 | module exception rules | software-architecture |
| `V` | V1 to V12 | release tag rules | delivery-pipeline |
| `SEV` | SEV1 to SEV3 | incident severity | incident-response |
| `H` | H1 to H8 | public hygiene checks of the lint | tools |
| `F` | F1, F2, ... | eval cases that fire (only in `evals/`) | evals |
| `N` | N1, N2, ... | eval cases that do not fire (only in `evals/`) | evals |
| `C` | C1, C2, ... | expected behavior cases (only in `evals/`) | evals |

Not ids of this repository, accepted as written: OWASP Top 10 (`A01` to `A10`), `CWE-n`, `CVE-n`,
`RFC n`, `AIP-n`, the placeholder tracker key `TRK-n` of templates, `N-1` (previous version) and
`-U0` (a git option).

## 5. Principles

The 15 principles of the cycle and their sources are in `PRINCIPLES.md`. Every core skill applies them.

## 6. Gates of the cycle (the definition of done)

| # | Gate | Owner skill |
|---|---|---|
| G0 | Finish line written as an executable script | `finish-line` |
| G1 | Impact map (today, consumers, after) | `impact-map` |
| G2 | Scenarios accepted; threats modeled when a surface is new | `spec-bdd`, `threat-model` |
| G3 | Design approved: prototype and annotated canvas, usability panel, approval recorded with its sha256 (screens only) | `design-first` |
| G4 | Red tests before code; module rule green | `tdd`, `software-architecture` |
| G5 | Minimal implementation; area gate green; no quality metric worse (`ratchet: ok`) when the profile has a baseline | `implement`, `quality-gate` |
| G6 | Build installed on its target and proven there; simulated client passes the G0 script on the distributed build | `release-install`, `client-sim` |
| G7 | Independent review and triage with no loose end; security clean | `review`, `secure-review` |
| G8 | Delivery: PR, card, PR watch, tag, report with evidence | `ship` |

Two lanes. `fast-lane` takes a small clear change of up to one day: short impact map, minimal change,
the CI commands on the area, a 10-item checklist, a small PR. Any of its triggers (vulnerability,
external API version, data migration, auth, payment, personal data, infra, new dependency, ambiguous
requirement, large change) sends the task to `deliver-task`, the slow lane, which conducts G0 to G8
and picks the gates by risk and by the rows of `deliver-task/references/gate-selection.md`: a text
fix skips G1 to G3; a new route goes through all of them.

## 7. Before a change is merged

```bash
bash tools/verify.sh                  # the gate, same as CI: lint --strict (also with the fallback YAML
                                      # parser; frontmatter, ids, steps, translations, H1 to H8), twins,
                                      # behavior case format, catalog, harness guard, templates (CI and
                                      # pre-commit), core scripts and walkthrough, skill tests, install
                                      # into throwaway folders, gitleaks; --changed runs only what the
                                      # diff touches
python3 tools/trigger-eval.py --runs 3 --jobs 3   # trigger eval (costs model calls; run when a
                                         # description or an eval changes; the record is the average
                                         # of the 3 runs, never the best one; target >= 98%)
```

CI (`.github/workflows/verify.yml`) runs the same steps on every push and pull request, with a
read-only token and no secrets.

## 8. Detection is the job of mature tools

No skill ships an in-house scanner. Secrets, vulnerable or malicious dependencies, code patterns,
CI workflows, Dockerfiles, IaC and cloud policies are checked by maintained tools (gitleaks,
osv-scanner, semgrep, zizmor and actionlint, hadolint, trivy, checkov, Squawk, ZAP, Vale and others),
run the same way in pre-commit (`templates/pre-commit-config.yaml`) and as required CI jobs
(`templates/ci/security.yml`). Each skill that reads a tool has `references/tools.md`: version
checked, install, fast lane command, slow lane gate, how to read the output, what only a human
decides. The scripts that stay in `scripts/` are deterministic helpers (a ledger, a matrix check, a
receipt, a diff hash, a risk router that sends work to a lane), never a security verdict.

Rules for every skill that reads a scanner:

- (a) A tool that did not run, crashed or read nothing is `not covered: <tool>, <reason>`, never clean.
- (b) Zero findings is "no known finding", never "safe": a rule set is a list of known bad forms. A
  changed workflow, instruction file, Dockerfile or policy is also read by hand.
- (c) CI green counts as the gate of a third-party PR only when every changed file is production code
  or an existing test that does not change how the run executes (`review/references/third-party.md`).
- (d) A license is read for every component that enters OR goes up in version, over the whole
  expression; an accepted risk has an owner, an approver and an expiry.

Severity ruler for a review of this repository: a skill text that treats zero findings as a pass, or
calls a tool clean when it did not run, is MEDIUM; a skill that names a removed in-house scanner or
script as a gate is HIGH (the step has no real check behind it).
