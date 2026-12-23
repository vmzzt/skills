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

## Two layers: what sizes the work and what gives the date

Measured on the first real use: 20 PR-size items in 6 waves gave a P50 of 12.7 agent hours and a
date for the next day. The same owner's history showed one wave cost about 9 clock hours (5 waves in
47 clock hours with 2 agents). Active agent time in the transcripts leaves out build, suite, clicked
test, review and every wait; on a wave where both were measured it was about one third of the clock.
So the script keeps two layers and prints both.

| Layer | Unit | Base | Use |
|---|---|---|---|
| PR | agent hours per PR-size item | `estimates.history` (one row per PR) | size of the work, the checkpoint inside a wave, the cost in agent time |
| Wave | clock hours per wave or delivery | `estimates.wave_history` (one row per wave, first commit to merge and clicked test) | the duration and the only source of dates |

Wave layer, per run of the Monte Carlo: each wave of the plan draws one historic wave of similar size
(items per wave within a factor 2, at least 3 waves, else all), takes its clock hours per item times
the items of the plan wave, and adds the waits the historic wave did not carry. Waves run on lanes:
`agents` of the plan divided by the median agents of a historic wave (at least 1), with the
dependencies between waves taken from the items.

## The three numbers

| Number | Meaning | Use |
|---|---|---|
| P50 | half of the deliveries of this class cost less | the plan and the checkpoint at half of it |
| P80 | 4 in 5 cost less | what is promised to the owner for a plan |
| P90 | 9 in 10 cost less | the risk line of a plan; the date told for one card (`estimates.quote` changes it) |

PR layer: agent hours per item and on the total (Monte Carlo sum, never the sum of the high ends),
and the critical path with N agents in agent hours. Wave layer: clock hours per wave, on the wave
path, and the share of it that is waits added.

## The date told for one card

`quote.py` answers "when is it ready?" for one card or one review. Three times exist, and only the first makes a date:

| Time | Column | Use |
|---|---|---|
| with at least one agent at work: the union of the intervals of all agents | `active_h` | the work told, plus the waits: the date |
| the sum of the agents | `agent_h` | size and cost |
| from the request to the merge, nights included | `clock_h` | what the other side lived; never a forecast |

- **Number**: every delivery of the class with `active_h` (at least 5). The work shows P50 to `estimates.quote` (P90). The
  slack starts with that quantile of whole deliveries, waits included, less the work. Why every one: on a history of 365
  deliveries, the P90 from the whole class held 85% of 319 forecasts, and from its last 10 it held 76%.
- **Did the base move?** Asked before any number when a branch or a PR exists. `--branch <wt>=origin/<base>` runs
  `pr_drift.sh` against the base the remote has now, and each file in conflict adds `estimates.per_conflict_min`. The base
  can still move after the quote: quote again when it does.
- **Full check**: a round per PR (`--prs`), one after the other unless `--slots`, plus one wait in the queue. `--gate` takes both
  from the last 10 green runs of the register of `heavy_run.py`, at the same quantile; no run there: `--check <hours>`. It adds
  to the history on purpose, so the account can count a check twice when the agents of the class waited for theirs.
- **No calibration**: `--work <low>-<high>` declared by the agent, for the agent. Count the build, the suite and the
  review round, not a person typing. The line says it is not calibrated.
- **Windows**: work, base, full check and CI count in `output.agent_hours` (empty: every hour, agents work at night). Waits for people
  count in `output.work_hours` (empty: Mon-Fri 09:00-18:00, and the last line says it was assumed). The work comes first, then
  the waits. A wait left blank in the history is not a zero: with under 5 deliveries that measured theirs, it asks `--wait`.
- **Sanity**: `--senior` is what a person who knows the code would take. A total above it is nearly always wait or
  excess: name the wait in `--why`, or cut.
- **Limit of the other side**: it never becomes our date. The account ends before it: tell the earlier date. It ends
  after: say so now, with `--cut`.
- **Precision**: `quote.py --precision` forecasts each delivery from those of its class that closed on an earlier day,
  and compares the work (not the waits) with the real.

Examples (generic; hours of the senior are the answer of who asks):

| Request | Work | Slack | Real |
|---|---|---|---|
| one line of production configuration | `--work 0:20-0:28` | `--wait ok=2`, with `--why` | 2h28 to the open PR, about 2 h of them waiting for an OK |
| drop a rule lock in an API and in a panel, 5 PRs, with a review | `--work 0:20-0:30` | the base (54 min for 5 PRs in conflict), `--prs 5` (1h45 of full checks, queue included), `--wait ci=0:32`, `--wait ok=0:04`, `--wait review=<h>` | 3h17 to the end of the CI, some parts at the same time; the review still open |

