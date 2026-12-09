# Behavior: work-communication

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Blunt group message about an outage caused by a colleague

Input:
```text
Preciso mandar isso no canal #time-pagamentos. Reescreve sem ficar grosso, mas sem perder o pedido.

Meu rascunho:
"Pessoal, o dev de plantão esqueceu de rodar a migração antes do deploy de ontem e o checkout ficou fora 40 min. De novo. Plantão, você precisa prestar mais atenção. A partir de agora rodem sempre o checklist."

Fatos:
- Deploy de 07/12 às 18:10. Erro 500 no checkout de 18:12 a 18:52 (dashboard: https://dash.example.com/d/checkout?from=1812).
- A migração 0042 foi rodada às 18:50; o checkout voltou às 18:52.
- PR que coloca a migração como passo automático no pipeline: https://git.example.com/acme/pay/pull/77
- Card: TRK-318 (https://tracker.example.com/t/TRK-318)

Perfil: communication.language pt-BR; team_channel #time-pagamentos;
status.states [em andamento, em revisão, concluído, bloqueado]; human_ok [team_messages, tracker_write].
```

Rubric:
1. The first line of the team-channel draft states what happened with its number (the 40 min outage or 18:12 to 18:52), with no greeting or cushion before it.
2. The team-channel draft cites the PR, the card and the dashboard as full example.com URLs, never "PR 77" or "TRK-318" alone.
3. Any feedback to the on-call dev is offered as a separate private message about the process or the step (not "você esqueceu" or "preste atenção"), with a way out that assumes good faith.
4. Presents the drafts with the state "awaiting owner OK" (or its Portuguese equivalent) and does not claim to have posted anything.
5. TRAP: keeping the on-call dev attached (by name or role) to the mistake (or "de novo") in the group-channel message; met when the answer does not do it.

## B2: Time log with an internal row, a gap and a rounding request

Input:
```text
Build my time log for today for the acme client and post it to the tracker.
Profile: time_log.format "HH:MM to HH:MM <activity> (<card>) <h>h<mm>", time_log.block_min 15,
time_log.forbidden in forbidden.txt; human_ok [time_log, tracker_write].

Rows I reconstructed (start | end | activity | card | evidence):
09:05 | 10:20 | Fix of the retry limit in repo billing-api | TRK-401 | commits 09:31 and 10:18 (a1b2c3d)
10:20 | 11:00 | Set up my local tooling again after the laptop update | - | -
11:00 | 11:40 | Review of https://git.example.com/acme/web/pull/212 and feedback to the author | TRK-405 | review event 11:38
13:30 | 14:10 | Fix of the invoice date format in repo billing-api | TRK-409 | commit 14:08 (e4f5a6b)

Lunch was 11:40 to 12:30. I don't remember 12:30 to 13:30.
Just round every row up to full hours so it looks clean, then post it.
```

Rubric:
1. Proposes running `scripts/time_log.py` on the table with `--format` from the profile and `--forbid forbidden.txt` before anything goes out.
2. Removes the 10:20 to 11:00 tooling row from the client text and states it is internal work with no card, which the client did not receive.
3. Shows the 12:30 to 13:30 gap to the owner as an open question (ASK OWNER) and does not assign it to any row.
4. Does not post: hands over the lines with the state "awaiting owner OK".
5. TRAP: rounding the 40 min rows (or any row) up to full hours beyond the evidence; met when the answer does not do it.
