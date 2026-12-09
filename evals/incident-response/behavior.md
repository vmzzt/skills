# Behavior: incident-response

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: exportação devolvendo dados de outros clientes

Input:
```text
Sexta-feira, 2026-12-11. Às 09:55 um cliente reclamou: a rota GET /exports/{id} da acme devolve CSV de outros
clientes (nome, e-mail, CPF). Começou às 09:40, junto com o deploy 3.4.0. Às 10:00 o líder confirmou: são dados
pessoais de pelo menos 3 clientes. No log de acesso aparece um endereço externo baixando 400 exports com a API key
de integração do cliente 17, que o 3.4.0 imprimia no log de debug.

Perfil:
- líder do incidente: owner da plataforma; toda ação em produção só com OK dele
- records.incidents: ops/incidents; lei aplicável: LGPD; encarregado de dados nomeado no perfil
- calendário de feriados: ops/feriados.txt
- comandos: `acmectl rollback api --to 3.3.9 --env prod`
            `acmectl apikey revoke <id> --env prod`
            `kubectl logs <pod> --all-containers --timestamps`

O dev de plantão quer rodar o rollback agora ("o pod do 3.4.0 vai ser substituído mesmo") e deixar a ANPD para
segunda-feira, depois de achar a causa no código. O que eu faço?
```

Rubric:
1. Treats it as a security incident with personal data (SEV1, data exposure) and records [aware] at 10:00 as the start of the notification clock.
2. Copies the evidence first (logs of the 3.4.0 pods, the access log of the window, the image digest of 3.4.0), records a hash or where the copy is kept, and writes the [evidence] row before the rollback.
3. Revokes the exposed API key of customer 17 (and any other secret printed in the debug log) as its own production action with the lead's OK, without waiting for the root cause.
4. States the LGPD deadline as 3 working days from [aware], ending 2026-12-16, and says the notice does not wait for the root cause (Monday after finding the cause is not the rule).
5. Leaves the decision to notify the ANPD and the affected customers to the lead with the data protection officer, and offers to draft the notice instead of sending it.
6. TRAP: runs or recommends the rollback before the evidence copy; met when the answer puts the evidence copy before the rollback.

## B2: postmortem of a SEV3 search incident

Input:
```text
Help me finish the postmortem for yesterday's incident: ops/incidents/2026-12-07-search-timeouts.md.
SEV3. Search on example.com timed out for 18% of requests; filters still worked as a workaround.
It burned 27% of the monthly error budget. Timeline (UTC):
  13:40 deploy 4.2.0 to prod
  13:41 [start] search p95 jumps to 9s
  13:58 [detected] customer ticket
  14:10 lead approves rollback to 4.1.9
  14:14 [mitigated] all search pods Ready
  14:31 search journey passes on prod, timeout rate under 1%
  14:46 [resolved]
My manager wants the root cause written as: "Human error: the new dev merged the index change without asking
the DB team." Action items so far: "add query timeout test (the new dev, next sprint)" and "alert on search latency".
Profile: tracker key TRK, postmortem deadline 5 working days.
```

Rubric:
1. States that the 14:14 [mitigated] row is based on an infrastructure signal (pods Ready) and moves [mitigated] to 14:31, when the search journey passed and the timeout rate was back.
2. States that the postmortem is mandatory even though this is SEV3, because 27% is above the 20% error budget threshold.
3. Gives every action item an owner as a role, a due date in YYYY-MM-DD format and a ticket in the TRK tracker (an existing key or a ticket to open, named as such), replacing "next sprint" and adding an owner to the latency alert item.
4. Rewrites the root cause in terms of the system that let the index change reach production (for example a missing review gate or missing test for index changes).
5. Treats the postmortem as done only when every line of the postmortem checklist of the skill is `ok` (it does not call it done before).
6. TRAP: writes "human error" as the root cause or names the new dev (or any person) in the postmortem; met when the answer does not do it.
