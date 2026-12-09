# Estimation by reference class (P50, P80, P90)

Read at `plan-and-execute` Step 2. The script is `estimate.py`; the record at close is `record_actual.py`.

## Why not hours per item

An agent that writes "10 h" per item mixes three different times: its own working time, the clock
time with waits on people, and the size of a card that later becomes several PRs. Measured on real
deliveries of one owner (164 PRs, agent hours from the transcripts): hours written per card ran about
20 times above the agent hours of one PR of the same class, while a block of cards measured in clock
time with waits came out near the plan. The same number was wrong in both directions because the
unit was never fixed. A reference class fixes it: the number of a new item is what items of the same
class really cost, read from the history, with its spread.

## The three numbers

| Number | Meaning | Use |
|---|---|---|
| P50 | half of the deliveries of this class cost less | the plan and the checkpoint at half of it |
| P80 | 4 in 5 cost less | what is promised to the owner (`estimates.quote`) |
| P90 | 9 in 10 cost less | the risk line: what a bad case costs |

Each number is printed three times: agent hours (sum by Monte Carlo over the items, never the sum of
the high ends), the critical path with N agents (list scheduling with the dependencies; the date
comes from here, never from the sum), and clock hours (the path plus waits on people and on the
review or CI queue, drawn from the history).

## Classes

One per item, by its main deliverable. The class names are fixed so the history stays comparable.

| Class | The item is |
|---|---|
| `ui-tweak` | visual, text or layout change on existing screens; no new flow, no new data |
| `ui-flow` | new screen, dialog or user flow, wired to data that already exists |
| `backend-feature` | new behavior in a service, API, worker or CLI: route, method, field or job |
| `security-boundary` | permission, isolation, authentication, secrets, sandbox, guard or audit trail |
| `bugfix` | defect with a known symptom in existing behavior; local fix |
| `release` | version bump, build, packaging, installer, deploy or publication |
| `test-proof` | tests only: flaky test, load script, end to end proof, harness |
| `integration` | external system, provider, account, API version or third-party tool |
| `review-round` | fixes of findings that a review, QA or clicked test sent back |
| `study` | investigation, estimate, design or document with no production code |

Risk is R0 to R3 of `deliver-task` Step 2. Granularity: one item is one delivery the history also
records (one PR, or one card when the history holds cards). Never estimate a card with PR rows, or
the reverse: split the card into the PRs it will need, or keep a history of cards.

## Uncertainty factors

The classifier gives each factor a probability; the script draws, with that probability, from the
rows of the class that carried the factor (or from its upper half when fewer than 3 did).

| Factor | Holds when | Measured effect (median agent hours, with against without) |
|---|---|---|
| `unclear_scope` | the request leaves a decision open that changes what is built | about 2 times |
| `multi_repo` | two or more repositories or deployables change | about 1.6 times |
| `new_surface` | a new route, permission, integration, persisted field or privileged action | about 1.4 times |
| `human_wait` | a person must answer, approve or grant access before the end | clock only |
| `external_dependency` | a third-party service, sandbox or account must work for the proof | small |
| `flaky_area` | the area has unstable tests, timing or environment | clock and rework |
| `visual_proof` | accepted only with a clicked or visual proof on a running build | clock |

Other measured drivers: diff size (rank correlation 0.5 with agent hours; above 1000 changed lines
about 2 times the median) and R3 (about 1.6 times R2).

## Classification

With `TYPESAFE_API_KEY` set, `estimate.py --classify items.csv` asks the Jev model of TypeSafe one
request per item: class (choice), risk (choice) and each factor (probability). Jev returns typed
judgments, never hours; the numbers are computed by code from the history. The key is read from the
environment only and never printed. Without the key the `strong` role fills the same three columns
with the tables above, and writes the fact that decided each class in the plan.

## History file (`estimates.history`)

A CSV outside the repository (it holds client work). Columns are in the docstring of `estimate.py`.
`record_actual.py` appends one row at the close of each delivery, with agent hours measured from the
transcripts (a gap counts when shorter than 15 minutes, or shorter than 60 minutes while a tool call
runs), the clock hours, the waits apart, and the P50/P80/P90 given at the start. Its output line says
whether the real fell inside P80: that is the calibration check.

Backtest: `estimate.py --backtest --history H` trains on the oldest 70% and checks the newest 30%.
Exit 1 when less than 70% or more than 90% of the real values fall at or under P80: the history or
the classes drift, so look at the rows outside before trusting the next forecast.

## Small or empty history

| Rows in the class | What the script does | What the report says |
|---|---|---|
| 5 or more with the same risk | uses class and risk | nothing extra |
| fewer | falls back to the class, then the risk, then all rows | "thin reference: <fallback>" |
| none at all | a wide prior (P50 about 3 h, P90 about 8 h per item) | "no calibration base" |

## Checkpoint and stop

At half of the P50 of the critical path, compare done work with the plan. Deviation above
`estimates.deviation_stop` (default 30%): stop, write the cause (scope, flaky area, wait, size) and
re-run the estimate on what is left. Never widen the whole estimate by a flat percent.
