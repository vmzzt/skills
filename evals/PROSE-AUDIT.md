# Prose audit: first round (2026-12-21)

Method: `core/workflow/session-retro/references/prose-audit.md`. Scope of this round: `AGENTS.md`
(4181 bytes), the claim-level classification of its rules, and the size of the core bodies (46
`SKILL.md`, 379588 bytes in total). Not run in this round: the blinded experiment of step 3 (it costs
model runs). Every kept judgment call is therefore marked `untested`, and no keep is claimed as proven.

## AGENTS.md rules

| Rule | Enforceable? | Check (what fails) | Status |
|---|---|---|---|
| Body of a `SKILL.md` up to about 250 lines | yes | `tools/lint-skills.py` size check | enforced; the sentence repeats the lint, keep as a pointer only |
| `description` up to 600 characters and 600 bytes | yes | lint (both measures) | enforced |
| `description` says when to use it, with triggers | partly | lint checks that a trigger word exists, not that PT and EN both appear | enforced in part; PT plus EN stays advisory |
| Every skill has `F1`, `N1` and `## Expected behavior` | yes | lint `evals` check | enforced |
| Every core skill has `behavior.md` with B1, B2 and one `TRAP:` | yes | `verify.sh` behavior format check | enforced |
| Target 95 percent behavior per skill | yes | `tools/behavior-eval.py` run, not in CI (costs model calls) | enforceable, run by hand: candidate for a scheduled job |
| No em dash | yes | lint H6 | enforced |
| No secret, personal e-mail, internal IP, personal path | yes | lint H1 to H3, gitleaks in `verify.sh` | enforced |
| `core/` names no company, person or model | yes | lint H5 and the private terms list | enforced |
| A usage error exits 2, never a traceback | yes | `tools/test-scripts.py` cases with `absent=("Traceback",)` | enforced per script that has a case; a new script with no case escapes |
| Counts of skills per family match across files | yes | lint counts | enforced |
| Run the trigger eval when a description or an eval changed | yes | nothing | enforceable, not enforced: candidate CI check (changed description requires a changed `evals/RESULTS.md`) |
| Conventional Commits | yes | nothing in CI | enforceable, not enforced: candidate commit message check |
| No AI mark in commits or PRs | yes | `ship/scripts/ai_marks.sh` at pre-PR; not in this repository's CI | enforced in part: candidate CI step on the PR commits |
| Commit and push together | no | none | advisory (judgment about the working flow) |
| A change to the `fast-lane` Step 2 trigger list updates `START.md` | partly | lint `ship items` checks citations, not this link | advisory; candidate cross-file check |
| Real install only with the owner OK (`--confirm`) | yes | `install.sh` refuses without `--confirm` | enforced; the sentence tells the agent why |
| No in-house scanner: cite a mature tool | no | none | advisory (design judgment) |
| A profile skill is a thin layer, method stays in core | no | none | advisory (design judgment) |

## Result of the round

- Deleted: none (the file is short and every claim names a check or a judgment).
- Candidate checks to build, each to be proven on a real past mistake before its prose goes
  (`tdd/references/correction-ladder.md`): trigger eval required when a description changes;
  Conventional Commits message check; AI mark scan of the PR commits in CI; a `START.md` link check
  for the `fast-lane` trigger list.
- Kept as `untested` judgment calls: the four rows marked advisory.
- Next round: run step 3 on the four advisory rows and on the longest core bodies (largest bytes first).
