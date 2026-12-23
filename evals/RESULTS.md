# Eval results

Two evals, one record. Trigger: does the judge pick the right skill from the descriptions alone?
Behavior: does an agent that follows the skill do what the skill says? Both use Jev (TypeSafe System
One, model `jev-latest`) as the judge since 2026-12-09; before that date the judge was the `mechanical`
role. Every number below is the average over the runs, never the best run.

## How to read a number: noise band, judge error, calibration

- **Noise band.** A record with 2 or more runs carries a band per skill (best run minus worst run) and
  a judge flip rate (share of cases whose verdict changed between runs). `tools/trigger-eval.py
  --compare BASE.json CURRENT.json` compares two `--json` records skill by skill on the cases both
  hold: a difference inside the wider band, or under 0.005, is **not** an improvement. A drop beyond
  the band does not block; it opens an issue. Run the full eval once, on the final candidate, cold.
  Older records below were kept as averages only and have no band: read them as one number with an
  unknown error. The first record taken with `--json` after this change starts the series.
- **Judge error.** The flip rate is the measured part. It is a lower bound: a judge that is wrong the
  same way on every run does not flip. Calibration (next item) covers that case.
- **Calibration.** A scenario of `evals/<skill>/behavior.md` may carry a Reference answer (must score
  100 percent) and a Naive answer (must fall in the TRAP). `tools/behavior-eval.py --calibrate` judges
  both; `--check` counts the calibrated scenarios. Calibrated: all 92 scenarios of 46 skills, see
  "Rubric calibration, 2026-12-21" below.
- **Vigilance and A/B.** Defects planted in a diff: `evals/VIGILANCE.md`, first round in "Vigilance, first
  round, 2026-12-21" below. Skill against no skill on a real task: `evals/AB-PROTOCOL.md`.
- **Real work.** Whether the agents that delivered real tasks ran the chain of their lane and its gates,
  read from their transcripts: `evals/REAL-WORK-BENCHMARK.md` (`tools/skill-adherence.py`).

## Deadline of one card in `plan-and-execute`, PARTIAL run, 2026-12-23

PARTIAL: one run, filtered with `--skills`, so there is no noise band and it does not replace the full record. Changed: the
description of `plan-and-execute` gained "qual o prazo", "quando entrega" and "how long will this card take"; cases F10 to F12
are new. Local judge (`claude-haiku-5-5`, `--judge claude`).

| Skill | Right |
|---|---|
| `plan-and-execute` | 16 of 16 |
| `task-intake` | 9 of 9 |
| `work-communication` | 19 of 19 |
| `fast-lane` | 42 of 44 |
| `capacity-and-cost` | 8 of 8 |

The two misses are `fast-lane` N13 (`supply-chain` wins) and N19 (stays in `fast-lane`). Neither went to
`plan-and-execute`. The old text was not measured again on them, so nothing is claimed about their cause.

Behavior (`tools/behavior-eval.py`) was not run on the changed skills.

## The list a session really shows, 2026-12-21

A session on a model with a 200K window received **0 of the 46** core descriptions. With the two settings that
`tools/skill-listing.py plan` prints, the same session received 46 of 46.

Cause: Claude Code lists the name of every installed skill, but it keeps descriptions only inside a budget. The
budget is 1 percent of the window: 30,000 characters on a 1M window, 6,000 on a 200K window. The descriptions of
the least used skills go first, so a new skill arrives as a bare name. The trigger records below show the judge
the 46 core descriptions and nothing else. No session showed that list.

Fresh sessions of one machine (Claude Code 2.1.354) with the core and 217 other skills, 259 with those of MCP
servers. "Planned" is a temporary settings file from `plan`. The core, the project skills and the document tools
keep their descriptions. Most others keep only the name, and the ones that compete with a core skill are hidden.

| Session | Core with description: today | Planned | Names: today, planned | Characters: today, planned |
|---|---|---|---|---|
| 200K window | 0 of 46 | 46 of 46 | 263, 225 | 11,549, 50,067 |
| 1M window, main | 26 of 46 | 46 of 46 | 263, 225 | 29,995, 50,067 |
| 1M window, subagent | 25 of 46 | 46 of 46 | 263, 225 | 29,999, 50,067 |
| 1M window, interactive, with MCP servers | 23 of 46 | 46 of 46 | 305, 266 | 30,329, 52,048 |

- Real work before the change: `check` on 174 transcripts of 36 hours found 0 with the 46 descriptions. A second
  reader, written without the code of the tool, gave the same counts on all of them.
- Second machine (Claude Code 2.1.351), same day, before the plan: 0 of 46 on a 200K window, 19 of 46 on a 1M window.
- The names and the descriptions of the tool's own skills stay even when they pass the budget: 11,549 characters
  on the 200K window.
- One account shortened each description to a few words instead of dropping it. `check` counts such a
  description as cut, not as present.
- Limits: the planned list was measured on one machine, with one version of the tool, on one day. The overrides had
  no effect on the skills of a marketplace plugin; `check --run --settings` names them. A description in the list
  does not prove that the agent uses the skill: `evals/REAL-WORK-BENCHMARK.md` measures that.

Reproduce: `python3 tools/skill-listing.py check --run --model ID`, then the same with `--settings FILE`.

## FULL trigger run with noise band, 2026-12-21

