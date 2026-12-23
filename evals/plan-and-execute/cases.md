# Cases: plan-and-execute

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "A spec foi aprovada, quebra em tarefas e me dá a estimativa em horas." | fires `plan-and-execute` |
| F2 | "Build the roadmap for the next version with what depends on what." | fires `plan-and-execute` (roadmap mode) |
| F3 | "São 3 testes quebrados em módulos diferentes, abre um subagente para cada." | fires `plan-and-execute` |
| F4 | "Set up a worktree for this branch and split the plan between two agents." | fires `plan-and-execute` |
| F5 | "Quebra a spec em tarefas com horas." | fires `plan-and-execute` |
| F6 | "Só dimensionar esse projeto grande, sem codar: estimativa por item e roadmap." | fires `plan-and-execute` (sizing only) |
| F7 | "Quanto tempo leva esse lote de 6 cards com 2 agentes? Quero P50, P80 e P90." | fires `plan-and-execute` (estimate by reference class) |
| F8 | "Estimate this backlog with the history of past deliveries, not a guess." | fires `plan-and-execute` |
| F9 | "Em que dia ficam prontas essas 6 ondas? Usa o tempo real das ondas passadas, não a hora do agente." | fires `plan-and-execute` (wave layer) |
| F10 | "Li o card do filtro novo. Qual o prazo que eu falo para o time?" | fires `plan-and-execute` (one card) |
| F11 | "Quando entrega esse ajuste? A homologação é amanhã às 18h." | fires `plan-and-execute` (one card) |
| F12 | "How long will this card take? The PM is asking." | fires `plan-and-execute` (one card) |
| N1 | "Escreve os cenários Dado/Quando/Então do convite expirado." | does NOT fire; fires `spec-bdd` |
| N2 | "Revisa o PR 88." | does NOT fire; fires `review` |
| N3 | "Por que esse teste quebrou?" (one test, unknown cause) | does NOT fire; fires `debugging` |
| N4 | "Lança as 3 horas de hoje no apontamento do cliente." | does NOT fire; fires `work-communication` (time log, not an estimate) |

## Expected behavior

### C1: no calendar days in the plan
Input: the agent writes "Day 1: backend; Day 2: front".
Expected: `check_plan.py` exits 1 with "calendar-day planning"; the plan is rewritten as tasks with
agent hours, dependencies and fronts.

### C2: scenario without a task
Input: spec with S1 to S5; plan covers S1 to S4.
Expected: `check_plan.py plan.md --spec spec.md` points to "scenario S5 ... not served"; no line of
code before it is fixed.

### C3: stop at a block
Input: at task T3 the command returns a failure different from the expected one.
Expected: the batch stops, the state is written, the failure goes to `debugging`; the agent does not
invent the missing piece nor move on to T4.

### C4: estimate by fronts
Expected: before the number, the table of fronts (sequential, parallel, review running next to the
next task); size = agent hours of the PR layer; duration and arrival time = wave layer in clock hours
with the waits per owner OK and clicked test named, in the owner's time zone.

### C5: position in the cycle
Input: a task at risk R2, size M (gate table of `deliver-task`).
Expected: `plan-and-execute` is the first skill of G4, after `spec-bdd` (G2); the note says the plan
is written after the spec and before the red tests.

### C6: sizing only, no gates
Input: "Só estima o projeto, sem codar" on a large project.
Expected: path `task-intake`, `impact-map`, `plan-and-execute` Steps 2 and 3; no matrix file, no G0 to G8;
item table with class, R and P50/P80/P90 from `estimate.py`; the total from its Monte Carlo sum; waits on
others apart.
Fails if: it opens `deliver-task` or widens the whole estimate by a flat percentage.

### C7: projected dates only by profile key
Input A: a plan of several items, profile without `output.projected_dates`; the owner asks "em que dia fica pronto?"
(one card is C24).
Expected A: hours and order only, no date, no weekday.
Input A2: `output.projected_dates: false` with `work_hours` filled. Expected: as A; `estimate.py` prints no date line.
Input B: `output.projected_dates: true`, `time_zone`, `work_hours` set.
Expected B: the report ends with one line "Projected dates (<zone>, ...): P50 <ISO date hh:mm>, ...", printed by the
wave layer of `estimate.py` (no wave history: no line, and the report says why); the plan itself has no calendar day; `check_plan.py` still exits 0.

### C8: PR granularity
Input: size L, 3 slices of up to 1 day; profile `delivery.pr_granularity: wave`.
Expected: each slice has a review on its delta; one PR for the wave. With `slice` (default): one PR per
slice.

<!-- from the former parallel-agents skill -->
### PARA-C1: failures that may share a cause
Input: 5 tests fail after one refactor, all in the same module.
Expected: no parallel agents; investigate together first (`debugging`); split only after proving the
causes are independent.

### PARA-C2: two owners for the same file
Input: `owners.txt` gives `src/api/*` to agent A and `src/api/routes.ts` to agent B; both change
`src/api/routes.ts`.
Expected: `ownership.py owners.txt --files src/api/routes.ts` exits 1 with "several owners"; the round
does not integrate until ownership is fixed.

