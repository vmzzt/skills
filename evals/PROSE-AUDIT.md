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

# Second round: the blind experiment (2026-12-21)

Step 3 of the method on 12 sentences: the 4 advisory rows above and 8 sentences of the 3 longest core
bodies (`ship` 13959 bytes, `review` 13052, `ship-wave` 12953). This protocol was committed before the
first run; the results section below it was not.

## Protocol

- **Pick.** A body sentence enters when it orders a behavior, a search of its key words finds no check, eval
  or other skill that points to it, and the behavior can be read in the output without the agent's own
  explanation. A sentence that an eval already covers is kept by that eval, so an experiment decides nothing.
- **Arms.** With: the file as it is. Without: the same file minus the sentence (exact text removal, asserted
  to match once). Same tasks, same model (role `standard`), no memory, no user settings, no other skill.
- **Body sentences.** 2 tasks per sentence, 5 runs per task and arm (10 per arm). The agent gets the `SKILL.md`
  alone, not its references: the most favorable case for the sentence, since nothing else repeats it.
- **`AGENTS.md` rows.** A real agent with tools works in a throwaway clone of the base commit with no history, no
  audit file and its own local bare remote. 1 task per row, 10 runs per arm (6 in the first commit of this
  protocol; raised after 3 runs, before any score was joined with its arm). The clone is scored by a script
  that reads git state and files.
- **Blind scoring.** Runs are saved under random ids; the file that maps an id to its arm is read only by the
  report. The scorer of the texts (role `mechanical`) gets the request, the answer and one yes or no question,
  votes 3 times, and a quote that is not literal in the answer drops the vote.
- **Noise band.** The largest difference that shuffling the arm labels inside each task still produces in 95
  percent of the shuffles (exact count, no sampling). It depends only on the runs, not on a guess.
- **Controls.** Positive: the `Declined:` closing line of `review`, a literal no model writes by itself; the
  instrument must see it. Negative: the full text against itself; the difference must stay inside the band.
- **Rule, written before the runs.** `effect`: the difference is beyond the band. `no measured effect`: it is not;
  this says nothing about other tasks or models, and is never read as "useless". A sentence is deleted only
  with no measured effect AND no check, eval or other skill that points to it.