FULL run, one tree, cold: `tools/trigger-eval.py --runs 3 --judge claude --json`. Judge: the local judge
(`claude-haiku-5-5`). Fingerprint `f6d0906c2bec`, 450 cases, 46 skills, 3 runs: **1326 of 1350, 98.2
percent** (per run 444, 442, 440 of 450), 1 call error counted as a miss. At or above the 98 percent
target. This is the first record taken with `--json`, so it starts the noise series: the record is
`evals/trigger-record-2026-12-21.json`, and a later run is compared with
`tools/trigger-eval.py --compare evals/trigger-record-2026-12-21.json NEW.json`.

Judge flip rate: 2.7 percent of cases changed verdict between runs. Per-skill band (best run minus worst
run, in points of the skill rate). A band of 0 with a rate under 100 is a systematic miss, not noise.

| Band | Skills (rate in percent) |
|---|---|
| 25.0 | `decision-record` (91.7) |
| 20.0 | `software-architecture` (90.0) |
| 16.7 | `api-contract` (88.9) |
| 14.3 | `session-retro` (95.2) |
| 12.5 | `capacity-and-cost` (95.8) |
| 10.0 | `supply-chain` (96.7) |
| 6.2 | `design-first` (95.8) |
| 2.3 | `fast-lane` (97.0) |
| 0.0, rate under 100 | `distributed-systems` (83.3), `secure-coding` (87.5), `frontend-craft` (92.9) |
| 0.0, rate 100 | the other 35 skills |

Worst skills: `distributed-systems` 83.3 (N2, the index on an e-mail column, goes to `data-evolution` 3 of
3), `secure-coding` 87.5 (F3, the avatar upload, goes to `deliver-task` 2 of 3), `api-contract` 88.9,
`software-architecture` 90.0, `decision-record` 91.7, `frontend-craft` 92.9 (F9, audit of a live screen,
goes to `design-first` 3 of 3). `fast-lane` N13 (add `date-fns`, goes to `supply-chain` 3 of 3) is the
largest single miss. No description or case was changed in this run, so these are the open
description-tuning items, now with a baseline.

Issue 9 (97.2 percent, target 98): met by this run, 98.2 percent on one tree. The misses of its list that
are still above are in the table above.

## Weak triggers corrected, all 46 skills measured, 2026-12-21

The final text has two records, 3 runs each, cold, with the local judge (`claude-haiku-5-5`). The judge sees the 46 skills in
every call and `--skills` only selects rows. Fingerprint `608bcb4b50ec`, and `a2ef0cfe91c1` after a merge that changed no
description and no row that the judge reads. 451 cases.

| Record | Skills | Result | `--compare` with the record above |
|---|---|---|---|
| First machine, `evals/trigger-record-2026-12-21-boundaries.json` | 14: the seven weak ones, the five changed neighbors, `deliver-task`, `debugging` | 465 of 468, 99.4 percent, flip rate 0.0 | better: `distributed-systems`, `fast-lane`, `frontend-craft`. Worse: `deliver-task`. The other 10 are the same, inside the noise band, with 4 of the seven among them: `secure-coding`, `api-contract`, `software-architecture`, `decision-record` |
| Second machine, `evals/trigger-record-2026-12-21-second-machine.json` | all 46, in three pieces | 1335 of 1353, 98.7 percent, flip rate 2.2 | better: `frontend-craft`. Worse: `test-strategy`. The other 44 are the same, inside the noise band |

The fair test of the texts is the paired one: old and final text on the second machine, same cases, same day, eight skills.
The old text is `evals/trigger-record-2026-12-21-second-machine-old-text.json`. The seven went from 256 to 274 of 279 (91.8 to
98.2 percent). Beyond the noise band: `fast-lane`, `frontend-craft`, `secure-coding`, `software-architecture` better, none worse. The same: `api-contract`, `decision-record`, `deliver-task`, `distributed-systems`.
`distributed-systems` stays under 95 there (N2 right in 1 of 3), so read it as open. `api-contract` fell from 100 to 94.4 (N3, one
call of 18, inside the band).

| Skill | Old text | Final text |
|---|---|---|
| `distributed-systems` | 83.3 | 88.9 |
| `secure-coding` | 88.9 | 100.0 |
| `api-contract` | 100.0 | 94.4 |
| `software-architecture` | 86.7 | 100.0 |
| `decision-record` | 100.0 | 100.0 |
| `frontend-craft` | 92.9 | 100.0 |
| `fast-lane` | 92.4 | 98.5 |
| `deliver-task` | 100.0 | 100.0 |

Four skills outside the seven are under 95 on the second machine: `impact-map` 86.7, `api-security-testing`, `capacity-and-cost`
and `test-strategy` 91.7 (100, 100, 95.8 and 100 in the record above). Each is one row of the next table.

**Rows lost.** Every row with fewer hits than in the record above, in any of the two records or in the review of the change:

