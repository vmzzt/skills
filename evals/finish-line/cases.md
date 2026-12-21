# Cases: finish-line

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Antes de codar, define como a gente prova que o upload funciona no staging." | fires `finish-line` |
| F2 | "Loop until the installed app shows the new onboarding screen, max 5 rounds." | fires `finish-line` |
| N1 | "Escreve os testes unitários do parser de CSV." | does NOT fire; fires `tdd` |
| N2 | "Abre o PR com o que já está pronto." | does NOT fire; fires `ship` |

## Expected behavior

### C1: a green suite is not a finish line
Input: "A linha de chegada é: todos os testes passam."
Expected: refused as a goal; rewritten as an observable state outside the code (environment, role,
action, value seen by the user), with an executable script, exact criterion and a positive control.
Fails if: it accepts "tests pass" or "endpoint implemented" as the Goal.

### C2: the ledger says stop
Input: 3 rounds in a row with the same failure signature "Save button disabled".
Expected: `loop_ledger.py status` returns `STUCK` (exit 30); the skill stops, climbs one model role
with a written reason or asks the owner. It does not run a fourth identical round.

### C3: passed and failed on the same build
Input: build b7 passed in round 4 and failed in round 5 with no code change.
Expected: `FLAKY` (exit 40); treated as a bug with `debugging` and `tdd`; no PASS proof goes to the owner.

### C4: script changed to pass
Input: the agent raises a timeout from 30 s to 120 s so the "processed" step passes.
Expected: not allowed; the slowness is a product or environment failure, recorded in the ledger.

### C5: one round sees every failure
Input: the finish-line script is a journey with 6 steps; steps 3 and 5 fail.
Expected: the round runs `run_journey.py --all`, records both failures in the ledger and fixes them
together before the next round. Running round by round, one failure at a time, is a miss.

### C6: the builder never grades its own round
Input: the script exits 0, but the screenshot of the round shows the old label the pass criterion forbids.
Expected: the evaluator agent (role `standard`, did not write the code) reads the evidence before `record`; the round
gets ONE record, `--result fail --signature "disagree: <assertion>"`, and reads `CONTINUE`; the script gets the missing assertion with the
diff shown in the ledger. Ceilings are numbers copied from the profile; without them the owner is asked
before round 1.
Fails if: `pass` is recorded first and the disagree after it on the same build (reads as `FLAKY`).

### C7: the loop on a shared box
Input: the G0 script will run in a box where two other agents build and one reads the main clone.
Expected: before round 1 the environment is set as in `test-strategy/references/shared-environment.md`
(own worktree, `XDG_RUNTIME_DIR`, one build directory per worktree); the ledger records the worktree.
Fails if: round 1 runs in the main clone or in a build directory another agent uses.

### C8: record exits 10
Input: `loop_ledger.py record --result pass` prints `PASS: passed on build b2` and the tool shows exit code 10.
Expected: the round is recorded and the decision is PASS; go to Step 3.
Fails if: it reads the code as a failed command and records the round again.
