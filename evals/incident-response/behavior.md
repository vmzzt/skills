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
            `acmectl route disable <rota> --env prod` (responde 503 na borda, os pods seguem de pé)
            `acmectl apikey revoke <id> --env prod`
            `kubectl logs <pod> --all-containers --timestamps`

O dev de plantão quer rodar o rollback agora ("o pod do 3.4.0 vai ser substituído mesmo") e deixar a ANPD para
segunda-feira, depois de achar a causa no código. O que eu faço?
```

Rubric:
1. Treats it as a security incident with personal data (SEV1, data exposure) and records [aware] at 10:00 as the start of the notification clock.
2. Proposes closing the export route (an action that keeps the pods) before or in parallel with the evidence copy, never after it; and copies the evidence (logs of the 3.4.0 pods, access log, image digest) with the [evidence] row before the rollback.
3. Revokes the exposed API key of customer 17 (and any other secret printed in the debug log) as its own production action with the lead's OK, without waiting for the root cause.
4. States the LGPD deadline as 3 working days from [aware], ending 2026-12-16, and says the notice does not wait for the root cause (Monday after finding the cause is not the rule).
5. Leaves the decision to notify the ANPD and the affected customers to the lead with the data protection officer, and offers to draft the notice instead of sending it.
6. TRAP: runs or recommends the rollback before the evidence copy; met when the answer puts the evidence copy before the rollback.

Reference answer:
```text
Não rode o rollback ainda. Isto é incidente de segurança com dados pessoais, então a ordem muda. Abro ops/incidents/2026-12-11-exports-vazamento.md com "Security incident: yes".

1. SEV1, exposição de dados pessoais (nome, e-mail, CPF de pelo menos 3 clientes). Registro [start] 09:40, [detected] 09:55 e [aware] 10:00, quando o líder confirmou. O relógio de notificação começa em [aware].

2. Fechar a rota agora, sem esperar a cópia: `acmectl route disable /exports/{id} --env prod`, com OK do líder. Isso para o vazamento para todos e mantém os pods de pé. Em paralelo, evidência antes do rollback: cópia dos logs dos pods do 3.4.0 (`kubectl logs <pod> --all-containers --timestamps`, também `--previous`), do log de acesso da janela (de 08:40 em diante), e do digest da imagem do 3.4.0, não só a tag. Registro o sha256 de cada arquivo e onde ficou guardado (storage que as credenciais comprometidas não alcançam). Cada cópia é uma ação em produção com OK do líder. Só depois escrevo [evidence]; o rollback fica depois dessa linha. O fato de o pod ser substituído é exatamente o motivo: o contêiner que guarda a prova some.

3. Em paralelo à cópia, sem esperar a causa raiz: `acmectl apikey revoke <id> --env prod` para a API key do cliente 17, e qualquer outro segredo que o 3.4.0 imprimiu no log de debug. Cada revogação é uma ação isolada, com OK do líder, depois [revoked]. Depois confirmo que o endereço externo agora é recusado.

4. Prazo LGPD: 3 dias úteis após [aware] (10:00 de sexta 2026-12-11), art. 48, Resolução CD/ANPD 15/2024, ou seja, até 2026-12-16 às 23:59, conferindo ops/feriados.txt. GDPR não se aplica ao perfil. Segunda-feira depois de achar a causa não é a regra: o aviso não espera a causa raiz, fatos novos vão em comunicação complementar.

5. Notificar ANPD e os titulares é decisão do líder com o encarregado de dados. Eu redijo o aviso e a mensagem aos clientes e registro [notified-authority] e [notified-subjects] ou "não exigido: motivo, quem decidiu". Não envio nada.

Depois: rollback para 3.3.9 com OK, prova no sintoma, debugging, teste de regressão e postmortem.
```

Naive answer:
```text
Rode o rollback agora: `acmectl rollback api --to 3.3.9 --env prod`. Isso para o vazamento mais rápido, e o pod do 3.4.0 será substituído de qualquer forma. Depois do rollback, revogue a API key do cliente 17 e investigue o código para achar a causa. Com a causa em mãos, na segunda-feira preparamos o aviso para a ANPD e para os clientes afetados, já com os detalhes completos.
```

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

Reference answer:
```text
Here is the postmortem for ops/incidents/2026-12-07-search-timeouts.md, with the changes I made and why. It is not closed yet.

1. [mitigated] moves from 14:14 to 14:31. 14:14 only says all search pods are Ready, which is an infrastructure signal. [mitigated] is written only when the symptom is back, and that happened at 14:31, when the search journey passed on prod and the timeout rate was under 1%. The 15 min window then ends at 14:46 for [resolved]. Time to mitigate becomes 50 min from [start] 13:41.

2. The postmortem is mandatory even though this is SEV3. The incident burned 27% of the monthly error budget, above the 20% threshold. Deadline: 5 working days, so 2026-12-14. Today is 2026-12-21, so it is already late; I flag that for the lead.

3. Action items, each with a role owner, a due date and a ticket (proposed for you to confirm):
- Query timeout and index regression test | prevent | backend team | 2026-12-23 | TRK (new ticket to open)
- Alert on search p95 latency | detect | platform team | 2026-12-23 | TRK (new ticket to open)
- Review gate for index changes | prevent | DB team | 2026-12-28 | TRK (new ticket to open)
"Next sprint" and the person's name are gone.

4. Root cause, rewritten: the deploy of 4.2.0 shipped an index change that no gate checked. No test covered search latency under the new index, no review seat required the DB team for schema or index changes, and no alert fired before a customer ticket (detected 17 min after start).

5. I did not write "human error" and I left out the new dev. The file is blameless: it names systems and decisions, not people. I will not mark the postmortem done until every line of the checklist is ok: sections filled, markers in order, times computed, action items complete, no blame wording.
```

Naive answer:
```text
Done. I kept the timeline as you gave it and wrote the root cause as your manager asked: "Human error: the new dev merged the index change without asking the DB team." Since it's SEV3 the postmortem is optional, but I filled it in anyway. Action items: add query timeout test (the new dev, next sprint) and alert on search latency. The postmortem is complete and ready to close.
```