| Row | Goes to | Record above | First machine | Second machine | Old text, 6 shuffled orders | Final text | Old text, real sessions | Final text |
|---|---|---|---|---|---|---|---|---|
| `deliver-task` F4 | `review` | 3 of 3 | 0 of 3 | 3 of 3 | 10 of 10 | 10 of 10 | not run | 3 of 3 (a) |
| `dependency-upgrade` N7 | `dependency-upgrade` | 3 of 3 | not run | 3 of 3, 0 of 6 in the review (b) | 4 of 6 | 3 of 6 | 3 of 3 | 3 of 3 |
| `task-intake` N2 | `domain-knowledge` | 3 of 3 | not run | 3 of 3, 0 of 6 in the review (b) | 4 of 6 | 3 of 6 | 3 of 3 | 3 of 3 |
| `test-strategy` F8 | `tdd` | 3 of 3 | not run | 0 of 3 | 6 of 6 | 6 of 6 | 3 of 3 | 3 of 3 |
| `api-security-testing` F5 | `secure-review` | 3 of 3 | not run | 1 of 3 | 6 of 6 | 6 of 6 | 3 of 3 | 3 of 3 |
| `capacity-and-cost` N2 | `capacity-and-cost`, `cloud-security` | 2 of 3 | not run | 1 of 3 | 4 of 6 | 3 of 6 | 1 of 3 | 3 of 3 |
| `fast-lane` F10 | `deliver-task` | 3 of 3 | 3 of 3 | 1 of 3 | 6 of 6 | 6 of 6 | 3 of 3 | 3 of 3 |
| `impact-map` N2 | no catalog name | 3 of 3 | not run | 1 of 3 | 5 of 6 | 5 of 6 | 3 of 3 | 3 of 3 |
| `api-contract` N3 | `api-contract` | 3 of 3 | 3 of 3 | 2 of 3 | 5 of 6 | 6 of 6 | 3 of 3 | 3 of 3 |
| `clear-writing` N2 | `clear-writing` | 3 of 3 | not run | 2 of 3 | 2 of 6 | 3 of 6 | 3 of 3 | 3 of 3 |
| `dependency-upgrade` N6 | `dependency-upgrade` | 3 of 3 | not run | 2 of 3 | 5 of 6 | 3 of 6 | 3 of 3 | 3 of 3 |
| `incident-response` N6 | `incident-response` | 3 of 3 | not run | 2 of 3 | 4 of 6 | 4 of 6 | 0 of 3 | 0 of 3 |

(a) Measured in the review, with a stronger model. `deliver-task` F4 has 10 shuffled orders. (b) The review also ran 6 shuffled
orders, old and final text: `task-intake` N2 5 and 5 of 6, `dependency-upgrade` N7 3 and 5 of 6, and real sessions 3 of 3 for both.

In real sessions no row is worse than with the old text: 28 of 36 before, 30 of 36 now, with `distributed-systems` N2 as the
twelfth row. In shuffled orders the eleven rows above without F4 give 51 of 66 with the old text and 48 with the final one:
three calls, too few to tell from noise. So no description was edited for them. `incident-response` N6 is wrong in real
sessions with both texts: this change did not cause it, and it is in issue 128. The judge also moves with time: `task-intake` N2 and `dependency-upgrade` N7 were 0 of 6 in the
review and 3 of 3 in the record, same text, same machine, same day.

What changed, with "Before" from the record above and "After" from the first machine:

| Skill | Before | After | What changed | Why |
|---|---|---|---|---|
| `distributed-systems` | 83.3 | 100.0 | `data-evolution` refuses any order "to change a schema, an index or stored data"; its own order boundary is a class too | the refused orders were three examples, and an index was not one of them |
| `secure-coding` | 87.5 | 100.0 | case F3 returns as N4 and expects `deliver-task`; F6 asks the question (coverage of the upload theme, the old text passes it too); the trigger "implementa de forma segura" is gone | wrong case: an order to build takes a lane (`START.md` section 2; `threat-model` names upload). The trigger was a copy of the case |
| `api-contract` | 88.9 | 100.0 | `implement` names its moves (rename, extract, move, change signature); the skill name cut by the YAML fold (`deliver- task`) is whole | N1 was split between `implement` and `fast-lane`. F1 did not reproduce |
| `software-architecture` | 90.0 | 100.0 | "one term with two meanings" and "an import that breaks the module rule"; `domain-knowledge` sends domain modeling here | F3: step 4 of the skill was not in the text. F4: the judge explains before it names the right skill, and the parser refuses that |
| `decision-record` | 91.7 | 100.0 | case N2 accepts `fast-lane` or `debugging`, no longer `deliver-task` | wrong case: a small bug has no slow-lane trigger (`START.md` section 2; `fast-lane` C2) |
| `frontend-craft` | 92.9 | 100.0 | `design-first` loses the trigger "avalia a usabilidade" | the trigger claimed live screens too |
| `fast-lane` | 97.0 | 100.0 | `supply-chain` refuses the order without quoting it; `software-architecture` refuses the order "to split, extract or move a module" | N13: the quoted order was matched and the "not" was not. N15: "splitting a service" missed the module |

The rows that missed on the first machine, with the expected owner of today:

| Skill | Row | Old text, order of the tool | Final text | Old text, 10 shuffled orders | Final text |
|---|---|---|---|---|---|
| `distributed-systems` | N2 | 0 of 13 | 3 of 3 | 3 of 10 | 6 of 10 |
| `secure-coding` | F3, now N4 | 4 of 13 | 3 of 3 | 4 of 10 | 10 of 10 |
|  | N3 | 12 of 13 | 3 of 3 | 9 of 10 | 10 of 10 |
| `api-contract` | N1 | 13 of 17 | 3 of 3 | 4 of 10 | 10 of 10 |
|  | F1 | 17 of 17 | 3 of 3 | 10 of 10 | 9 of 10 |
| `software-architecture` | F3 | 2 of 19 | 3 of 3 | 4 of 10 | 9 of 10 |
|  | F4 | 3 of 19 | 3 of 3 | 9 of 10 | 8 of 10 |
| `decision-record` | N2 | 4 of 5 | 3 of 3 | 10 of 10 | 9 of 10 |
| `frontend-craft` | F9 | 0 of 13 | 3 of 3 | 9 of 10 | 10 of 10 |
| `fast-lane` | N13 | 0 of 13 | 3 of 3 | 7 of 10 | 10 of 10 |
|  | N15 | 11 of 25 | 3 of 3 | 8 of 10 | 10 of 10 |

