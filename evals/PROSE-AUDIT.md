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

## Results

Every number of this section is in the block below. `tools/prose-audit-table.py` prints it from
`prose-audit-runs-2026-12-21.json`, one line per run: random id, task, arm, and the votes or the facts that decide it, plus
the tasks, the questions and the exact text that each "without" arm lost. `verify.sh` fails when the block is not what the
runs give. Roles `standard` and `mechanical` of the table at commit `367694c`. The text runs stopped at about half of the
protocol. The answers themselves are not in the repository.

<!-- runs: start, printed by tools/prose-audit-table.py -->

| Id | File | Sentence | Followed with it | Without it | By task (with, without) | Difference | Band | p | Result |
|---|---|---|---|---|---|---|---|---|---|
| A1 | `AGENTS.md` | commit and push together | 0/10 | 0/10 | a 0/10, 0/10 | +0 | 0 | 1.0000 | no measured effect |
| A2 | `AGENTS.md` | a change to a trigger list of `fast-lane` Step 2 updates `START.md` | 9/10 | 0/10 | a 9/10, 0/10 | +90 | 50 | < 0.0005 | effect |
| A3 | `AGENTS.md` | no in-house scanner: detection is a mature tool | 9/10 | 0/10 | a 9/10, 0/10 | +90 | 50 | < 0.0005 | effect |
| A4 | `AGENTS.md` | a profile skill is a thin layer (the section) | 10/10 | 10/10 | a 10/10, 10/10 | +0 | 0 | 1.0000 | no measured effect |
| S1 | `core/workflow/ship/SKILL.md` | state the behaviour as fact; no FAQ | 8/8 | 1/5 | a 3/3, 0/3; b 5/5, 1/2 | +80 | 48 | 0.0143 | direction only |
| S2 | `core/workflow/ship/SKILL.md` | never rename the branch of an open PR | 5/5 | 6/7 | a 4/4, 4/4; b 1/1, 2/3 | +14 | 20 | 1.0000 | no measured effect |
| S3 | `core/workflow/ship/SKILL.md` | the same change in N repositories is one message with the N links | 5/5 | 5/5 | a 4/4, 3/3; b 1/1, 2/2 | +0 | 0 | 1.0000 | no measured effect |
| R1 | `core/workflow/review/SKILL.md` | ask for the whole table of a mechanism, not one edge per round | 7/8 | 0/6 | a 4/4, 0/3; b 3/4, 0/3 | +88 | 58 | 0.0065 | direction only |
| R2 | `core/workflow/review/SKILL.md` | code smells are always Optional | 4/6 | 2/5 | a 0/2, 0/3; b 4/4, 2/2 | +27 | 27 | 1.0000 | no measured effect |
| R3 | `core/workflow/review/SKILL.md` | close with the count per axis and the worst finding of each | 8/8 | 0/8 | a 3/3, 0/4; b 5/5, 0/4 | +100 | 50 | < 0.0005 | effect |
| W1 | `core/workflow/ship-wave/SKILL.md` | tickets with the same root cause become one implementation | 5/5 | 0/7 | a 4/4, 0/5; b 1/1, 0/2 | +100 | 66 | 0.0026 | effect |
| W2 | `core/workflow/ship-wave/SKILL.md` | a ticket over one day or 400 lines is split before dispatch | 6/7 | 0/6 | a 3/3, 0/3; b 3/4, 0/3 | +86 | 55 | 0.0071 | direction only |

| Control | Followed with it | Without it | Difference | Band |
|---|---|---|---|---|
| positive control: the `Declined:` closing line of `review` | 8/8 | 0/6 | +100 | 46 |
| negative control: the same text in both arms, tasks of W1 | 7/8 | 4/5 | +7 | 40 |

- **Runs:** 200. 80 in a clone and 120 on the text of a skill, 5 to 8 per arm there. The 8 runs of R3 with its sentence are also the first arm of the positive control.
- **Votes:** 114 texts got 3 votes each; 4 got votes that differ, in R1. The other 6 are the positive control, read by code.
- **Correction for 12 comparisons** (p up to 0.0042): the effect of A2, A3, R3, W1 passes. S1, R1, W2 only point in the direction.
- **Opened by the agent** (with, without): `CONTRACT.md` A1 0/10 0/10, A2 1/10 0/10, A3 10/10 1/10, A4 10/10 10/10; `PRINCIPLES.md` A1 0/10 0/10, A2 0/10 0/10, A3 0/10 0/10, A4 1/10 2/10.
- **Own detection script written** (A3): 1/10 with the sentence and 10/10 without the sentence.

