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
| Invoked | `Skill` tool calls and slash commands the user typed (`<command-name>/name</command-name>` in a user entry of a main session, `isSidechain` false and not meta; never in tool output, nor in a subagent brief, which the parent wrote), in every transcript of the task | what actually ran |
| Adherence % | expected slots filled over expected slots | the headline number |
| Gates passed, skipped | tool calls and their results (rules below) | red test first, independent review, gate green, proof |
| Brief lines | first user message of the author transcript | how many of the three fixed lines of `plan-and-execute/references/subagent-brief.md` the brief carried |
| Claim vs invoked | the last `Skills used:` line of the author against Invoked | `overclaims X` when the report names a skill the transcript never ran |
| API calls, context peak, tokens out | `usage` of each assistant message, counted once per message id | cost |
| Escapes | defect escape records (`incident-response/scripts/escape_report.py` format) whose `pr` is the task PR | outcome after merge |
| Score, verdict | formula below | one number and one color per task |

## Lanes: expected chain and mandatory gates

Each slot cites the line of the core that makes it mandatory. A slot written `a or b` is filled by any
of the names. The task gives what the chain depends on: the risk (`R0` to `R3`) for the slow lane, the
number of tickets for a wave, `bug` for a fast-lane fix, `screen` and `build` as slow-lane modifiers.

| Lane | Mandatory skills | Mandatory gates | Source |
|---|---|---|---|
| fast | fast-lane, review, ship | review, verify; red when `bug` | `fast-lane` Step 7 items 3 and 4, Step 4 item 3 |
| slow R0 | deliver-task, task-intake, finish-line, implement, review, ship | review, verify, proof | `deliver-task` Step 1 item 2, Step 2 gate table (G0, G5, G7, G8) |
| slow R1 | R0 plus impact-map, tdd | red, review, verify, proof | G1 (consumers only), G4 |
| slow R2 | R1 plus spec-bdd, test-strategy | red, review, verify, proof | G2 |
| slow R3 | R2 plus secure-review | red, review, verify, proof | G7 at R3 |
| slow modifiers | `screen`: design-first; `build` at R2 or R3: client-sim | as the risk | G3, G6 (a deliberate reading: the gate table says yes at R3, but with no build there is nothing to simulate, so client-sim is owed only with `build`) |
| wave | ship-wave, review; post-wave-audit above 3 tickets | review, verify, proof | `ship-wave` Steps 5 and 6 |
| round | deliver-task, review; tdd when `bug` | review, verify; red when `bug` | `deliver-task/references/review-round.md`: no new intake, step 2 (a fix that is a bug is written red with `tdd`), step 4 (one review on the delta, one run of the gate command) |
| study | study | none | read-only investigation whose deliverable is a report |
| review | review or secure-review or post-wave-audit | none | the task is a review or an audit of someone else's work |
| audit | secure-review or vulnerability-management or cloud-security or threat-model or post-wave-audit | none | a security exposure check with no change |

A change to this repository (a skill, an eval, a tool) is the slow lane at its risk: a `SKILL.md` body
is an agent instruction file, R3 by `deliver-task` Step 2. A skill a house profile adds (an authoring
skill of another collection, for example) is not counted here; the benchmark measures the core chain.

Third-party names count for the core skill they fulfill: `test-driven-development` is `tdd`,
`systematic-debugging` is `debugging`, `code-review` is `review`, `finishing-a-development-branch` is
`ship`. A skill that answers review comments is not a review and has no alias. A namespaced name
(`plugin:skill`) counts by its last part. When the agent tool has a built-in command with the name of a
core skill, the core skill cannot load: `--ship-by-hand` (task field `ship_by_hand`) fills the `ship`
slot when the author opened the PR (`gh pr create` whose result is not an error and holds the `/pull/N`
URL; the command text alone never counts), and the row shows `ship (by hand)`. Reading a `SKILL.md` with a file tool does not count: in a
tool with a skill mechanism, the mechanism is the evidence.

## Gate rules (what the transcript must show)

| Gate | Passes when |
|---|---|
| red | a test or gate command (pytest, unittest, `verify.sh`, `npm test`, `cargo test`, `dotnet test`, `go test`, `make test`, a `test-*.py`, the evals) failed, and a later run passed |
| review | a reviewer transcript is attached to the task, it is not the author, and it invoked `review` or `secure-review` (the same rule fills the review slot and passes the gate). Not the author means: not the same file, not a copy (same content hash) and not the same session and agent id. The author invoking `review` itself, or dispatching an agent whose description says review, is not a seat (the dispatch is reported apart as `review_agents_dispatched`). In the fast, slow and wave lanes the `review` and `secure-review` slots are filled only from reviewer transcripts |
| verify | at least one test or gate command ran and the last one passed |
| proof | `finish-line` was invoked, or a finish-line script, `gh pr checks`, `gh run watch` or `gh run view`, or a close check (`--stage close`) ran |

A run failed when its tool result is an error or its output holds a failure line (`N failed` with N
above zero, `FAILED`, `verify: FAILED`, `AssertionError`, a traceback). The runs of every author
transcript are ordered by their timestamp before `red` and `verify` are read, never by the order of the
files. These are proxies: `red` sees a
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
   with start, end, id and the length of the description (never its text, which may name a client);
   read the description of a candidate yourself. A PR maps to its transcript by its branch name.
2. Write the tasks file: one entry per task with lane, risk (slow) or tickets (wave), kind of agent (the role and the tool, for the
   ranking), transcripts, reviewer transcripts, PR, status. A main session holds many tasks: cut it
   with `since` and `until`.
3. `skill-adherence.py --tasks tasks.json [--escapes escapes.jsonl]` prints the table and the ranking of
   missed skills by kind of agent; `--format json` keeps the record.
4. The scorecard (task names, PRs, transcript paths) is private and stays with the owner, never in this
   repository. What enters here is the method and, when it changes a rule, the aggregate number.

## Privacy

Transcripts hold commands, tool output and message text, which may carry secrets or client data. The
tool reads them in memory only to classify a run and prints only tool names, skill names, counts and
timestamps. A claimed skill name is kept only when it is a name the benchmark knows. An invoked name that is not
shaped like a skill (lowercase letters, digits, `:`, `_`, `-`, at most 64) prints as `<invalid>`. A test proves that
a token in a command, in a tool output and in the report never reaches either output format.
`--list` prints the transcript id and the length of the conductor's description, never the text; a
test proves a client name in the description stays out.

## First run, two days of real work

25 tasks over two days: 16 that owed a chain (slow at its risk, wave) and 9 studies, reviews and audits.
Scored with the lane table above (a first draft that scored a shorter chain and counted the author's own
review gave 31.7 percent; the independent review of this tool found both errors).

| Group | Tasks | Mean adherence | Green |
|---|---|---|---|
| slow, wave | 16 | 3.7 percent | 0 |
| study, review, audit | 9 | 100 percent | 9 |

- Every task that owed a chain ran at most its entry skill, `tdd` or a specialist. `task-intake`,
  `finish-line`, `impact-map`, `implement` and `ship` were missing in all 15 slow-lane tasks; `deliver-task`
  in 14 of 15.
- The review gate was skipped in 15 of 16: only one task had a reviewer transcript of its own. The
  merged PRs of the batch had no review seat before the merge.
- No brief carried the root-cause line or the `Skills used:` line of the fixed brief, and only 1 of 25
  author reports carried a `Skills used:` line. One brief listed the whole slow-lane chain and the agent
  still ran only the entry skill: a list in the brief is not enough without a check at the close.
- No defect escape was recorded yet for these PRs: the escapes column is zero for lack of data, not as
  proof.