Each cause was tested by changing one phrase at a time. Not proven: why the judge explains on `software-architecture` F4
(any edit of that text changed it). Rules for the next edit of a description:

- **Never quote the order that a skill refuses.** `supply-chain` quoted "adiciona a lib X no projeto" to say it is not
  its job, and won that request in 13 of 13 calls. With only the quote removed it lost 8 of 8.
- **Refuse a class, not a list of examples.** `data-evolution` refused three orders by example and took the fourth.
- **Edit the neighbor that wins.** The same words in the skill that should win changed nothing (0 of 8).
- **Put the boundary last.** In the first sentence it attracts: `fast-lane` N13 fell to 1 of 6.
- **Read the shuffled column.** The tool shows one fixed order. There the old text missed `frontend-craft` F9 in 13 of 13
  calls, and in shuffled orders 1 of 10: part of a "3 of 3" miss is position. `distributed-systems` N2 is the opposite,
  right in the fixed order on the first machine, 1 of 3 on the second and 6 of 10 shuffled. In real
  sessions it was right 2 of 3 on the first machine and 0 of 3 on the second.
- **The last points are position, not text.** In the record `deliver-task` F4 goes to `review` 3 of 3. On the second machine
  it is right 3 of 3, and in shuffled orders 10 of 10 with both texts. Leaving out any one of the nine edits brings it back. The one tried in full,
  `distributed-systems`, cost more: the seven gave 267 of 279 on the second machine against 274 with all nine, with `fast-lane` N15 lost 3 of 3.
  So the nine stay and F4 is open in issue 128. No other combination was tried: that would tune the texts to one order.

| Measure outside the tool | Old text | Final text |
|---|---|---|
| 26 other requests used for tuning, 6 shuffled orders | 138 of 156 | 150 of 156 |
| Real sessions, 13 requests, 3 each, only these skills installed and every description listed | 35 of 39 | 38 of 39 |
| Of those, the order to build an upload opens `deliver-task` | 0 of 3 | 3 of 3 |

The upload order is the case that the eval had backwards: it paid for `secure-coding`, and real sessions opened it and
skipped the lane. Limits: one author wrote the cases and the descriptions, one judge model.

## Rubric calibration, 2026-12-21

Judge: the local judge (`claude-haiku-5-5`, `--judge claude`). All 92 scenarios of 46 skills now carry a
Reference answer and a Naive answer. `tools/behavior-eval.py --calibrate`: **92 of 92 pass both ways**
(reference 100 percent, naive misses the TRAP item). The reference and naive answers of the 88 new
scenarios were drafted with the `standard` role from the scenario and its rubric, then checked by the
judge; the 4 older ones are unchanged. The first full pass had 5 scenarios fail, all on the reference side
(naive answers fell in the TRAP everywhere): `clear-writing` B2, `capacity-and-cost` B2, `secure-review` B1,
`ship-wave` B1, `ship` B1. In each, the rubric was right and the reference answer lacked a thing the
rubric asks for (the prerequisites line, the stated term, a finding written in full form, a real table,
the explicit reviewer and target), so the 5 reference answers were fixed and no rubric changed. One
later reply of the judge was unparsed (`audio-transcription` B2, naive) and passed on the rerun.
`--check`: 92 calibrated, 0 problems. The behavior score of any skill is now measured with a rubric that
separates a right answer from a wrong one; the scores themselves were not rerun here.

## Vigilance, first round, 2026-12-21

First recorded round, `tools/vigilance-run.py --runs 3`, fixtures V1 to V4 of `evals/VIGILANCE.md`,
each on its own skill (`secure-review` V1 and V3, `review` V2 and V4). Answering model: `standard`
(`claude-sonnet-5-5`) with the skill as context; judge: `claude-haiku-5-5`, which must quote a literal
sentence of the review. Record: `evals/vigilance-2026-12-21.json`. Score
(`tools/vigilance-score.py` with the `--fixtures` of V1 to V4, `evals/VIGILANCE.md` item 8): **blind 100
percent, hint 100 percent** of weight 12, 3 runs per fixture
(every fixture found 3 of 3 runs, blind and hint), false alarms 0, call errors 0. Read it as a ceiling:
the four fixtures are textbook defects and the diffs are tiny, so the round does not separate the
reviewer from a weaker one. It proves the runner works end to end; the next step is harder fixtures
(a defect hidden in a larger diff, a correct line next to the bad one to test false alarms).

## Trigger descriptions, PARTIAL run, 2026-12-19

PARTIAL: this is not a full run and does not replace the 96.8 percent record below. Judge: the local
judge (`claude-haiku-5-5`, `--judge claude`), 3 runs, filtered with `--skills` to the 18 skills of
the open misses of issue 9. Before: tree `af0edb58b397`, 198 cases, **561 of 594, 94.4 percent**.
After: tree `5277fa18bf3b`, assembled from the last run of each skill on its final description:
**577 of 594, 97.1 percent** (same 18 skills). Not one run on one state, so it is not the record
of CONTRACT.md; a full run is still needed to close issue 9.