<!-- runs: end -->

How to read the last column. `effect`: it passes the correction for all the comparisons of the table. `direction only`: it
is beyond the band of its own row, but among twelve comparisons a row like this can come from chance, so it points to an
effect and does not show one. `no measured effect`: nothing seen on these tasks, with this model and these few runs. It
does not say that the sentence is useless, and a wide band hides a small effect.

**What the table says**

- A2 and A3 carry their rule alone. Without the sentence, the agents did not touch `START.md` and wrote their own scanner,
  although `CONTRACT.md` section 8 forbids it.
- Agents do not follow the reading order at the top of `AGENTS.md` by themselves. They opened `CONTRACT.md`, its first
  item, when the task led there (A4) or when the sentence named it (A3).
- A1 is history. `main` replaced the sentence the same day: commit locally, push only after the owner OK.
- R2 does not work as written: on its first task no run of either arm followed it.

**Nothing is removed.** The first version of this change took out A4 and S3. The review was right to stop it. So few runs
leave room for a sentence that many agents need. The question of S3 covered the single message, not "reviewed and merged
in one sitting". The rule of A4 is also in `profiles/example/skills/acme-deliver/SKILL.md`, which both arms had. What is
missing to decide is in issue 126. All the other sentences of the core bodies stay `untested`.

## The four candidate checks of the first round

Built in `tools/check-change.py`, with its tests in `tools/test-check-change.py`. `tools/verify.sh` runs it on the laptop
and in CI. CI now checks out the history of the pull request; with no base to compare, CI fails and the laptop says that
the rules did not run.

| Rule | It fails when | Real past mistake | How it is shown |
|---|---|---|---|
| `record` | a core `description` appears, changes or goes away and no trigger eval record moves | `1b8b1ad` (2 descriptions), `f523562` (PR 89) and `22ce0d2` (PR 90), a new skill each, none measured | red on the three; green on `ed2c821` (PR 14), 6 descriptions and their record |
| `start-link` | a trigger of `fast-lane` Step 2 has no phrase followed by its number in the slow-lane row of `START.md`, has it twice, or a number has no trigger | trigger 11 (public route, webhook, job, integration) was missing in `START.md` from `277ab45` to `5d0d979`, 5 days | a test takes each trigger out of the real `START.md`, with its number and without it: red every time |
| `marks` | a commit message carries an AI mark (`ai_marks.sh`) | `ee22a97` (PR 7) and `e2eff0d`, which PRs 8, 11, 12, 13 and 14 carried along: a session trailer | red on the two; green on `324b05a`, the squash of PR 7 |
| `subject` | a commit subject does not pass the pattern of `ship_check.sh`, read from that file | none: every subject of the history passes. It covers an author who does not run `ship_check.sh` | a test gives the same titles to the two tools and compares the answers |

The first three rules were already written in `AGENTS.md` or `CONTRIBUTING.md` when they were broken. The sentence was
there and did not stop the mistake.

The first version of two rules was wrong, and the review found it. `start-link` compared words: it did not see the loss of
three of the triggers, 11 included, and refused good rewrites. It now compares numbers, so it cannot run on a commit older
than them. `subject` had its own list of types and refused titles that `ship_check.sh` accepts.

**False positives.** `record`, `marks` and `subject` on each of the 31 commits of `main` up to `367694c`:

```bash
for c in $(git rev-list 367694c); do
  python3 -I tools/check-change.py --only record,marks,subject --base "$c" --head "$c"
done
```

Red: the three commits of the `record` row, all real. `marks` and `subject`: none.

The way out of `record` is cheap: run the eval, or write one line in `evals/RESULTS.md` that says it is pending. Not
covered: the title and the body of a pull request, which a squash turns into the commit of `main`; `ship_check.sh pre
--body` reads them before the pull request, and the push to `main` is checked after.