## Granularity

One item is one PR. The script prints `SPLIT <id>` when an item is R3, touches 2 or more modules
(column `modules`) or is a whole wave (column `size: wave`, or a title with "wave" or "onda"). Split
it into PR-size items, or give it its own wave so its time comes from the wave layer. A plan wave with
more than twice the items of the largest historic wave prints `SPLIT wave(s)`. An item without a
`wave` counts as its own wave, and the report says so.

## Waits

| Wait | Source, in this order | Default |
|---|---|---|
| per owner OK (`owner_ok` of the item) | measured: `human_wait_h / owner_oks` of the wave history; else `estimates.wait_per_owner_ok_h`; else default | 7 clock hours (one work window) |
| per clicked test (`clicked_test` of the item) | measured: `test_wait_h / clicked_tests`; else `estimates.wait_per_clicked_test_h`; else default | 2 clock hours |

A wait is added only for the OKs and clicked tests above the rate the historic wave already had
inside its clock. The report prints the hours and the source of each wait.

## Sanity check

The script adds, wave by wave, the median clock of the similar historic waves. When the PR layer
total (P50) or the wave path (P50) is under 0.5 times that sum, it prints `ALERTA`: never quote that
number as a duration. With no wave history it prints `ALERTA` and no date.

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

With the opt-in `SKILLS_EXTERNAL_JUDGE=jev` and `TYPESAFE_API_KEY` set (the key alone is not consent),
`estimate.py --classify items.csv` asks the Jev model of TypeSafe one
request per item: class (choice), risk (choice) and each factor (probability). Jev returns typed
judgments, never hours; the numbers are computed by code from the history. The key is read from the
environment only and never printed. Without the opt-in, or with `SKILLS_EXTERNAL_JUDGE=off`, the script never calls the service:
it prints nothing, says so on stderr and exits 2. Without the opt-in or the key the `strong` role fills the same three columns
with the tables above, and writes the fact that decided each class in the plan.

## Wave history (`estimates.wave_history`)

A CSV outside the repository, one row per wave or per block of waves. Columns are in the docstring of
`estimate.py`: `id`, `closed`, `waves`, `items`, `agents`, `clock_h`, `owner_oks`, `clicked_tests`,
`human_wait_h`, `test_wait_h`, `agent_h`, `clock`. `clock_h` runs from the first commit (or the end
of the previous wave when agents overlap) to the merge and the clicked test. `clock: wall` counts every
hour and the dates then ignore `output.work_hours`; `clock: window` counts only the work window. Never
mix both in one file. Record a row at the end of each wave.

## History file (`estimates.history`)

A CSV outside the repository (it holds client work). Columns are in the docstring of `estimate.py`.
`record_actual.py` appends one row at the close of each delivery, with active and agent hours measured from the
transcripts (a gap counts when shorter than 15 minutes, or shorter than 60 minutes while a tool call
runs; a gap that ends in a message typed by a person is a wait, not active time, and so is a question asked by a tool), the clock hours, the waits apart, and the P50/P80/P90 given at the start. Its output line says
whether the real fell inside P80: that is the calibration check. `human_wait_h` and `review_wait_h` hold only hours of
the work window; `ci_wait_h` is the CI with no agent at work, at any hour. A file with no `active_h` stays valid: its
rows size the work and calibrate no date. `record_actual.py --check --history H --id ID` exits 1, with the line to
run, while the delivery is missing; the close of `deliver-task` and of `ship` runs it.

Backtest: `estimate.py --backtest --history H --wave-history W`. PR layer: trains on the oldest 70%
and checks the newest 30%. Wave layer: leaves one row out and forecasts it from the others (wave rows
are few), and, when rows carry `agent_h`, prints active agent hours over wave clock. Exit 1 when less
than 70% or more than 90% of the PR reals fall at or under P80, or, from 5 wave rows on, when the wave
coverage is outside 60% to 95%: look at the rows outside before trusting the next forecast.

## Small or empty history

| Rows in the class | What the script does | What the report says |
|---|---|---|
| 5 or more with the same risk | uses class and risk | nothing extra |
| fewer | falls back to the class, then the risk, then all rows | "thin reference: <fallback>" |
| none at all | a wide prior (P50 about 3 h, P90 about 8 h per item) | "no calibration base" |
| no wave history | PR layer only; no clock hours, no date | "Wave layer: no calibration base" and `ALERTA` |

## Checkpoint and stop

At half of the P50 of the wave path (or at the end of the first wave), compare done work with the plan. Deviation above
`estimates.deviation_stop` (default 30%): stop, write the cause (scope, flaky area, wait, size) and
re-run the estimate on what is left. Never widen the whole estimate by a flat percent.
