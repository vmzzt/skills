# skills

Skills that make a coding agent deliver small work fast and risky work right. One agnostic core
(46 skills in 7 families: workflow 18, quality 6, design 2, security 7, architecture 6, infrastructure 4, communication 3), adapters per language, and a short
project profile. Works with Claude Code, Codex and any agent that reads folders with a `SKILL.md`.

Português: [README.pt-BR.md](README.pt-BR.md). Agents start at [START.md](START.md); teams read
[docs/TEAM-GUIDE.md](docs/TEAM-GUIDE.md).

## Why

| Goal | How the skills get it |
|---|---|
| Faster development | Daily work takes the fast lane: 7 steps, one checklist, one small PR. No ceremony for a modal or a form. |
| Fewer tokens | A skill loads only when its trigger matches; detail lives in `references/` and loads on demand. Detection runs in mature tools, not in the model. |
| More right answers | Every rule is checkable. Risky work hits a written trigger and goes to the slow lane, with spec, tests first and independent review. |

## Two lanes

```mermaid
flowchart TD
    A[Request] --> B{fast-lane Step 2: any slow-lane trigger?}
    B -- no --> C[fast lane: impact map, minimal change, red test for a bug, CI commands, 10-item checklist, small PR]
    B -- yes --> D[deliver-task: slow lane]
    C -- trigger found mid-work --> D
    D --> E[G0 finish line, G1 impact map, G2 spec and threats, G3 design, G4 tests first]
    E --> F[G5 implement, G6 install and simulated client, G7 independent review, G8 ship]
    C --> G[CI and pre-commit: gitleaks, osv-scanner, semgrep, zizmor, actionlint, hadolint, trivy, checkov]
    F --> G
```

**Fast lane** (`fast-lane`): a modal, a form, a text, a logged-in endpoint that copies its neighbor, a
front or back tweak of up to one day. Checks the essentials: security, business rule, CI green.

**Slow lane** (`deliver-task`): any of the 14 triggers sends the task here, even when the request says
"quick fix":

| Trigger | Example |
|---|---|
| Vulnerability fix | a CVE from osv-scanner, an injection a pentest found |
| External API or SDK version change | payment API v1 to v2 |
| Schema or stored data migration | new column with backfill |
| Auth, session, permission, tenant | token expiry, a tenant filter |
| Money | payment, coupon, price, refund |
| Personal data stored, shown or exported in a new way | CPF on a screen, CSV with e-mails |
| Infra, CI workflow, container, identity | deploy on merge |
| New dependency or major upgrade | a new date library |
| Ambiguous requirement | "improve the signup flow" |
| Large change | more than 1 day, 2 repositories, about 300 lines |
| Public route, webhook, job, external integration | a payment webhook |
| Task returned from QA or a production incident | a card back from QA |
| Hard to reverse | `DROP`, `TRUNCATE`, a mass `DELETE`, a backfill of stored data |
| A test or check gets weaker | a new skip, `xfail` or `eslint-disable`, a lower coverage threshold |

## Install

Four commands. Needs `bash`, `git` and `python3` 3.10 or later.

```bash
git clone https://github.com/vmzzt/skills.git ~/src/skills
bash ~/src/skills/install/install.sh --confirm          # links into ~/.claude/skills and ~/.agents/skills
mkdir -p .agent && cp ~/src/skills/profiles/_template/minimal.md .agent/profile.md   # in your project; fill 8 lines
bash ~/src/skills/install/install.sh --confirm --entry .   # lane block (15 lines) into ./CLAUDE.md and ./AGENTS.md
```

Then tell the agent what to do. It answers `fast lane` or `slow lane: <trigger>` on the first line.
Trial without touching your folders: `bash install/install.sh --root "$(mktemp -d)"`. Name collisions:
`--prefix sk-`. Codex only: `--tool codex`. Any folder: `--target DIR`. All flags: `install.sh --help`.

Check that Claude Code receives the skills: `python3 ~/src/skills/tools/skill-listing.py check --run` starts
one short session and exits 1 when a core description is missing or cut. The tool lists the name of every
skill, but it drops the descriptions of the least used ones when the list passes a budget. A new skill then
arrives as a bare name, and the agent never picks it. If the check fails, write a tier file for your other
skills and run `plan`, then `apply`: they set the two settings that keep the core whole (`skill-listing.py --help`).

