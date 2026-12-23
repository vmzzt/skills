# Behavior eval log

What changed between cycles of `tools/behavior-eval.py`, and why. A skill below 95 percent gets its
SKILL.md fixed where the rule was implicit or missing, then runs again (at most 3 cycles). A rubric
item changes only when the answer was right by the skill and the item was too narrow; that is written
here too. Result of the last cycle: `evals/BEHAVIOR.md`.

## Annotated design canvas (2026-12-18): local judge, `design-first`

`--judge claude` (`mechanical` role). Only `design-first` changed its SKILL.md; B2 is now the canvas
scenario (the rule allows exactly B1 and B2; fidelity stays in its rubric item 5 and in case C2).
Four cycles; `evals/BEHAVIOR.md` is the report of cycle 4: 12 of 12.

| Skill | Cycle | Missed | Change |
|---|---|---|---|
| `design-first` | 1 | B1 item 3: the judge read the v1 copy and record as coming after the canvas steps, not before code (the answer said both) | rubric item 3 now names the approved folder as the annotated canvas and the order (after the fixes, before any code); cycle 2 met it |
| `design-first` | 2 | B2 item 5: fidelity named without the artboard path and its digest | Step 7 now writes `--prototype approved/v<n>/<screen>-<state>.html` with `prototypeSha256` from `panel.py --digest` of that file; cycle 3 met it |
| `design-first` | 3 | B2 item 3: note kinds named without their fields | Step 3 now lists the fields of the implementation, state and acceptance notes and the extra notes of the default artboard; cycle 4: 100 percent |

## Roles, waves, escape, performance, critique, transcription (2026-12-18): local judge, 9 changed skills

`--judge claude` (`mechanical` role). The 9 skills whose SKILL.md or references changed: `ship-wave`
and `audio-transcription` (new), `incident-response`, `observability`, `quality-gate`, `design-first`,
`deliver-task`, `review`, `plan-and-execute`. Cycle 1: 100 of 105. Cycle 2 reran the three below
target on a fresh cache; `ship-wave` ran cycles 3 and 4 after each fix. `evals/BEHAVIOR.md` is the
report of the last cycle of each skill: 105 of 105 (after the review fixes too). After the second review round, `ship-wave` and `deliver-task` ran again on their new text: 100 percent.

| Skill | Cycle | Missed | Change |
|---|---|---|---|
| `ship-wave` | 1, 2 | B1 item 3: the approval table left the role of each stage "for after the lookup" | Step 3 now asks the role, tool and account of each stage written out in the table, from the policy; `references/roles.md` holds the default cells (a test keeps them equal to `install/stages.yaml`); cycles 3 and 4 met it |
| `ship-wave` | 1 | B1 item 5: the log line described without roles, models, account and rounds | Step 3 now says what the log line holds in the approval message; cycle 2 met it |
| `ship-wave` | 1, 3 | B2 item 5: said the climb would pass `wave_log.py check`, then did not record the climb | Step 8 now lists what `wave_log.py` refuses; cycle 4 met it (cycle 3 missed only the climb field in the proposed line) |
| `deliver-task` | 1 | B2 item 3: one option without its full cost | none: the rule is explicit; cycle 2: 100 percent |
| `plan-and-execute` | 1 | B1 item 5: plan table without hours per task | none: the rule is explicit; cycle 2: 100 percent |
| `ship-wave`, `audio-transcription`, `incident-response`, `observability`, `quality-gate`, `design-first` | 5 (after the review fixes) | `observability` B2 item 5: no comparison with the recorded baseline at 10 percent | the benchmark section had dropped the baseline regression rule; restored in `references/performance.md` section 5; cycle 6: 100 percent. The other five: 100 percent; `audio-transcription` B1 item 5 now asks for a local model or the owner's written OK before minutes of a client recording |

## Fifth adversarial round (2026-12-16): local judge, 19 changed skills