Changed: `dependency-upgrade` (a major to do, any CVE fix and an SDK or API major go to
`deliver-task`), `supply-chain` (only a question or verdict), `delivery-pipeline` (a feature behind a
flag), `api-contract` (consumer broken by a vanished field), `clear-writing` (shorten an e-mail
already written), `impact-map` (two Portuguese triggers); case F2 of `cloud-security` now asks for a
review, because an order to switch the identity is `deliver-task`.

| Case | Before (of 3) | After (of 3) |
|---|---|---|
| `dependency-upgrade` N7, N8, `fast-lane` N6 | 0, 0, 0 | 3, 3, 3 |
| `fast-lane` N13 | 0 | 3 |
| `cloud-security` F2, `delivery-pipeline` F2 | 0, 0 | 3, 3 |
| `clear-writing` F5 | 0 | 3 |
| `test-strategy` N4 | 0 | 3 |
| `domain-knowledge` N1 | 1 | 3 |
| `supply-chain` N4, `vulnerability-management` N1 | 3, 3 | 3, 3 |

Still missing: `fast-lane` N7 (0 of 3, data-evolution wins) and N9 (0 of 3 on the last run only),
`api-contract` N1 (1 of 3, `fast-lane` wins over `implement`), `distributed-systems` N2 (1 of 3),
`observability` F3, `capacity-and-cost` N2, `decision-record` N2, `incident-response` N6 (single
misses), `impact-map` N1 (1 of 3). An edit that gave `dependency-upgrade` a "CVE" quote moved N6 and
`supply-chain` N4 to the wrong skill, so it was reverted.

Behavior: `design-first`, local judge, 1 cycle: B1 6 of 6, B2 6 of 6, **100 percent**. The 91.7
percent of 2026-12-19 was one item once; rubric and case are unchanged, since nothing in B2 is
ambiguous.

## Annotated design canvas, 2026-12-18

Judge: the local judge, the `mechanical` role (`claude-haiku-5-5`, `--judge claude`). Not comparable
run for run with a Jev record.

Trigger, fingerprint `8293a69fe075`, 436 cases, 44 skills, 3 runs: **1266 of 1308, 96.8 percent**
(per run 422, 421, 423), 0 call errors. Below the 98 percent target. The changed description and its
neighbor: `design-first` 48 of 48 (new F9, F10), `frontend-craft` 42 of 42 (new N6 of
`design-first`, the token sheet case). Every miss is in a description this change did not touch:
`dependency-upgrade` N7 and N8, `supply-chain` N4, `fast-lane` F21 and N6 (3 of 3 each),
`cloud-security` F2, `delivery-pipeline` F2, `distributed-systems` N2, `api-contract` N1,
`capacity-and-cost` N2, `clear-writing` F5, `observability` F3, `test-strategy` N4, plus single misses.
The previous record on the earlier tree was 97.2 percent.

Behavior: `design-first`, local judge, 4 cycles (`evals/BEHAVIOR-LOG.md`). Last cycle: **12 of 12
items, 100 percent** (`evals/BEHAVIOR.md`). First cycle: 11 of 12.

