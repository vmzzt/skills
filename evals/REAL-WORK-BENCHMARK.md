# Real-work benchmark: skill adherence and outcome

The trigger eval asks whether the judge picks the right skill from a description. The behavior eval
asks whether an agent that follows a skill does what it says. Neither asks what happens on a real
task: did the agent that delivered it run the chain its lane requires, did the gates happen, and did
the result hold? This benchmark answers that from the transcripts of the agents, never from their
report. A report says what the agent believes it did; the transcript shows the tool calls it made.

Tool: `tools/skill-adherence.py` (tests: `tools/test-skill-adherence.py`).

## What is measured, per task

| Column | Source | Meaning |
|---|---|---|
| Lane | the conductor, by `fast-lane` Step 2 and `deliver-task` Step 2 | which chain the task owed |
| Expected | lane table below | mandatory skills of the lane |
| Invoked | `Skill` tool calls in every transcript of the task (author, subagents, reviewers) | what actually ran |
| Adherence % | expected slots filled over expected slots | the headline number |
| Gates passed, skipped | tool calls and their results (rules below) | red test first, independent review, gate green, proof |
| Brief lines | first user message of the author transcript | how many of the three fixed lines of `plan-and-execute/references/subagent-brief.md` the brief carried |
| Claim vs invoked | the last `Skills used:` line of the author against Invoked | `overclaims X` when the report names a skill the transcript never ran |
| API calls, context peak, tokens out | `usage` of each assistant message, counted once per message id | cost |
| Escapes | defect escape records (`incident-response/scripts/escape_report.py` format) whose `pr` is the task PR | outcome after merge |
| Score, verdict | formula below | one number and one color per task |

## Lanes: expected chain and mandatory gates

From `CONTRACT.md` section 6 (G0 to G8), `deliver-task` Step 2, `fast-lane` and `ship-wave`. A slot
written `a or b` is filled by any of the names.

| Lane | Mandatory skills | Mandatory gates | When |
|---|---|---|---|
| fast | fast-lane, review | review, verify | `fast-lane` with no trigger of its Step 2 |
| slow | deliver-task, impact-map, tdd, review, finish-line | red, review, verify, proof | any trigger of `fast-lane` Step 2; infra, destructive data work, security fix |
| wave | ship-wave, review, finish-line | review, verify, proof | a conductor running a batch of tickets with parallel agents |
| skill | writing-skills, tdd, review | red, review, verify, proof | a change to a skill, an eval or a tool of this repository |
| study | study | none | read-only investigation whose deliverable is a report |
| review | review or secure-review or post-wave-audit | none | the task is a review or an audit of someone else's work |
| audit | secure-review or vulnerability-management or cloud-security or threat-model or post-wave-audit | none | a security exposure check with no change |

Third-party names count for the core skill they fulfill: `test-driven-development` is `tdd`,
`systematic-debugging` is `debugging`, `code-review` and `requesting-code-review` are `review`. A
namespaced name (`plugin:skill`) counts by its last part. Reading a `SKILL.md` with a file tool does not
count: in a tool with a skill mechanism, the mechanism is the evidence.

## Gate rules (what the transcript must show)

| Gate | Passes when |
|---|---|
| red | a test or gate command (pytest, unittest, `verify.sh`, `npm test`, `cargo test`, `dotnet test`, `go test`, `make test`, a `test-*.py`, the evals) failed, and a later run passed |
| review | a reviewer transcript is attached to the task, or the author dispatched an agent whose description says review or audit, or `review` or `secure-review` was invoked |
| verify | at least one test or gate command ran and the last one passed |
| proof | `finish-line` was invoked, or a finish-line script, `gh pr checks`, `gh run watch` or `gh run view`, or a close check (`--stage close`) ran |

A run failed when its tool result is an error or its output holds a failure line (`N failed` with N
above zero, `FAILED`, `verify: FAILED`, `AssertionError`, a traceback). These are proxies: `red` sees a
red run before a green one, not that the test was written before the code. The proxy errs toward
passing, so a skipped gate is a strong signal and a passed gate is a weak one.

## Score and verdict

- `score = round(0.5 x adherence + 0.5 x gates passed over gates mandatory) - 10 x escapes`, floor 0.
- **green**: adherence at least 90 percent, no mandatory gate skipped, no overclaim, no escape.
- **red**: adherence under 60 percent, or two or more mandatory gates skipped.
- **yellow**: everything else.

A task still running is scored on its transcript so far and marked as such; score it again when it ends.

## How to run it

1. Find the transcripts of the task. Subagents live under the project folder of the agent tool, in
   `<session>/subagents/agent-*.jsonl`, each with a `.meta.json` that holds the short description the
   conductor gave. `skill-adherence.py --list <project folder> --since <ISO> --until <ISO>` lists them
   with start, end and description. A PR maps to its transcript by its branch name.
2. Write the tasks file: one entry per task with lane, kind of agent (the role and the tool, for the
   ranking), transcripts, reviewer transcripts, PR, status. A main session holds many tasks: cut it
   with `since` and `until`.
3. `skill-adherence.py --tasks tasks.json [--escapes escapes.jsonl]` prints the table and the ranking of
   missed skills by kind of agent; `--format json` keeps the record.
4. The scorecard (task names, PRs, transcript paths) is private and stays with the owner, never in this
   repository. What enters here is the method and, when it changes a rule, the aggregate number.

## Privacy

Transcripts hold commands, tool output and message text, which may carry secrets or client data. The
tool reads them in memory only to classify a run and prints only tool names, skill names, counts and
timestamps. A claimed skill name is kept only when it is a name the benchmark knows. A test proves that
a token in a command, in a tool output and in the report never reaches either output format.

## First run, two days of real work

25 tasks over two days: 16 that owed a chain (slow, skill, wave) and 9 studies, reviews and audits.

| Group | Tasks | Mean adherence | Green |
|---|---|---|---|
| slow, skill, wave | 16 | 31.7 percent | 0 |
| study, review, audit | 9 | 100 percent | 9 |

- `review` was the most skipped mandatory skill: missing in 15 of the 16 tasks that owed it, and the
  review gate was skipped in 12 of 16. The merged PRs of the batch had no review seat at all.
- `tdd` was missing in 11 of 15; `finish-line` and `impact-map` in every slow-lane task that owed them.
- Only 1 of 25 author reports carried a `Skills used:` line, and no brief carried the root-cause line or the
  `Skills used:` line of the fixed brief. One brief listed the whole slow-lane chain and the agent still
  ran only the entry skill: a list in the brief is not enough without a check at the close.
- No defect escape was recorded yet for these PRs: the escapes column is zero for lack of data, not as
  proof.