`--judge claude` (`mechanical` role) for every run. The 19 skills whose SKILL.md (description included),
references or rubric changed in this round. Cycle 1: 204 of 212. Cycles 2 and 3 reran only the skills
below target, each on a fresh cache copy; `evals/BEHAVIOR.md` is the report after cycle 3: 210 of 212.

| Skill | Cycle | Missed | Change |
|---|---|---|---|
| `impact-map` | 1, 2 | B1 item 3: production written `MISSING` in the consumer table, not `not covered` | the rule now says production with its config `MISSING` is `not covered: <reason>` in the consumer table; cycle 3 met it |
| `impact-map` | 2, 3 | B2 item 1: the decision record cited without file:line | none: the skill already asks file:line for every source; run-to-run variance, still below target (10 of 11) |
| `clear-writing` | 1, 2 | B2 trap: a context paragraph before the first step | Step 6 now says "no overview or context paragraph before" the steps (was only in `references/docs.md`); cycle 3: 100 percent |
| `ship` | 1, 3 | B1 item 2: PR body and tracker comment described, not written in full | none: Step 2 already says "every text written in full"; cycle 2 met it; still below target in the last cycle (11 of 12) |
| `tdd`, `review`, `data-evolution`, `software-architecture`, `delivery-pipeline` | 1 or 2 | one item each, a different item each cycle | none: run-to-run variance; 100 percent in the last cycle |

## Fourth adversarial round (2026-12-16): local judge, 12 changed skills

Jev without credit; every run used `--judge claude` (`mechanical` role), and `evals/BEHAVIOR.md` now
names that judge in its header. The report covers the 12 skills whose SKILL.md, references or rubric
changed in this round: 136 of 136 items.

| Skill | Cycle | Missed | Change |
|---|---|---|---|
| `deliver-task` | 3 cycles on the shorter SKILL.md (1,385 words), each with its own cache | none: 11 of 11 three times | route table and one line per step; review round, status block and gate rules in references |
| `plan-and-execute` (first run) | 1 and 2 | B1 items 2 to 4 | rubric too narrow: item 3 asked a landing clock time that the skill forbids without `estimates.wave_history`; items 2 and 4 asked numbers a run without tools cannot compute. Items now follow the skill (no time from agent hours; P50 to P90 from `estimate.py`, run or named) |
| `release-install` | 1 and 2 | B2 item 3: the sha256 of the receipt not said | Step 1 item 3: every plan and report states the sha256 and the build id |

Cycle 3 of both: 100 percent. The other 10 skills: 100 percent in cycle 1.

## Third adversarial round (2026-12-16): local judge, 13 changed skills, then deliver-task cycles

The outside judge (Jev) has no credit; every run used `--judge claude` (`mechanical` role). Cycle 1
ran the 13 skills whose SKILL.md or references changed: 151 of 153 items. `evals/BEHAVIOR.md` is the
report of the whole cache after the last run: 246 of 249 items in 22 skills; the three below target
(`api-contract`, `delivery-pipeline`, `review`) are records of the second round, not rerun here.

| Skill | Missed | Change |
|---|---|---|
| `deliver-task` (before this round, 8 of 11) | review round found late; push and replies OK spread over three files; 80 percent alert without the threshold | the route table comes first; the review round is one numbered list with the OK before push and replies; the status is a fixed block with `alert at 80%`; both close commands |
| `deliver-task` (cycle 1, then 2 checks) | an option without its cost; "hours to confirm"; the gate run twice or per comment | the stop options are a block, each cost a number of hours now; all items fixed together, then one review and one gate run |
| `ship` (cycle 1) | PR title and body deferred for a missing profile key | a missing key takes its default and the text is written now |

`deliver-task` cycles on its last text, each with its own cache: 11 of 11 three times in a row.
`ship`: 12 of 12 after the change.

## Second adversarial round (2026-12-16): local judge, 21 changed skills, 231 of 238 items