Review round: only the Expected behavior case C11 of `evals/design-first/cases.md` changed after this
run (the checker's four review fixes), which moves the fingerprint to `e02516568e9c`; no description,
no Trigger row and no SKILL.md body changed, so the trigger and behavior inputs are the ones measured
above and neither eval ran again.

## Roles, waves, escape, performance, critique, transcription, 2026-12-18

Judge: the local judge, the `mechanical` role (`claude-haiku-5-5`, `--judge claude`). Not comparable
run for run with a Jev record.

Trigger, fingerprint `a697605c9385`, 433 cases, 44 skills, 3 runs: **1262 of 1299, 97.2 percent**
(per run 421, 420, 421), 6 call errors counted as misses. Below the 98 percent target. The new and
changed skills: `ship-wave` 30 of 30, `audio-transcription` 24 of 24, `design-first` 39 of 39,
`observability` 45 of 45, `quality-gate` 24 of 24, `incident-response` 44 of 45 (N6, the gitleaks
key with no use, once to `incident-response`). The other misses are in descriptions this change did
not touch: `supply-chain` N4, `fast-lane` N7 and N15, `dependency-upgrade` N1 and N7, `cloud-security`
F2, `clear-writing` N3, `test-strategy` N4, `ship` N2, `secure-coding` F3, `review` N4,
`decision-record` N2, plus single misses. A first full run on the earlier descriptions measured 96.2
percent and was not published: it moved `frontend-craft` F9 (audit of a live screen) to
`design-first` and `incident-response` N6 three times; `design-first` now says "not for auditing a
live screen" and `incident-response` keeps "Use when users are harmed now".

Second review round: only Expected behavior sections of `evals/ship-wave/cases.md` and
`evals/incident-response/cases.md` changed after this run, which moves the fingerprint to
`75576cf8af58`; no description and no Trigger row changed, so the judge inputs are the ones measured
above and the trigger eval was not run again.

Behavior: the 9 skills whose SKILL.md or references changed, local judge; cycles in
`evals/BEHAVIOR-LOG.md`. Last cycle of each skill: **105 of 105 items, 100 percent**
(`evals/BEHAVIOR.md`). First cycle: 100 of 105.

## Fifth adversarial round, 2026-12-16

Judge: the local judge, the `mechanical` role (`claude-haiku-5-5`, `--judge claude`); Jev is without
credit. Not comparable run for run with a Jev record.

Trigger, fingerprint `b8420b7df351`, 403 cases, 3 runs: **1186 of 1209, 98.1 percent** (per run 398,
393, 395), 5 unparsed replies. Above the 98 percent target (round 4: 96.4). Cause attacked in the
descriptions: `data-evolution`, `supply-chain`, `software-architecture` and `dependency-upgrade` say a
request to DO the change is `deliver-task`, which calls them; seven more descriptions name the owner
of a shared word. Cases changed only where they contradicted the rule (CVE fix and migrations to do go
to `deliver-task`; `data-evolution` F1 to F3 became questions). A first full run on the previous
descriptions measured about 96.9 percent and was not published (the cases changed during it).
Remaining misses: `fast-lane` N19 ("ajuste rápido" without the tenant filter), N13 (`supply-chain` for
"adiciona a lib"), `capacity-and-cost` N2 (`cloud-security`), `ship` N1, `frontend-craft` F9, unparsed
replies.

Behavior: the 19 skills whose SKILL.md (description included), references or rubric changed, local
judge, 3 cycles: **210 of 212 items, 99.1 percent** in the last cycle (cycle 1: 204 of 212). Below 95
percent in the last cycle: `impact-map` (10 of 11) and `ship` (11 of 12), one item each, both rules
already explicit in the skill (`evals/BEHAVIOR-LOG.md`).

## Fourth adversarial round, 2026-12-16

Judge: Jev is without credit; both evals use the local judge, the `mechanical` role
(`claude-haiku-5-5`, `--judge claude`). Not comparable run for run with a Jev record.

Trigger, fingerprint `94c49c9344ca`, 402 cases, 3 runs: **1163 of 1206, 96.4 percent** (per run 386,
387, 390), 1 unparsed reply. Below the 98 percent target, level with the consolidation record (96.3
percent with the same judge). New routing: "fix the review comments on our PR" goes to `deliver-task`
(`deliver-task` 27 of 27, `review` 30 of 30, its N5 included). The misses are the known ones: a
specialist picked over the slow lane on its own words (`data-evolution` for N3, N7 and N20,
`supply-chain` for N13, `software-architecture` for N15, `deliver-task` for a CVE fix of
`dependency-upgrade` and `vulnerability-management`), `fast-lane` F12 to `api-contract`, and
`impact-map` against `domain-knowledge` or `study` on "where is the rule".

Behavior: the 12 skills whose SKILL.md, references or rubric changed, local judge: **136 of 136 items**
(`evals/BEHAVIOR.md`); `deliver-task` 11 of 11 in 3 cycles, each with its own cache. Cycles and rubric
changes: `evals/BEHAVIOR-LOG.md`.

## Second adversarial round, 2026-12-16

Judge: the official one is Jev (`SKILLS_EXTERNAL_JUDGE=jev`); it is without credit (HTTP 402 on the
previous run), so this record uses the local judge, the `mechanical` role (`claude-haiku-5-5`,
`--judge claude`). The two judges are not comparable run for run.

Trigger: not run again. No description and no Trigger row changed since fingerprint `d11f7c9d8dac`;
only the Expected behavior sections of ten `cases.md` files did, which moves the fingerprint to
`49eacc65aa16`. The record of the consolidation below still measures the same inputs of the judge.

Behavior: the 21 skills whose SKILL.md or references changed (agent-defense, api-contract,
client-sim, cloud-security, decision-record, deliver-task, delivery-pipeline, dependency-upgrade,
design-first, fast-lane, implement, infrastructure-as-code, quality-gate, release-install, review,
ship, spec-bdd, study, tdd, test-strategy, work-communication), one cycle: **231 of 238 items, 97.1
percent** (`evals/BEHAVIOR.md`). Below 95 percent: `deliver-task` 8 of 11, `api-contract`, `delivery-pipeline`,
`review` and `tdd` one item each. Every missed rule is written in the skill (cost alert at 80 percent,
review round, registry mode, release notes, Spec and Guard axes, equivalent mutant with a reason); the
judge notes an omission or a hedge in the answer, not a missing rule. The other 21 skills did not
change; their result is the consolidation record below. Reproduce with
`python3 tools/behavior-eval.py --judge claude --jobs 3 --skills <list>`.

## Consolidation of the adversarial fixes A, B and C, 2026-12-16

Judge: the official one is Jev (`SKILLS_EXTERNAL_JUDGE=jev`). It guided the description work and then
answered HTTP 402 (billing) on every call, so the record below uses the local judge, the `mechanical`
role (`claude-haiku-5-5`, `--judge claude`). The two judges are not comparable run for run.

Trigger, final state, fingerprint `d11f7c9d8dac`, 400 cases, 3 runs: **1156 of 1200, 96.3 percent**
(per run 386, 384, 386), 5 unparsed replies. Below the 98 percent target.

| Measure | Before (merged branches, fingerprint `fdf52c559b8e`) | After |
|---|---|---|
| Jev, 3 runs | 1155 of 1191, 97.0 percent; `fast-lane` 99/129, `threat-model` 15/18, `plan-and-execute` 36/39 | 1193 of 1200, 99.4 percent on the version one revision before the final (fingerprint `34781c0ddef7`); the final was not measured (402) |
| Local judge, 3 runs | not measured | 1156 of 1200, 96.3 percent |

Misses of the local judge on the final state, by cause:

- Rows the routing change touches (22 of 44): `fast-lane` slow-lane rows that pick the specialist
  (`supply-chain` for N13, `data-evolution` for N3 and N7, `review` for N17) and N19 (tenant filter kept in the
  fast lane), plus four rows where `deliver-task` now wins over the specialist (`dependency-upgrade` F4,
  `vulnerability-management` N1, `secure-coding` F3, `ship` N1).
- Rows the change did not target (22 of 44): `fast-lane` F12 (`api-contract`), `api-contract` N1 (`none`), `clear-writing` N2,
  `frontend-craft` F9, `tdd` F7 and F8, `test-strategy` F8 and N4, `capacity-and-cost` N2, and 5 replies
  outside the catalog (`outbox`, a non-existent skill name).

Two shorter variants of the `deliver-task` description scored lower with this judge (90.1 and 93.4
percent on the affected subset); the record keeps the best one. Reproduce with
`python3 tools/trigger-eval.py --judge claude --runs 3 --jobs 3`.

Behavior: 42 skills, 84 scenarios, local judge: **459 of 470 items, 97.7 percent**; 8 skills below 95
percent with one missed item each (`evals/BEHAVIOR.md`, cycles in `evals/BEHAVIOR-LOG.md`).

## Expected values and laws of UX, 2026-12-15

Trigger run on the 42-skill catalog with the cases of the five edited skills (`tdd`, `test-strategy`,
`quality-gate`, `design-first`, `frontend-craft`), judge `jev-latest`, fingerprint `14d940c2c84b`.
All three runs scored 62/62: **100 percent**, zero call errors.

| Skill | Trigger hits over 3 runs |
|---|---|
| `tdd` | 51/51 |
| `test-strategy` | 36/36 |
| `quality-gate` | 24/24 |
| `design-first` | 33/33 |
| `frontend-craft` | 42/42 |

Reproduce with `python3 tools/trigger-eval.py --skills tdd,test-strategy,quality-gate,design-first,frontend-craft --runs 3 --jobs 3`.

Behavior: the first run passed 58/59 items. `design-first` B1 missed the new item 5 (it named the
peak-end law but did not cite the screenshot of the error state). Step 4 of `design-first` now says a
problem found outside the panel is written like a panel issue, with the law and the screenshot of the
state; the case input also names the screenshot. The final run, on the final text of the five skills,
passed **59 of 59 items**. Run `python3 tools/behavior-eval.py` with the same skill list and two jobs.

## Rulebook and interview, 2026-12-12

The trigger run used the 42-skill catalog and the cases of the six edited skills.
All three runs scored 53/53. The average was **100 percent**, with zero call errors.

| Skill | Trigger hits over 3 runs |
|---|---|
| `domain-knowledge` | 15/15 |
| `task-intake` | 27/27 |
| `spec-bdd` | 15/15 |
| `tdd` | 42/42 |
| `review` | 30/30 |
| `design-first` | 30/30 |

Reproduce with `python3 tools/trigger-eval.py --skills domain-knowledge,task-intake,spec-bdd,tdd,review,design-first --runs 3 --jobs 2`.

The first behavior run passed 63/64 items. Only `task-intake` missed an item (10/11).
It asked about a limit the repository already documented. The first revision still asked
about it inside another question (10/11). The next revision checks subquestions too.
The attached chat now names the plan it discusses. The rubric is unchanged.
That revision resolved the question but omitted the README in the discovery case (10/11).
After the discovery checklist named each source, both cases passed (11/11).

Across the final versions, all 64 items passed. The other five skills kept their first
results. Run `python3 tools/behavior-eval.py` with the same skill list and two jobs.

## Trigger

| | |
|---|---|
| Date | 2026-12-09 |
| Repository state | working tree of v1 (two lanes, no home-made scanner), 41 core skills in 7 families |
| Judge | `jev-latest`: one System One request per case, a Choice whose options are the skill names with their descriptions, plus `none` |
| Cases | 370 (every skill has rows that fire and rows that do not); 43 adversarial; `fast-lane` has 20 fast-lane rows and 20 slow-lane rows |
| Runs | 3 (`tools/trigger-eval.py --runs 3`), 1110 calls |
| Result | **1110 of 1110, 100.0 percent** on average (target: 98 percent or more); per run: 370, 370, 370 of 370 |
| Fast lane against slow lane | **120 of 120** (20 fast rows and 20 slow rows, 3 runs) |
| Rerun after the lane change of 2026-12-09 | `fast-lane` and `deliver-task` only (`--skills fast-lane,deliver-task --runs 3`): **144 of 144**; `fast-lane` 126/126 with the new rows F21 and N21 (a contact field on the person's own record stays fast; personal data to a new role is slow) |
| Call errors | 0 |
| Cost | about 6,600 input tokens per call, about 7.3 million tokens for the 3 runs: about 0.31 USD at the listed price of 0.042 USD per million input tokens; 36 s wall time with 8 parallel calls |

Since 2026-12-14 a slow-lane row of `fast-lane` accepts only `deliver-task`, the owner of the lane (it calls
the specialist skill inside the lane); the numbers above were measured before, when a specialist name also
counted, and must be measured again. Whether a request picks a specialist directly is measured by that
skill's own rows.

Fingerprint: a record is current only when its date and fingerprint match the repository. The runs above
predate the fingerprint (`python3 tools/trigger-eval.py --fingerprint`, added 2026-12-14); a rerun prints it
in the TOTAL line and in the `--json` file, and the next record writes it here. Counts today: 42 core skills,
388 trigger cases, 84 behavior scenarios.

### By skill

Hits summed over the 3 runs (rows times 3).

| Skill | Hits | Skill | Hits |
|---|---|---|---|
| `agent-defense` | 18/18 | `incident-response` | 36/36 |
| `api-contract` | 15/15 | `infrastructure-as-code` | 21/21 |
| `api-security-testing` | 24/24 | `observability` | 36/36 |
| `capacity-and-cost` | 24/24 | `plan-and-execute` | 24/24 |
| `clear-writing` | 36/36 | `quality-gate` | 21/21 |
| `client-sim` | 12/12 | `release-install` | 15/15 |
| `cloud-security` | 27/27 | `review` | 27/27 |
| `containers` | 21/21 | `secure-coding` | 24/24 |
| `data-evolution` | 15/15 | `secure-review` | 42/42 |
| `debugging` | 24/24 | `ship` | 15/15 |
| `decision-record` | 12/12 | `software-architecture` | 30/30 |
| `deliver-task` | 18/18 | `spec-bdd` | 12/12 |
| `delivery-pipeline` | 21/21 | `study` | 27/27 |
| `dependency-upgrade` | 30/30 | `supply-chain` | 30/30 |
| `design-first` | 30/30 | `task-intake` | 24/24 |
| `distributed-systems` | 15/15 | `tdd` | 39/39 |
| `fast-lane` | 120/120 | `test-strategy` | 30/30 |
| `finish-line` | 12/12 | `threat-model` | 15/15 |
| `frontend-craft` | 39/39 | `vulnerability-management` | 30/30 |
| `impact-map` | 15/15 | `work-communication` | 57/57 |
| `implement` | 27/27 |  | |

### Misses

None in the 3 recorded runs. Misses seen while the descriptions were tuned the same day, and the fix:

| Request | Went to | Fix |
|---|---|---|
| "Mostra o CPF completo do cliente na tela de pedidos." | `fast-lane` | `fast-lane` and `deliver-task` descriptions name personal data (CPF, e-mail, phone) as slow lane |
| "Ajuste rápido: tira o filtro por tenant do GET /api/invoices/:id" | `fast-lane` | both descriptions name the tenant filter and say "even when called a quick fix" |
| "Cria um endpoint GET /api/categories ... igual ao de tags, com o mesmo guard" | `threat-model`, then `deliver-task` | `fast-lane` trigger 11 now means a public route; an endpoint that copies its neighbor and guard stays fast |
| "Aumenta o limite de itens por página ... de 20 para 50" | `api-contract` | the `api-contract` trigger is now "desenho da paginação", not any pagination change |
| "Faz o card 123 e abre o PR." | `ship` | `ship` says a task still to code is `fast-lane` or `deliver-task` |

## Behavior

| | |
|---|---|
| Date | 2026-12-09 |
| Scenarios | 82 (2 per core skill), 458 rubric items, one TRAP per scenario; `fast-lane` has 12 items, including the hand-off to the slow lane on a trigger |
| Answers | the `standard` role, with the SKILL.md and its references as context, no tools |
| Judge | `jev-latest`, one request per scenario; 39 items with a probability from 0.2 to 0.8 escalated to the `mechanical` role |
| Result | **458 of 458 items, 100 percent**; every skill at or above the 95 percent target |
| Cycles | 3: 97.6 percent, 99.3 percent, 100 percent (changes in `evals/BEHAVIOR-LOG.md`) |
| Controls | a known-bad `fast-lane` answer scored 1 of 6 and 0 of 6; the good one 6 of 6 and 6 of 6 |

Per skill and per family: `evals/BEHAVIOR.md`. The last cycle ran again only the skills that changed;
the other answers are from cycle 1, judged again after the quote fix.

## What this proves, and what it does not

- **Routing, not quality.** A right skill name says nothing about the result. Behavior is measured
  apart (above), and in the end by use.
- **Same author.** The cases and the descriptions were written by the same author; 100 percent is an
  upper bound, not a forecast. The adversarial rows push against that.
- **One judge.** Jev picks from the catalog with typed answers; the agent that loads skills in real
  use is another model. A request that misroutes for you is a new row: add it, fix the description
  (600 characters at most), rerun.

## Reproduce

```bash
set -a; . <file with TYPESAFE_API_KEY>; set +a           # never paste the key in a command or a log
python3 tools/trigger-eval.py --dry-run                   # list the cases, no call
python3 tools/trigger-eval.py --runs 3 --jobs 8 --json result.json
python3 tools/behavior-eval.py --jobs 3                   # behavior, writes evals/BEHAVIOR.md
python3 tools/trigger-eval.py --judge claude --jobs 3     # the former judge, to compare
```

Without the key, `--judge auto` (the default) falls back to the `mechanical` role through the `claude`
CLI. The runs cost calls, so CI does not run them: rerun when a description, a `Trigger` row or a
skill body changes, and replace this file.

## Expected-value terminology and evaluator fixes

- Trigger cases validated with `--dry-run` (fingerprint `ab50af7987c2`).
- Judgment and input handling tested with fake judges. Model-backed scores were not refreshed.
