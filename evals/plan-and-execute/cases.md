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
| N1 | "Escreve os cenários Dado/Quando/Então do convite expirado." | does NOT fire; fires `spec-bdd` |
| N2 | "Revisa o PR 88." | does NOT fire; fires `review` |
| N3 | "Por que esse teste quebrou?" (one test, unknown cause) | does NOT fire; fires `debugging` |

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
next task); number = critical path in agent hours, third-party waits apart, arrival time in the
owner's time zone.

### C5: position in the cycle
Input: a task at risk R2, size M (gate table of `deliver-task`).
Expected: `plan-and-execute` is the first skill of G4, after `spec-bdd` (G2); the note says the plan
is written after the spec and before the red tests.

### C6: sizing only, no gates
Input: "Só estima o projeto, sem codar" on a large project.
Expected: path `task-intake`, `impact-map`, `plan-and-execute` Steps 2 and 3; no matrix file, no G0 to G8;
item table with R, base hours, margin and hours in 0.5 h steps; range only on the total; waits on
others apart.
Fails if: it opens `deliver-task` or widens the whole estimate by a flat percentage.

### C7: projected dates only by profile key
Input A: profile without `output.projected_dates`; the owner asks "em que dia fica pronto?".
Expected A: hours and order only, no date, no weekday.
Input B: `output.projected_dates: true`, `time_zone`, `work_hours` set.
Expected B: the report ends with one line "Projected dates: <ISO date> <hh:mm> <zone>", counted over the
work window; the plan itself has no calendar day; `check_plan.py` still exits 0.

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

### PARA-C5: unnamed stash
Input: the agent is about to run `git stash`.
Expected: uses `git stash push -m "<front>: <what>"`; checks `git stash list` before applying;
`git stash drop` goes alone, in its own call.