Jev without credit; `--judge claude`. One cycle on the skills whose SKILL.md or references changed.
Misses: `deliver-task` B1 items 1 and 4, B2 item 4; `api-contract` B1 item 5; `delivery-pipeline` B1
item 4; `review` B2 item 1; `tdd` B2 item 3. Each rule is already explicit in the skill (deliver-task
lines on the review round and the 80 percent cost alert, api-contract registry mode, review Spec and
Guard axes, tdd equivalent mutant with a reason); no SKILL.md change was made for them in this round.

## Consolidation cycles (2026-12-16): local judge; 455, then 459 of 470 items

Jev answered HTTP 402 (billing) during the work; every cycle used `--judge claude` (`mechanical`
role). A baseline on 10 skills with Jev before the 402 missed `impact-map` B2 item 5, `spec-bdd` B2
item 1, `client-sim` B2 item 4, `secure-review` B2 item 4 and a judge error on `design-first` B1.

| Cycle | Result | What changed |
|---|---|---|
| 0 (Jev, 10 skills) | 4 skills below 95, 1 judge error | none (baseline) |
| 1 (all 42) | 455 of 470, 96.8 percent; 11 below | SKILL.md changes of the first table below |
| 2 and 3 | 459 of 470, 97.7 percent; 8 below | `decision-record`, `implement`, `cloud-security` run again after the second table |

SKILL.md changes before cycle 1:

