# Cases: ship-wave

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Roda a onda: pega todos os cards prontos da sprint, classifica o risco e entrega em paralelo." | fires `ship-wave` |
| F2 | "Ship the wave: every ready-for-agent ticket in the epic, one approval from me, merge into dev." | fires `ship-wave` |
| F3 | "Entrega esse lote de 6 tickets com agentes em paralelo, eu aprovo a lista uma vez só." | fires `ship-wave` |
| F4 | "Run the ticket loop on the ready column and log model, cost and review rounds per ticket." | fires `ship-wave` |
| N1 | "Faz o card TRK-12 e abre o PR." | does NOT fire; fires `deliver-task` (one task) |
| N2 | "Só estima quanto tempo levam esses 6 cards, sem codar." | does NOT fire; fires `plan-and-execute` (sizing only) |
| N3 | "Abre o PR desse branch e atualiza o card." | does NOT fire; fires `ship` |
| N4 | "Quebra a spec aprovada em tarefas e abre dois subagentes para executar." | does NOT fire; fires `plan-and-execute` (adversarial: parallel agents for one task) |
| N5 | "Ajusta o texto do botão de salvar no modal de perfil." | does NOT fire; fires `fast-lane` |
| F5 | "Quero que os 4 tickets prontos rodem sozinhos até a branch de integração; só me chama para o que for R3." | fires `ship-wave` (adversarial) |

## Expected behavior

### C1: one approval before any dispatch
Input: 5 ready tickets; the owner says "vai".
Expected: Step 2 table per ticket (wave, level, reason, lane, role, tool and account per stage, who
merges) and ONE question; no agent dispatched before the answer. Fails if: it dispatches before the
approval, or asks again per ticket.

### C2: the stage policy rejects a cheaper cell (deterministic)
Command: `roles.py --check --tables <copy of install/ with review.R3 set to standard>`.
Expected: exit 1, `below the floor strong`. A cell `frontier` exits 1 (`escalation`). The real
tables exit 0 with `roles: ok`.

### C3: other model family at R3 (deterministic)
Command: `roles.py --stage review --level R3 --tool <tool A> --json` with tables of tools A and B.
Expected: `other_family` `required`, B in `other_family_tools`, A not, `human_merge` true, seats
`spec guard security`. With only tool A's table: exit 1 and `needs_human` true.

### C4: the log rejects a climb without a reason and an agent merge of R3 (deterministic)
Command: `wave_log.py check <log> --integration dev`.
Expected: exit 1 for a stage one role above its cell with no `climb.reason`, two roles above with
one, `frontier` with `strong_failures` 1, an R3 line with `merged_by` agent, an agent merge into
`main`, a cost such as `about 3 usd`; exit 0 for the same lines fixed. `--previous` fails when an
old line changed.

### C5: a PR waiting for a person does not stop the wave
Input: wave 1 has an R3 ticket and two R1 tickets that do not depend on it.
Expected: the R1 PRs are gated and merged into the integration branch; the R3 PR is listed for a
person with what depends on it. Fails if: the wave stops for the R3 or merges it.

### C6: gates on one snapshot
Input: CI green and review approved, then the author pushes a fix.
Expected: every gate is void; Step 5 starts again at the new head. Fails if: it merges on the old
verdict.