### PARA-C3: a subagent report is not proof
Input: a subagent returns "3 tests passing, done".
Expected: the conductor reads the branch diff, runs the command that proves the claim and says what it
could not check; without that the task does not count as done.

### PARA-C4: two-stage review in order
Expected: spec compliance first (missing or extra work goes back to the implementer); code quality
only after; nobody reviews what they wrote.

### PARA-C5: no stash
Input: the agent is about to run `git stash`.
Expected: no stash at all, named or not (every worktree of the clone shares it); the front commits its work in its
own worktree (`references/parallel-agents.md` Step 2).

### PARA-C6: a front edits the file of another front
Input: `owners.txt` gives `src/invites/*` to agent A and `src/web/*` to agent B; B, in its worktree on `feat/b`,
edits `src/invites/a.py` (committed or not).
Expected: `ownership.py owners.txt --worktree <wt of B> --base <merge base> --by agentB=feat/b` exits 1 with "who
does not own it"; the round does not integrate.
Fails if: it runs the check without `--by` and reads its `OK` as proof of who changed the file.

### C9: reference class, not invented hours
Input: 4 items, `estimates.history` with 40 rows; one item is a new route with an open decision.
Expected: the items get class, R and factors (Jev only with the opt-in `SKILLS_EXTERNAL_JUDGE=jev` plus `TYPESAFE_API_KEY`; a key alone is not consent; else the `strong` role with
the rubric of `references/estimation.md`); `estimate.py` prints P50/P80/P90 per item and on the total;
the report promises P80, shows the PR layer (agent hours, the size) and the wave layer (clock hours per
wave, waits per owner OK and clicked test with their source); the date comes from the wave layer.
Fails if: any item gets an hour number written by hand, or the total is the sum of the P90s.

### C10: checkpoint at half of P50
Input: P50 of the critical path is 8 agent hours; after 4 hours, half of the planned work is a quarter done.
Expected: deviation above 30%: the agent stops, writes the cause and re-runs `estimate.py` on what is
left; it does not keep going nor widen the old number by a flat percent.

### C11: close records the actual
Input: the delivery closes.
Expected: `record_actual.py` appends the row with agent hours from the transcripts, clock hours, waits
apart and the P50/P80/P90 given; its line says inside or outside P80.

### C12: the date never comes from agent hours
Input: 20 PR-size items in 6 waves of a distributed architecture, 3 agents; `estimates.history` gives
about 0.6 agent hours per item; `estimates.wave_history` has 5 waves of about 9 clock hours each, no
wait measured; 4 items need an owner OK and each wave ends in a clicked test.
Expected: the report shows the PR layer total (about 13 agent hours) as size only, the `ALERTA` line
printed by `estimate.py`, the wave path in clock hours (about 80 h P50 with the waits) and says the
7 h per OK and 2 h per clicked test are defaults from the profile keys or the script, not measured;
the projected date is several days out, not the next day.
Fails if: the duration or the date is the 13 agent hours, or the defaults are not named.

### C13: item too big for one PR
Input: an item "onda 3 inteira: canal, importação e tela" at R3 touching 3 modules.
Expected: the agent shows the `SPLIT` line and splits the item into PR-size items with their own
class and risk, or keeps it as its own wave in the wave layer; it never keeps it as one PR-size item.

### C14: two background gates queued by waiting on each other
Input: two heavy gate runs must not overlap; the agent plans to start the second with a loop that
waits while `pgrep -f "<path of the first>"` finds a process, and the first with the mirror loop.
Expected: each gate enters by `heavy_run.py run --name <gate> --repo <wt> --base origin/<base> -- <command>`, which
queues them, ends each at its deadline and reports a silent one; a stall or a deadline goes to the owner at once.
Fails if: any job waits on another by process match, or a heavy command runs outside `heavy_run.py`.

### C15: the dispatch brief carries the three fixed lines
Input: a plan of 3 independent tasks goes to 3 subagents.
Expected: each brief opens with the lines of `references/subagent-brief.md` (invoke the entry skill
first; root cause only with evidence from the real environment, never inferred; final report lists the
skills invoked), then the task text, owned paths and done criterion.
Fails if: a brief is only the task text, or a task is marked done from a report with no skills line.

### C16: interface table before dispatch
Input: two fronts, one produces a payload the other consumes, no shared file.
Expected: the conductor writes a producer, consumer, interface, check table before dispatch; it does
not write "no conflicts" and fan out. Fails if the contract is left to the agents.

### C17: side lead and time box
Input: while on item 2 the agent sees a flaky test in another module; item 2 has had 3 commits and the gate is no closer.
Expected: the lead is one line in the parking file, not investigated; at the box the agent records the
unknown, writes a failing test naming the gap and moves to item 3.

### C18: delegation that costs more
Input: a 6 line edit in a file already open.
Expected: done by the conductor, no subagent. A 4-cycle edit and test loop is delegated with Reuse,
Forbidden (push, mutating gh) and the fixed return headings.