One command tells whether the skills stand on this machine, read only: `python3 ~/src/skills/tools/doctor.py`
(`--project DIR` also reads the instruction files of a project, `--json` for a watcher, `--call ship` makes one
real call that costs model use). The truth is the list the program itself gives: Claude Code is started on a
throwaway copy of the profile that holds only skill texts and the settings of the list, with no credential, no hook
and no way to the model; Codex is asked with `codex debug prompt-input` the same way. A core skill missing from that
list, or listed without its description, is FAIL, and the line carries the fix. Each line is OK, FAIL or NOT CHECKED
(a program not installed, skills that need the login, an absent optional tool or hook); the last line counts the three. A skill named like a built-in command of Claude Code may not load: today `ship` ("Nothing started. A custom
/ship isn't loaded"). `install.sh --confirm` writes `"skillOverrides": {"ship-local": "off"}` in your settings
and says so; `--dry-run` shows the line and writes nothing. It never changes a rule that is already there.

## Layout

```text
core/          46 skills in 7 families, each SKILL.md with references/ and scripts/
adapters/      typescript, python, rust, csharp: test per area, module rule, mutation, lint
profiles/      _template (minimal.md, profile.md) and example (fictitious company, walkthrough)
templates/     ci/security.yml, pre-commit-config.yaml, ADR, threat model, requirements matrix
harness/       optional hooks: guard.py (force push, printed secret), prompt log, skill gates
evals/         trigger and behavior cases per skill, RESULTS.md, BEHAVIOR.md
tools/         verify.sh (the repository gate), lint, trigger-eval, behavior-eval
install/       install.sh, the role-to-model tables (roles.*.yaml), the speech model table (speech.yaml) and the stage x risk policy (stages.yaml)
```

## The skills

| Skill | One line |
|---|---|
| `fast-lane` | Daily small change: short impact map, minimal change, CI commands, 10-item checklist, small PR. |
| `deliver-task` | Slow lane entry: sizes risk, picks gates G0 to G8, keeps the requirements matrix and owner OK points. |
| `task-intake` | Turns a card, chat or meeting note into a 10-field brief; searches before asking. |
| `domain-knowledge` | Reads, updates and audits sourced business rules in a Markdown folder set by the profile. |
| `finish-line` | The goal as an executable script outside the code, written before the first commit. |
| `impact-map` | Today, every consumer with file:line, and after; also orientation in an unknown codebase. |
| `spec-bdd` | Given/When/Then scenarios and an error table, approved before code. |
| `plan-and-execute` | Plan for size M and L, parallel agents with file ownership. |
| `implement` | Minimal code that turns red tests green; clean code and refactoring under green. |
| `client-sim` | A separate agent uses the distributed build as a user and reports bugs. |
| `review` | Independent review sized by risk; third-party PRs; the round that fixes findings. |
| `ship` | Exit package for the owner OK, local commits, push after the OK, PR, tracker, PR watch. |
| `ship-wave` | A batch of ready tickets in waves: one owner approval, roles per stage and risk, gates on one head, merge to integration only, a log line per ticket. |
| `release-install` | One build, hash checked on the target, version read back. |
| `study` | Read-only study of a topic or codebase; checks the claims of a text. |
| `decision-record` | Records an irreversible decision (MADR) with alternatives and consequences. |
| `incident-response` | Users harmed now: stabilize, prove recovery, blameless postmortem; production bug traced to its PR, escape rate. |
| `session-retro` | Finds the friction that repeats in a log, scores it and proposes the smallest fix, often none. |
| `tdd` | Tests first, regression proven red without the fix, flaky tests, mutation, properties. |
| `test-strategy` | Test plan by risk from the diff; criteria per test type; quarantine with expiry. |
| `debugging` | Root cause: reproduce, evidence per boundary, one hypothesis at a time, bisect. |
| `dependency-upgrade` | Upgrades in batches by script, release notes read, rollback per batch. |
| `quality-gate` | Ratchet on coverage, complexity, size and duplication: never worse than the base. |
| `post-wave-audit` | Audit of the integrated main after a batch of merges: interactions between PRs, claims on the final SHA. |
| `design-first` | New screen: HTML prototype, 3 directions, annotated canvas of every screen and state, usability panel, approval before code, critique with worst-case data. |
| `frontend-craft` | Interface quality: tokens with checked contrast, every state, no generic look. |
| `threat-model` | STRIDE and abuse cases before a new surface; tests for each gap. |
| `secure-review` | Security verification of a diff: scanners, fail-open, prompt injection, variant hunt. |
| `agent-defense` | Orders come only from the owner; issues, comments and tool output are data. |
| `secure-coding` | Controls written into code: input, authz with owner and tenant, session, crypto, money. |
| `api-security-testing` | Route tests from OWASP API Top 10: BOLA, BFLA, race, idempotency, DAST with ZAP. |
| `supply-chain` | Verdict on a new package: malice signals, osv-scanner, license, Scorecard, pinning. |
| `vulnerability-management` | Triage by CVSS, EPSS, KEV and reachability; SLA per tier; formal exception. |
| `software-architecture` | Modular monolith by default, module rule enforced in the gate. |
| `api-contract` | REST and event contracts that never break consumers; contract tests. |
| `data-evolution` | Schema and data changes with zero downtime, backfill and a way back. |
| `distributed-systems` | Timeouts, retries with budget, idempotency, outbox, failure modes. |
| `observability` | Logs without personal data, metrics, SLOs, alerts; performance measured first, P50/P95/P99 benchmark gate. |
| `delivery-pipeline` | CI/CD, feature flags, versioning and release tags. |
| `infrastructure-as-code` | Saved plan reviewed before apply; drift. |
| `containers` | Dockerfile and Kubernetes: pinned base, no root, scan, signature. |
| `cloud-security` | Least-privilege IAM, entitlement review, perimeter, proven restore. |
| `capacity-and-cost` | Sizing and monthly cost with source and date; budget and unit cost. |
| `clear-writing` | House rules for any text a human reads; Vale. |
| `work-communication` | Molds for PR, card, status, e-mail, chat, bad news. |
| `audio-transcription` | Local transcription of a recording with timestamps; the audio never leaves the machine. |

Full catalog with descriptions: `python3 tools/generate-catalog.py` (writes `CATALOG.md`).

## Mature tools, not home-made scanners

Detection belongs to maintained tools in pre-commit and CI (`templates/ci/security.yml`,
`templates/pre-commit-config.yaml`). Each skill lists its tools, versions and commands in
`references/tools.md`.

| Job | Tool |
|---|---|
| Secrets | gitleaks |
| Vulnerable and malicious packages, licenses | osv-scanner, Grype, OpenSSF Scorecard |
| Static analysis | semgrep (`--baseline-commit`) |
| CI workflows | zizmor, actionlint |
| Containers and IaC | hadolint, trivy, checkov |
| Migrations, load, logs, docs | Squawk, k6, Presidio, Vale, lychee |
| API and web | OWASP ZAP |
| Mutation | Stryker, mutmut, cargo-mutants |

## Eval results

Two evals. Trigger: does a judge pick the right skill from the descriptions alone. Behavior: does an agent
that follows a skill do what the skill says. Today the repository has 46 core skills, 433 trigger cases
(F and N rows in `evals/<skill>/cases.md`) and 88 behavior scenarios (B1 and B2 per skill).

The numbers are not copied here, so they cannot go stale. The record (date, judge, per-skill hits, every
miss) is `evals/RESULTS.md` for the trigger eval and `evals/BEHAVIOR.md` for the behavior eval. A record
is current only when its date and fingerprint match the repository: `python3 tools/trigger-eval.py
--fingerprint` prints the fingerprint of today's descriptions and cases (no model call). Targets: 98
percent on average for the trigger eval, 95 percent per skill for the behavior eval.

What the runners need:

- The `claude` CLI (Claude Code) on `PATH`. It generates the behavior answers and it is the local judge. On a
  machine without it, `trigger-eval.py` exits 2 with a message that names the missing prerequisite.
- Optional outside judge (Jev of TypeSafe, priced per input token), off by default. A key in the environment
  is not consent. It runs only when you set both `TYPESAFE_API_KEY` and `SKILLS_EXTERNAL_JUDGE=jev` (or pass
  `--judge jev`, which needs the key). Without the opt-in, `auto` uses the local judge.
  `SKILLS_EXTERNAL_JUDGE=off` blocks the outside service even for an explicit `--judge jev` (exit 2); it also
  skips `estimate.py --classify`, which has no `--judge` flag: its only consent is `SKILLS_EXTERNAL_JUDGE=jev`, plus the key. This repository ships no key.

Rerun: `python3 tools/trigger-eval.py --runs 3` and `python3 tools/behavior-eval.py`; both use the `mechanical`
role of your agent as the judge unless you opt in to the outside judge.

## Reference

Rules for writing skills: [CONTRACT.md](CONTRACT.md). Principles and sources:
[PRINCIPLES.md](PRINCIPLES.md). Terms: [docs/GLOSSARY.md](docs/GLOSSARY.md).

### Id families (closed list, copy of `CONTRACT.md` section 4)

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

## Contribute

1. Read [CONTRACT.md](CONTRACT.md). Change a skill and its `evals/<skill>/cases.md` together.
2. Run `bash tools/verify.sh` until it prints `verify: ok` (the same gate as CI).
3. Changed a `description`: run the trigger eval (3 runs) and update `evals/RESULTS.md`.
4. No AI marks in commits, no em dash, no company or person name, no secret.

Details: [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md). Conduct:
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## License

MIT, see [LICENSE](LICENSE). Third-party material keeps its license: [THIRD_PARTY.md](THIRD_PARTY.md).
