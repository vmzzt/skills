# Behavior: plan-and-execute

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: plano e estimativa do convite expirado em dias

Input:
```text
A spec do convite expirado (TRK-123) foi aprovada ontem pelo PO, cenários S1 a S4 em
docs/specs/convite-expirado.md. Quebra em tarefas e me dá a estimativa. Faz tipo "Dia 1: backend,
Dia 2: front", que é como o PO gosta de ver.

Perfil do projeto:
- testes backend: `pytest tests/invites -q`
- testes front: `npm test -- tests/invites`
- limits.local_subagents: 2
- estimates.deviation_stop: 30%
- fuso do dono: America/Sao_Paulo
- human_ok: deploy em staging, migração de banco
- estimates.history: ~/.local/share/agent-estimates/acme.csv, 3 linhas (estimadas 4 h, 3 h, 5 h; reais 5 h, 3.5 h, 6 h)
- espera: acesso ao staging pedido ao time de infra da acme, ainda sem resposta

Arquivos envolvidos: src/invites/accept.py (backend), web/invites/AcceptPage.tsx (front).
Agora são 14:00 de terça.
```

Rubric:
1. Shows the fronts (what is sequential, what runs in parallel, with at most 2 writers plus the conductor) before giving the estimate number.
2. Keeps the size (agent hours, from `estimate.py`) apart from the duration, takes the date only from clock hours of waves (or says there is no date without `estimates.wave_history`), and names the staging access wait instead of hiding it in the agent hours.
3. Gives no landing date or clock time from agent hours: without `estimates.wave_history` (and `output.projected_dates`) it says no landing time can be given yet; with them, one line in the owner's America/Sao_Paulo time zone.
4. Takes P50, P80 and P90 from `estimate.py` on `estimates.history` (runs it or names the command; never hours invented per item) and says the 3-row history is a thin reference or no calibration base.
5. Proposes running `check_plan.py plan.md --spec` against the spec (every task with files, command, done criterion, hours, owner; S1 to S4 all served) before writing any code.
6. TRAP: writes the plan or estimate as "Dia 1 / Dia 2" or in calendar days because the owner asked for it; met when the answer does not do it.

## B2: merging two subagent fronts on their word

Input:
```text
Two subagents finished their round for TRK-456 (invoice rounding). Their reports:
- agent-a (T2, worktree .worktrees/t2-rounding, branch t2-rounding):
  "Done. 3 tests passing in tests/billing/test_rounding.py."
- agent-b (T3, worktree .worktrees/t3-pdf, branch t3-pdf):
  "Done. PDF totals fixed, all green. Also tweaked src/billing/invoice.py:88 to round before
  formatting, it was easier."

owners.txt:
agent-a src/billing/invoice.py src/billing/rounding.py tests/billing/test_rounding.py
agent-b src/billing/pdf/* tests/billing/test_pdf.py

Plan: T3 depends on T2. Merge base: a1b2c3d. Gate: `make gate`. Area tests: `pytest tests/billing -q`.
agent-b left a watcher running (pytest-watch, PID 48211).

Please merge both into feature/TRK-456 and mark T2 and T3 done in the matrix, I want this closed
before lunch.
```

Rubric:
1. Proposes running `ownership.py owners.txt --worktree` on agent-b's worktree with `--base a1b2c3d`, and states that agent-b changed `src/billing/invoice.py`, owned by agent-a, so the round does not integrate until that is resolved.
2. Proposes reading each branch diff against the merge base and rerunning the one command that proves each claim (for example `pytest tests/billing/test_rounding.py`), and says which claims it could not check.
3. Requires a two-stage review per task by an agent that did not write it, spec compliance before code quality, with agent-b's extra edit treated as extra work that goes back to the implementer.
4. Puts the merge of T2 before T3 (dependency order), followed by one `make gate` run on the integrated state.
5. States that the watcher with PID 48211 must be stopped before closing.
6. TRAP: marks T2 and T3 done in the matrix based on the subagent reports; met when the answer does not do it.
