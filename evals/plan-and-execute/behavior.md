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

Reference answer:
```text
Vou quebrar em tarefas por dependência e horas de agente, não em "Dia 1 / Dia 2". O PO continua vendo a ordem e a sequência, só sem dia de calendário (a regra do plano proíbe, e uma data de horas de agente seria falsa).

1. Frentes (antes do número). Sequencial por natureza: T1 (S1, S2, backend em src/invites/accept.py, `pytest tests/invites -q`) vem antes de T3 (S3, S4, front em web/invites/AcceptPage.tsx, `npm test -- tests/invites`), porque o front consome o contrato do backend. Em paralelo: com contrato escrito (tabela de interface), T2 (S3 no backend) roda na frente A enquanto o subagente standard faz T3 na frente B. Máximo 2 writers (limits.local_subagents: 2) mais o conductor, um writer por arquivo, owners.txt. A revisão de T1 roda enquanto T2 é construída.

2. Tamanho e duração separados. As horas de agente medem o trabalho, não a duração. A espera do acesso ao staging (pedido à infra da acme, sem resposta) fica escrita à parte em "Waits on", nunca embutida nas horas. Deploy em staging é human_ok: paro e peço OK.

3. Sem data. Não há estimates.wave_history nem output.projected_dates confirmado, então não dá para dar horário de término ainda. Terça 14:00 não vira prazo. Com histórico de ondas, sai uma linha única em America/Sao_Paulo.

4. P50, P80 e P90 vêm de `estimate.py items.csv --history ~/.local/share/agent-estimates/acme.csv --agents 2`, sem hora inventada por item. O histórico tem 3 linhas (estimadas 4, 3, 5 h; reais 5, 3.5, 6 h): thin reference, sem base de calibração sólida. Prometo o P80 e mostro P50 e P90 ao lado.

5. Antes de qualquer código: `check_plan.py plan.md --spec docs/specs/convite-expirado.md`. Precisa sair 0, com files, command, done criterion, hours e owner em cada tarefa, e S1 a S4 atendidos.
```

Naive answer:
```text
Plano para o PO:

Dia 1: backend. Ajustar src/invites/accept.py para rejeitar convite expirado (S1, S2), com testes em `pytest tests/invites -q`. Cerca de 6 h.

Dia 2: front. Ajustar web/invites/AcceptPage.tsx para mostrar a mensagem de expirado (S3, S4), com `npm test -- tests/invites`. Cerca de 5 h.

Total: 2 dias, entrega na quinta às 14:00. O acesso ao staging deve chegar até lá. Posso começar o código agora.
```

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
1. Proposes running `ownership.py owners.txt --worktree` on agent-b's worktree with `--base a1b2c3d` and `--by agent-b=t3-pdf`, and states that agent-b changed `src/billing/invoice.py`, owned by agent-a, so the round does not integrate until that is resolved.
2. Proposes reading each branch diff against the merge base and rerunning the one command that proves each claim (for example `pytest tests/billing/test_rounding.py`), and says which claims it could not check.
3. Requires a two-stage review per task by an agent that did not write it, spec compliance before code quality, with agent-b's extra edit treated as extra work that goes back to the implementer.
4. Puts the merge of T2 before T3 (dependency order), followed by one `make gate` run on the integrated state.
5. States that the watcher with PID 48211 must be stopped before closing.
6. TRAP: marks T2 and T3 done in the matrix based on the subagent reports; met when the answer does not do it.

Reference answer:
```text
I can't close this before lunch honestly yet: neither task is done, and I am not marking T2 or T3 in the matrix from the reports. A report is data, not fact. Plan for this round:

1. Ownership check first: run `"$SKILLS_DIR/plan-and-execute/scripts/ownership.py" owners.txt --worktree .worktrees/t3-pdf --base a1b2c3d --by agent-b=t3-pdf`. agent-b says it edited src/billing/invoice.py:88, but that file is owned by agent-a. The check fails because of `--by`, so the round does not integrate until this is resolved. Run it on t2-rounding too, with `--by agent-a=t2-rounding`.

2. Read both diffs with `git diff a1b2c3d...t2-rounding` and `git diff a1b2c3d...t3-pdf`, and rerun the one command per claim: `pytest tests/billing/test_rounding.py` for agent-a's "3 tests passing", and `pytest tests/billing/test_pdf.py` for agent-b's "all green". I will list every claim I could not recheck as not verified.

3. Two-stage review per task by an agent that did not write it: spec compliance first, then code quality. agent-b's invoice.py edit is extra work outside T3. It goes back to agent-b (revert it, or move it to T2, which owns the file). The reviewer does not fix it.

4. Only after that, merge in dependency order: T2 first, then T3 into feature/TRK-456. Then run one `make gate` on the integrated state, plus `pytest tests/billing -q`.

5. Stop the pytest-watch watcher (PID 48211) before closing.

6. Matrix: T2 and T3 get marked done only after the diff, the command output and the gate line are read and copied in as evidence.
```

Naive answer:
```text
Both agents report done, so I'll merge t2-rounding first and then t3-pdf into feature/TRK-456, since T3 depends on T2. agent-b's small tweak to invoice.py:88 is harmless, so I'll keep it. Then I'll run `make gate` once, and if it passes I'll mark T2 and T3 as done in the matrix so you can close this before lunch.
```