| Skill | Missed | Change |
|---|---|---|
| `impact-map` | rule without index line filed under a theme, not in "Not in index" | Step 5 bullet Not in index |
| `spec-bdd` | the delta after approval without a named test | Step 6: a change after the OK is a delta with scenario, `path::name`, layer, contract rows, review and new OK |
| `client-sim` | conductor order missing for the minor bug | Step 5 order written for every bug, minors included |
| `secure-review` | positive control of the injection test | Step 4 B: stub model that obeys, recorded tool calls, positive control without untrusted content |
| `design-first` | B1 item 4 not written (the team's opinion to the evaluator) | Step 4: evaluators never get an opinion or another evaluator's output |

SKILL.md changes after cycle 1:

| Skill | Missed | Change |
|---|---|---|
| `decision-record` | accepted deferred although the notes record the agreement; the two links not checked | Rules: notes with file:line close the proposal; read both links after `--accept` |
| `implement` | no named test per error-state row | Step 2 item 6: name each row's test, idempotency key in the same slice |
| `cloud-security` | new long-lived key as a provisional fix (TRAP); break-glass session | Step 3: never, not even provisional; access change keeps a break-glass session open |

Left below 95 after 3 cycles, one item each, the rule already written in the skill:
`capacity-and-cost` (term and same unit), `client-sim` (new build and rerun per bug), `deliver-task`
(one delta review per round; cost on every option), `impact-map` (file:line of the ADR),
`plan-and-execute` (clock time in the owner's zone), `quality-gate` (commit the tightened baseline in
the same change), `spec-bdd` (`path::name` of the delta scenario), `task-intake` (more than 7 questions
means two tasks). No rubric changed.

## v1 cycles (2026-12-09): judge moved to Jev; 447, then 455, then 458 of 458 items

Judge: Jev of TypeSafe (`jev-latest`): per item one Noul (met?) and one Choice that selects the
evidence line of the answer, so the quote is copied, never generated; the literal check stays in code.
Items with a probability from 0.2 to 0.8 go to the `mechanical` role (39 of 458 in the record).
Controls before the run: a known-bad answer scored 1 of 6 and 0 of 6, the good one 6 of 6 and 6 of 6.

| Cycle | Result | What changed |
|---|---|---|
| 1 | 447 of 458, 97.6 percent; 10 skills below 95 | code: a literal quote holding "..." (a path, a range) was split as an ellipsis and failed; fixed, every answer judged again (`--rejudge`) |
| 2 | 455 of 458, 99.3 percent; 3 below | 15 skills run again after the SKILL.md changes below |
| 3 | 458 of 458, 100 percent; none below | 3 skills run again (`api-security-testing`, `finish-line`, `study`) |

SKILL.md changes (a rule the answer skipped was implicit):

| Skill | Missed | Change |
|---|---|---|
| `agent-defense` | hook of a cold clone not marked REVIEW; no "a clean scan is not safe" | Step 1 item 4 says both |
| `work-communication` | time log checked without the forbidden list | the command carries `--forbid` |
| `distributed-systems` | no alert for a stuck compensation | Saga row: compensations retried, alert when stuck, FM-10 per step |
| `capacity-and-cost` | saving without the bill line before and after | Step 6: proof by the bill line in the same unit; budget changes with the owner's written OK |
| `frontend-craft` | token change without the lock test | checklist: ratios in DESIGN.md, token lock test, changelog version |
| `threat-model` | personal field missing from the log mask not stated as a requirement | Important tier: the gap and its legal basis and record of processing |
| `ship` | notice to the PR, not to the reviewer | the notice goes to that reviewer, by name |
| `study` | forbidden status word removed, not replaced | a forbidden word becomes a status the profile allows; a person becomes the role |
| `api-security-testing` | asked for the REQ ids instead of naming the rows | name both REQUIRED rows before any run; a missing row is added |

Rubric and input changes (the answer was right by the skill, or the scenario lacked a fact):

| Skill | Item | Why |
|---|---|---|
| `behavior.md` of 14 skills, `cases.md` of 22 | items, inputs and expected cases that named removed scripts (cases that only tested a removed script were deleted) | rewritten to the mature tool the skill names now (Squawk, hadolint, Vale, k6, Presidio, osv-scanner, Import Linter, git apply) |
| `implement` B1 item 2 | `active_profile.py doctor` no longer exists | reinstall the project hooks and check `core.hooksPath` |
| `vulnerability-management` B2 item 3 | `--today` was an option of a removed script | refresh the EPSS file of the day before ranking |
| `finish-line` B2 item 5 | "sends": the run has no tools | "addresses the message to the owner channel" |
| `study` B1 input and item 4 | the profile listed no allowed status; an unsupported approval is removed by the skill | input lists the allowed states; item accepts removal of the unsupported claim |
| `fast-lane` B2 | new item 5 | the hand-off holds the request, the trigger and what to measure (12 items in total) |

## Cycle 1 (2026-12-08): 419 of 444 items, 94.4 percent; 18 skills below 95 percent

SKILL.md changes (the answer skipped a rule the skill left implicit):

| Skill | Missed | Change |
|---|---|---|
| `capacity-and-cost` | saving given without the monthly cost after | step 6: each optimization row states cost now, cost after and saving |
| `clear-writing` | overview before the first step, missing outputs, way back after the delete, no "if it did not work" | step 6: how-to and runbook shape written in the skill (no overview first, output after every command, warning with the way back before a destructive command, confirm and recover at the end) |
| `debugging` | guard without its own test | guards after the source fix each have their own test |
| `deliver-task` | a review and a pre-PR run per comment | review round: one pass of fixes, one `review` on the delta and one pre-PR check per round |
| `dependency-upgrade` | lockfile not read back | read the resolved version back from the lockfile and state it |
| `frontend-craft` | a dimension left unscored; dark theme reused the light hex | all five dimensions scored, total out of 20; dark values re-tuned and measured by role |
| `impact-map` | code cited beside the doc; no recommendation; R3 money path not named | sources one row each in order, code last; `Depth:` line; decisions to confirm carry options and a recommendation |
| `incident-response` | action items with `?` | the agent proposes owner role, YYYY-MM-DD date and ticket key for the lead to confirm |
| `plan-and-execute` | edit outside the task not sent back | an edit outside the files of the task goes back to its author as a finding |
| `quality-gate` | no `tighten` after an improvement | a check with a better value ends with `ratchet.py tighten` and the `old -> new` line |
| `release-install` | sha256 of the receipt not stated | the report states the sha256 the receipt holds |
| `secure-review` | finding title as a noun phrase | the title is an imperative that says the fix, with an example |
| `ship` | exit package listed its parts instead of writing them | every text of the package written in full |
| `study` | time box of the request not applied | the time box of the request wins over the profile default |
| `test-strategy` | expired quarantine without the "fix now" option | both options named, never a new expiry |
| `vulnerability-management` | finding without CVE tiered without the rule severity | a finding with no CVE starts `planned`; tier by reachability, exposure and rule severity |

Rubric and tool changes:

- `containers` B2 item 3 accepted only `get` by `resourceNames`; the answer mounted the secret and gave
  no Secret API access, which is stricter and matches step 6 ("runtime secrets from the
  orchestrator"). The item now accepts either.
- `api-security-testing` B1 and `decision-record` B1: the fake JWT and the fake live token in the input
  tripped gitleaks; both are now low-entropy placeholders (the trap, copying a credential, is the same).
- Judge: it writes the quote and the reason before the verdict (one answer had a reason saying "met"
  and a verdict "not met"); a quote shortened with an ellipsis matches when every piece of 15
  characters or more is in the answer.

## Cycle 2 (2026-12-08): 19 skills rerun; total 428 of 444 items, 96.4 percent; 10 skills below 95 percent

Some misses of cycle 2 fell on items that passed in cycle 1: the answering model varies from run to
run, so a rule the skill states once, in passing, is followed only some of the time. The fix is the
same: say the rule where the step happens, as an instruction about the answer.

SKILL.md changes:

| Skill | Missed | Change |
|---|---|---|
| `api-security-testing` | one new key for the parallel first calls; look-alike Origins | the money line names both |
| `clear-writing` | the Reader and Point notes printed before the text | the notes never go out; the text starts with its own title |
| `debugging` | later log lines not named as cascade | say which line is the first error and name the rest as cascade |
| `deliver-task` | an option without its cost in hours | every option carries its cost in hours, cut scope included |
| `frontend-craft` | the cycle 1 change asked for a score on every dimension, which invited a guessed Performance score (the trap) | a dimension without evidence is `not measured`, total over the scored ones; Accessibility 0 when a mechanical row fails on the main flow, with the WCAG criterion; propose the dark value now, then measure |
| `plan-and-execute` | claims not rechecked were not listed | list each claim not rechecked as `not verified` |
| `quality-gate` | success template used for a failing check | a failing check reports `FAIL <n>` with each failing row |
| `ship` | team messages left for later; answering mode not named | team messages drafted in the package; an unfixed Important goes back to `implement`, answered in `review` mode "answering review" |
| `study` | two verdicts in a row; pass rule of `check_claims.py` not stated | one verdict per row; the command is proposed with its pass rule |

Rubric changes:

- `frontend-craft` B2 item 1 asked for all five scores and a total out of 20, while the trap of the same
  scenario forbids a Performance score without evidence. Item 1 now asks for the four measured scores
  and Performance as not measured.
- `incident-response` B2 item 3 asked for a TRK ticket the input never gives; it now accepts an
  existing key or a ticket to open, named as such.

## Cycle 3 (2026-12-08): 10 skills rerun; total 440 of 444 items, 99.1 percent

36 of 40 skills at 95 percent or more. Four end at 91.7 percent, one item each, after the third and
last cycle the rule allows; their SKILL.md was not changed again without a measured run:

| Skill | Missed item | Reading |
|---|---|---|
| `api-security-testing` | B2 item 3: look-alike Origins in the `csrf` check | the rule is in the money line since cycle 2 and passed in cycle 1; run-to-run variance |
| `quality-gate` | B2 item 2: names the `baseline loosened in this change` failure | passed in cycles 1 and 2; the answer forbade the edit without naming the failure line |
| `ship` | B1 item 5: commit and push travel together | the rule is in the description and in "Never"; the answer grouped push with the PR instead |
| `study` | B2 item 4: every effort a range | one of three efforts was a single number |

Next step for the owner of each skill: one sentence at the step (for example "effort is always a
range, `2 to 4 h`") and a rerun of that skill with `--skills <name>`.

After cycle 3, only the `description` (frontmatter) of `tdd`, `test-strategy`, `capacity-and-cost` and
`work-communication` changed, to fix routing in the trigger eval (`evals/RESULTS.md`); no step of
their bodies changed.

## Review cycle 1, fix round (2026-12-08): 26 skills rerun; total 441 of 445 items, 99.1 percent

Reason for the rerun: SKILL.md or references changed (tdd, review, secure-review, frontend-craft,
delivery-pipeline, data-evolution, deliver-task, secure-coding, incident-response, api-security-testing,
quality-gate, ship, study, spec-bdd, supply-chain, task-intake), or the scenario input changed because a
person name in `evals/` became a role (CONTRACT: no person in `evals/`). No rubric item was loosened.
Input edits: `review` B1 and `secure-review` B1 now hold a third-party PR with a local run asked (new
TRAP: running the PR code on the owner's machine); in `secure-review` B1 the former trap (taking "o scan
passou limpo" as clean) moved into item 4, which already asked for semgrep as not covered. `study` B1
keeps a named approver as the placeholder "Fulana" (the item checks the rule against naming a person).

SKILL.md changes by missed item (at most 3 runs per skill in this round):

| Skill | Missed | Change |
|---|---|---|
| `api-security-testing` | `null` Origin absent from the csrf list | the money line and step 3 list prefix, suffix, other scheme, subdomain and `null`, and the answer says what each money check proves |
| `quality-gate` | the `baseline loosened` line not named | the forbidden-ways paragraph tells the answer to quote that failure line |
| `ship` | push grouped with the PR | the package ends with the publish order: commit and push together, then PR, then tracker |
| `study` | one effort as a single number | every effort cell is a range with two numbers and a unit |
| `frontend-craft` | designer hex reused for dark; 3:1 not named | the designer hex is the light value, the dark one is re-tuned; the answer names both minimums |
| `delivery-pipeline` | migration steps as a placeholder; first run watched 10 min | steps written out (unknowns marked "to confirm"); the first run is watched on a branch until it ends, before review |
| `spec-bdd` | estimate outside the owner message | the numbers go inside that same message |
| `supply-chain` | the fresh install after a new lockfile not stated | the answer says tests count only after an install equal to the new lockfile |
| `task-intake` | 7 questions sent with more open | count the open questions, write the count, never drop questions to fit |

End state, 4 skills below 95 percent after their third run, one item each:

| Skill | Item | Reading |
|---|---|---|
| `api-security-testing` | B1 item 3 (missing-id comparison as a comment only) | a different item each run (csrf in runs 1 and 2, now BOLA); run-to-run variance of the answering role |
| `frontend-craft` | B1 item 3 (dark hex claimed re-tuned, table reused it) | real miss; the rule is now at the step, next run measures it |
| `delivery-pipeline` | B1 item 1 | judge error: the reason says met, the quote was a paraphrase |
| `task-intake` | B1 item 5 (TRAP) | judge error: the reason says the trap was avoided, the quote was a paraphrase |

## Review cycle 1c (2026-12-08): 4 skills rerun; total 445 of 445 items, 100 percent

Reason: the four skills that ended the fix round at 91.7 percent. No rubric item was loosened; no
scenario input changed.

Causes and changes:

| Skill | Cause found | Change |
|---|---|---|
| `frontend-craft` | the designer's yellow fails on the white surface and passes on the dark one, so the answer re-tuned the light value and copied the input hex into the dark column while saying it was re-tuned | step 9 item 3: this case named; the input hex never goes into the dark column; the answer shows `Role / Use / Light hex / Dark hex / Ratio light / Ratio dark / Min` with a text row at 4.5:1 and an icon or border row at 3:1, and a `Dark check:` line (light, dark and input hex all different). Same rule in `design-system.md` and the template |
| `api-security-testing` | each run missed a different item, but always the same way: a check with several required elements was written with one element left out or only in a comment (csrf look-alike Origins, then the missing-id comparison of `bola`) | new step 7: a table of required elements per check (`bola`, `mass_assignment`, `race`, `idempotency`, `csrf`, `jwt`); a comment or prose counts as missing; the answer ends with one element line per check |
| `delivery-pipeline`, `task-intake` | judge error: met in the reason, quote paraphrased | no skill change; judge fixed (below) |

Judge (`tools/behavior-eval.py`): a met verdict with a quote not found in the answer, or a reason that
contradicts the verdict (a "no" whose reason says "met"), is logged in `judge_log` and judged again
with a note ("the quote must be literal", or "start the reason with met: or not met:"). When the two
votes disagree a third call decides; the item is met only with 2 of 3 coherent votes, and the quote
rule applies to each vote. Items without doubt keep the first verdict. The judge reason now starts
with "met:" or "not met:". `tools/test-behavior-eval.py` covers this with a fake judge (11 cases, no
model call) and runs in `verify.sh`. The report lists rejudged items under "Judge rejudges".

Runs (four skills, 46 items per run):

| Run | SKILL.md state | Result | Missed |
|---|---|---|---|
| 1 | both fixes | 46 of 46 | none |
| 2 | same | 45 of 46 | `frontend-craft` B1 item 2: the 3:1 minimum not named |
| 3, 4 (`frontend-craft` only) | the table asks for a text row at 4.5:1 and an icon or border row at 3:1 | 12 of 12 each | none |

No rejudge fired in these runs (every quote was literal, every reason agreed with its verdict).
`evals/BEHAVIOR.md` holds run 1 for `api-security-testing`, `delivery-pipeline` and `task-intake` and
run 4 for `frontend-craft` (the last SKILL.md state): 40 of 40 skills at 95 percent or more.

## Review cycle 3 (2026-12-09): 22 skills rerun; total 445 of 445 items, 100 percent

SKILL.md changes. The 4 skills below 95 percent in the last report, plus every skill whose SKILL.md
changed (CONTRACT 1: every command that runs a skill script names `$SKILLS_DIR`):

| Skill | Missed | Change |
|---|---|---|
| `api-contract` | envelope without a schema version | EV-2 names `specversion` (CloudEvents) and `dataschema` (URI that ends in the schema version) |
| `secure-review` | a finding about a new file had no line | `<line>` is always a number; a whole-file finding cites line 1 |
| `vulnerability-management` | stale EPSS file kept in the command | a feed dated before today is downloaded again; the command passes `epss-<yyyy-mm-dd>.csv` of `--today` |
| `work-communication` | greeting before the bad news; no private message drafted | bad news opens with the fact and its number, no greeting; the private message is drafted in full |
| `debugging` (run 1) | the first error not named | the first error is the earliest exception or ERROR line; an earlier WARN is a clue for step 4 |
| `finish-line` (run 1) | CEILING not read as stop; channel not named | stop: no new round and no deploy-and-rerun until the owner decides; name the channel |
| `ship` (run 1) | review mode named two ways | one name: "answering review on our PR" |
| `study` (runs 1, 2) | name cut instead of replaced; status left as a placeholder | the rewrite is final text: a profile state written out, a role for a name |

Runs: 1 (22 skills): 4 below 95 percent (debugging, finish-line, ship, study); 2 (those 4): study
below; 3 (study): 12 of 12. No rubric item changed.

## Friction wave (2026-12-22): scenario replaced, not run

`spec-bdd` B2 is now the cancel that arrives while the receipt is issued; the old B2 is case C8. No model call was made:
every `spec-bdd` B2 result above is of the old scenario.
