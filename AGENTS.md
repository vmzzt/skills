# AGENTS.md: skills repository

Instructions for any agent (Claude Code, Codex, other) that works IN this repository. To use the
skills in a work project, see `README.md` and `install/install.sh`; an agent that uses the installed
skills reads `START.md` (reading order and routing). The model explained to a human team:
`docs/TEAM-GUIDE.md`.

## Read before changing anything

1. `CONTRACT.md`: layers, how the core finds the profile, model roles, skill format, gates G0 to G8.
2. `PRINCIPLES.md`: the 15 principles every core skill applies.
3. The skill you will change and its `evals/<skill>/cases.md`.

## Layers and what each may contain

Core: 46 skills in 7 families: workflow 18, quality 6, design 2, security 7, architecture 6, infrastructure 4, communication 3.

| Folder | Contents | May name a company, person, tracker or model? |
|---|---|---|
| `core/` | the agnostic cycle (workflow, quality, design, security, architecture, infrastructure, communication) | No. Say "the tracker of the profile" and use the roles `mechanical`, `standard`, `strong`, `frontier` |
| `adapters/` | how each language fulfills the core | No |
| `profiles/` | `_template` and the fictitious `example` | Only fictitious names under `example.com` |
| `harness/` | optional agent hooks: `guard.py` (obvious slips, merge without review), prompt log, skill adherence (entry and exit) | No |
| `install/`, `tools/`, `templates/`, `evals/` | install, tools, documents, cases | No (model names only in `install/roles.*.yaml` and the result records `evals/RESULTS.md` and `evals/BEHAVIOR.md`; the public service of the opt-in outside judge only in `tools/jev.py` and the files that document it) |

A real client profile never enters this repository. It lives in a private folder and is linked by
`install/install.sh --profile-skills DIR` or `--project REPO --profile DIR`.

## A profile skill is a thin layer

It calls the core skill by name and states only what the house changes (command, path, limit, rule).
Method (how to write a scenario, prove a regression, review) lives in the core and is never repeated.
Precedence: the house source rule, then the profile skill, then the core.

## Before delivering a change

```bash
bash tools/verify.sh                                                    # the gate, same as CI
python3 -I harness/tests/test_guard.py                                  # the optional agent hooks (verify.sh runs every harness test)
python3 tools/trigger-eval.py --jobs 3          # when a description or an eval changed (costs model calls); publish the result in evals/RESULTS.md
```

All must exit 0. An optional private terms list (companies and people) stays outside git at
`~/.config/skills-repo/private-terms.txt` (model: `tools/private-terms.example.txt`).

## Rules

- `SKILL.md` in English; `description` with triggers in Portuguese and English and "when to use".
  Body up to about 250 lines; detail in `references/`; deterministic steps as executable `scripts/`.
- Every skill has `evals/<skill>/cases.md` with a case that fires (`F1`), one that does not (`N1`), and
  `## Expected behavior`; every core skill also has `evals/<skill>/behavior.md` (B1, B2, rubric of 4 to 6
  items with one `TRAP:`), run by `tools/behavior-eval.py` (target 95 percent per skill). Core descriptions up to 600 characters of the text (parsed value, whitespace collapsed, no YAML quotes) and also up to 600 UTF-8 bytes; the lint measures both. Ids per family: `REQ-n`, `Sn`, `MR-n`, `EV-n`, risk `R0` to `R3`.
- Every script: a usage error (missing file, bad input) prints a short message on stderr and exits 2,
  never a traceback. No in-house scanner: detection is a mature tool cited in the skill's
  `references/tools.md` (`CONTRACT.md` section 8).
- Two lanes: `fast-lane` for small daily work, `deliver-task` for the slow lane; a change to a trigger
  list of `fast-lane` Step 2 updates `START.md` in the same change.
- No em dash. No AI mark in commits or PRs. Conventional Commits; commit and push together.
- No secret, token, personal e-mail, internal IP, personal path or client data in any layer.
- A real install into agent folders (`~/.claude/skills`, `~/.agents/skills`) only with the owner OK
  (`install.sh --confirm`). Test with `--root <throwaway folder>`.
