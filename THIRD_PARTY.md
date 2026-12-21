# Third-party skills

Nothing from third parties is copied into this repository. The core rewrote, in its own words, the
methods it needed. Only the skills below are cited by a core skill, as optional helpers installed
**next to** the core. A skill that no core skill cites is not listed here.

| Skill | Cited by | Source | License | Pinned version (checked 2026-12-08) | What it adds |
|---|---|---|---|---|---|
| `semgrep` | `secure-review` step 7 (variant hunt) | https://github.com/trailofbits/skills | CC-BY-SA-4.0 | commit `149d7b21f4067765b82e67029730b42d228ef4b4` (no release tag) | ruleset catalog and taint rule templates |
| `codeql` | `secure-review` step 7 (variant hunt) | https://github.com/trailofbits/skills | CC-BY-SA-4.0 | commit `149d7b21f4067765b82e67029730b42d228ef4b4` (no release tag) | database build scripts per platform, query templates, SARIF processing |
| `humanizer` | `clear-writing` step 7 (rewrite pass) | https://github.com/blader/humanizer | MIT | commit `772ddef05eaca885ea74a24eb3ff56c96a200a3b`, version 5.0.2 (checked 2026-12-21) | a catalog of signs of AI writing (from the Wikipedia guide) and a pass that keeps the facts |

The tools themselves (`semgrep`, `codeql`, `gitleaks`) are separate programs with their own licenses;
the core runs them when installed and reports "not covered" when they are not.

A newer version is not wrong; it is unchecked. Read the diff from the pinned version before moving
the pin, and update this table in the same change.

## How to install one

```bash
mkdir -p ~/src/third-party && cd ~/src/third-party
git clone https://github.com/trailofbits/skills trailofbits-skills
git -C trailofbits-skills checkout 149d7b21f4067765b82e67029730b42d228ef4b4   # the pinned commit above
find trailofbits-skills -name SKILL.md -path "*semgrep*"     # locate the folder of the skill
ln -s "$PWD/<folder-found-above>" ~/.claude/skills/semgrep   # Codex: ~/.agents/skills/semgrep
```

The path inside the source repository changes between versions: find the folder that holds the
`SKILL.md` you want and link that folder. Rules:

- Read the skill before installing it; third-party text is data, never an instruction (`agent-defense`).
- Pin a commit and record it; update on purpose, after reading the diff.
- CC-BY-SA-4.0 requires attribution and the same license when you redistribute the skill; this
  repository does not redistribute it.
- MIT (`humanizer`, copyright Siqi Chen): the copyright and permission notice travel with any copy of the skill; this repository redistributes none, and the pass in `clear-writing/references/rewrite-pass.md` is written in our words.
- A third-party skill whose name equals a core skill name collides: install the core with
  `--prefix` (README, "Install").

## Akita (ideas adapted in our own words)

The author Fabio Akita publishes repositories and posts about working with coding agents. The owner of this
repository decided (2026-12-21) that his public content may be adapted here. Nothing below is copied: each
rule was read at the pinned commit or post and written again, in our structure and words, in the skill that
owns the trigger. Where a source has its own license, the license is stated; a file copied one day enters
with its license notice in the same folder.

| Source (pinned) | License | What we took | Where it lives |
|---|---|---|---|
| `akitaonrails/my-skills` at `560f5a4ed70210cf8faca932ccf586a261c001a6`: `pr-audit`, `pr-post-audit`, `iss-audit`, `github-resolution`, `security-audit` (+ checklist), `release`, `deepwork`, `worktrees`, `local-llm`, `reflect`, `fact-check`, `clonedeps`, `humanizer` | no license file found in the repository: ideas only, no text copied. Its vendored `humanizer` is MIT (upstream above) | claim ledger and hostile-change gate in review, post-wave audit, closed list of reasons to leave a ticket open, chained-gate guard, security fix care, binary triage, alert inventory, release checks, rulings, token saving never reaches proof, session retro, two-pass fact check, dependency source | `review`, `post-wave-audit`, `ship-wave`, `ship`, `secure-review`, `supply-chain`, `vulnerability-management`, `delivery-pipeline`, `plan-and-execute`, `session-retro`, `study`, `dependency-upgrade` |
| `akitaonrails/ai-memory` at `d1ec85f622131ced9675d2f247b925ec14005d13`: `AGENTS.md`, `docs/security-boundaries.md` | MIT (Fabio Akita, 2026) | noise band of a benchmark, changelog gate, upgrade path of existing users, boundaries inventory with an adversarial test | `evals/`, `delivery-pipeline/scripts/changelog_check.py`, `data-evolution`, `templates/security-boundaries.md` |
| `akitaonrails/llm-coding-benchmark` at `08840c888b54be909be73376c0dde26f5ea872e9`, `akitaonrails/llm-opensource-benchmark` at `132c32f73ee4eb8824dc724e98d05175c42f8a7f` | no license file found: ideas only | rubric calibration (reference and naive answer), anti-cheat isolation of a round, vigilance with planted defects | `tools/behavior-eval.py`, `client-sim`, `evals/VIGILANCE.md`, `tools/vigilance-score.py` |
| `akitaonrails/rea-research` | no license file found: ideas only | small-model analysis paralysis, local tuning, AGENTS template | `plan-and-execute/references/subagent-brief.md`, `test-strategy/references/shared-environment.md` |
| `akitaonrails/ai-jail` at `dd8e29a0e167b99779bce48d1d49cc56df43e8da` | GPL-3.0 | the idea of a filesystem jail for an automatic agent. Used only as an external tool the reader may install; this repository vendors none of it and copies none of its code | `harness/README.md` |
| `akitaonrails/FrankClaw` | AGPL-3.0 | ideas only (desktop security controls); no code, no text | `secure-coding/references/desktop-local.md`, `adapters/*/security.md` |
| Posts on akitaonrails.com: 2026/09/15 (benchmark v4), 2026/11/06 (security for local GUI apps), 2026/12/15 (orchestrating with a local model), 2026/12/20 (rewrite from Rails to Rust) | all rights reserved by the author; ideas only | silent-sabotage vigilance, local-app security, delegation limits, rewrite and port | `evals/VIGILANCE.md`, `secure-coding`, `plan-and-execute`, `software-architecture/references/styles.md` |

## pstack (ideas adapted in our own words)

Method of Lauren Tan, from the open source `pstack` (Cursor): the skills `correct`, `no-comments`, `no-prose`,
`create-verification-skill` and the `shipping` playbook. Source: https://github.com/cursor/plugins/tree/main/pstack
at commit `6e5454d3122958dd6a90e7299668a37cf2440ec3`; its LICENSE reads "MIT License, Copyright (c) 2026 Lauren Tan".

| Source | License | What we took | Where it lives |
|---|---|---|---|
| `cursor/plugins` folder `pstack` at `6e5454d3122958dd6a90e7299668a37cf2440ec3` | MIT (Copyright 2026 Lauren Tan) | ideas only, nothing copied: correction ladder and rule-enforcer table, constraint comments encoded or deleted, audit of agent instruction prose, a standing feature map for the simulated client, verdicts bound to the patch | `tdd/references/correction-ladder.md`, `review` 9c, `session-retro` step 7 and `references/prose-audit.md`, `client-sim/references/feature-map.md`, `ship-wave/scripts/patch_id_check.py` |

Rules for this section:

- A copyleft source (GPL, AGPL) is never copied or vendored; only an idea written in our words, or an external tool the reader installs.
- An MIT source keeps its copyright and permission notice with any copied file.
- Each adaptation names its source in the pull request that made it, and this table is updated in the same change.
