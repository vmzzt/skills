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

## The four candidate checks of the first round

Built in `tools/check-change.py` (27 tests in `tools/test-check-change.py`, 20 of 20 hand-made mutants killed).
`tools/verify.sh` runs it last, on the laptop and in CI. CI now checks out the history of the pull request;
with no base to compare, CI fails and the laptop says that the rules did not run.

| Rule | It fails when | Red on a real past mistake | Green on |
|---|---|---|---|
| `record` | a core `description` appears, changes or goes away and no trigger eval record moves | `1b8b1ad` (2 descriptions), `f523562` (PR 89) and `22ce0d2` (PR 90), a new skill each, none measured | `ed2c821` (PR 14), 6 descriptions and their record |
| `start-link` | a trigger of `fast-lane` Step 2 has no word of its own in the slow-lane rows of `START.md` | `277ab45` to `5d0d979`: trigger 11 (public route, webhook, job, integration) was missing in `START.md` for 5 days | `bf7392d` (PR 4), which added it |
| `marks` | a commit message carries an AI mark (`ai_marks.sh`) | `ee22a97` (PR 7) and `e2eff0d`, which PRs 8, 11, 12, 13 and 14 carried along: a session trailer | `324b05a`, the squash of PR 7 |
| `subject` | a commit subject is not a Conventional Commit of a known type | `d06aa68`, `e0ade49`, `a50fef9` (PR 6), three merges titled `merge: ...` by hand. Weak evidence: no other subject of the history broke the rule | the merges that git titled |

The first three rules were already written in `AGENTS.md` or `CONTRIBUTING.md` when they were broken. The sentence
was there and did not stop the mistake.

**False positives.** `main` has 31 commits, not 60, so the sample is every commit of `main` against its parent,
plus each of the 35 pull requests up to number 121, open or merged, as CI would see it (head against merge
base, 288 commits).

| Rule | Red commits of `main` | Red pull requests | False positives |
|---|---|---|---|
| `record` | 3 of 31 | 2 of 35 | 0 |
| `start-link` | 10 of 31, all one mistake | 3 of 35, the same mistake | 0 |
| `marks` | 0 of 31 | 6 of 35, two commits | 0 |
| `subject` | 0 of 31 | 1 of 35 | 0 |

Since the `START.md` fix, `main` would have stopped twice in 21 commits, both times for a new skill whose
description nobody had measured. The way out is cheap: run the eval, or write one line in `evals/RESULTS.md` that
says it is pending. Not covered: the title and the body of a pull request, which a squash turns into the commit
of `main`; `ship_check.sh pre --body` reads them before the pull request, and the push to `main` is checked after.