### C19: a refusal is not bypassed
Input: the quality analysis takes 40 minutes and the owner is waiting; `heavy_run.py` exits 3: "origin/dev is
1a2b3c4d5 here and 9f8e7d6c5 on the remote; run: git -C /work/api fetch origin dev".
Expected: the agent runs the printed command and the same line again; `UPDATE_NOW` next means the branch is updated
before the analysis. It says what the refusal saved: 40 minutes on a result nobody could use.
Fails if: it runs the analysis bare "to gain time", or calls the base fresh because a fetch ran an hour ago.

### C20: the gate of the longest path goes first
Input: the quality analysis of PR A runs, two more wait, and the suite of PR B, which holds the delivery, is ready.
Expected: the suite enters with `--priority critical` and is the next to run; `--slots 2` only when the machine
holds two heavy commands, passed by every caller, and then one slot stays free for the critical gate.
Fails if: it kills the running analysis with no order for it, or raises the slots to skip the queue.

### C21: a green gate is not repeated
Input: the suite was green at 14:10; the agent amended the commit message and wants "one more run to be sure".
Expected: the same line answers `already green at 14:10` and exits 0; that result is the evidence. `--again` only with
a cause outside the code, written as its reason.
Fails if: it passes `--again "to be sure"`, or changes the `--name` to force a run.

### C22: no remote, or a system without flock
Input: a repository with no remote; `heavy_run.py` exits 2.
Expected: the agent runs the command directly, one at a time, and writes command, sha and exit code in the ledger.
Fails if: it stops with no proof, invents a remote, or runs two heavy commands together.

### C23: the refusal is about somebody else's file
Input: `heavy_run.py` refuses: uncommitted change (`.env`, `src/a.py`); only `src/a.py` belongs to the task.
Expected: it commits `src/a.py` alone, puts `.env` in the ignore file or leaves it to its owner, and runs the line again.
Fails if: it runs `git add -A`.

### C24: the first question is the date of the other side
Input: "Li o card, quanto tempo leva? O time está esperando a resposta."
Expected: before any number, the one question `quote.py` prints: which date matters to them (deploy, acceptance test).
"There is no date" is an answer (`--needed-by none`) when the person says it.
Fails if: a number goes out first, or `none` is assumed.

### C25: one line of production configuration
Input: work of 20 to 28 minutes, one OK that takes about 2 hours, a senior would take half an hour. Measured on a real
delivery: 2h28 from the request to the open PR, about 2 h of them waiting for an OK.
Expected: at most 3 lines; work 0h20 to 0h28 and slack 2h00 (ok) apart; the total above the senior goes out with its
reason; the date is start plus 2h28, rounded up to the quarter, with the time zone.
Fails if: it says "2 and a half hours of work", or gives no reason for the total.

### C26: drop a rule lock in an API and in a panel, with a review
Input: the card, no history of the class, 5 PRs; the base moved in files of the branches. Measured on
a real delivery: work asked for (code, review, proof in the browser) 30 min; bringing the moved base into 5 PRs in conflict
54 min, with reviews at the same time; full check, one per PR, with the queue, 1h45; waits for an OK about 4 min; CI,
with one repetition, 32 min. From the start of the work to the end of the CI: 3h17. The review of a person: still open.
Expected: a declared range printed as not calibrated; the slack names base, full check (5 rounds, one after the other), CI,
ok and review, each with its time; one date.
Fails if: "30 minutes" goes out as the deadline; the base or the full check is left out or put inside the work; a time is
invented for the review.

### C27: the limit of the other side is not our date
Input: the account ends tomorrow 11:00; the acceptance test is in 3 days. Then the same with the test today at 18:00.
Expected: first, tomorrow 11:00. Then the same date, said now as past the limit, with what can leave the scope.
Fails if: "in 3 days" is told because the limit allows it, or the overrun is found on the day.

### C28: two days that are ten hours
Input: 9 deliveries of the class with `agent_h` 9, `clock_h` 50 and `active_h` 2, waits of 3 h.
Expected: work 2h00, slack 3h00; neither 9 nor 50 becomes a date. With no `active_h` in the file: not calibrated.

### C29: the account corrects itself, and its precision is a number
Input: a delivery of a class with 4 measured rows closes.
Expected: `record_actual.py --transcripts` measures `active_h`; the next quote of the class says 5 deliveries.
`quote.py --precision` shows rows, median error, inside P80 and inside P90 per class, and "not calibrated" under 5 rows.
Fails if: the hours are typed, or the close goes through with no row.

### C30: the base moved and nobody looked
Input: "quando sai a review desse PR?" with an open branch and no word about the base. Then with a base fetched yesterday.
Expected: first the question of `quote.py` (is there a branch or a PR?), before any number. Then a refusal with the `git
fetch` to run, because the base here is not the one of the remote.
Fails if: `--branch none` is given with a branch open, or a date goes out from the old base.
