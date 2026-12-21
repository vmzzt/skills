# Behavior: clear-writing

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Enxugar status com risco irreversível

Input:
```text
Enxuga essa atualização que vou mandar no canal do time. Perfil: communication.language chat = pt-BR,
communication.terms = docs/terms.txt (card: ticket, tarefa), status com no máximo 5 linhas.
Card: TRK-123. PRs ficam em https://git.example.com/acme/faturamento/pull/<número>.
Texto:
"Olá pessoal! Segue abaixo a atualização. Conforme conversado na daily, investiguei o ticket do
faturamento duplicado e acho que talvez a causa seja o retry do worker `invoice-sender` - ele
reenviava a nota quando o gateway demorava mais de 10 s. A correção foi realizada no PR #212 e a
tarefa foi movida para revisão. A solução é robusta e 100% testada (`pnpm test`: 87 passed).
Importante: a migração 0042 apaga a coluna `retry_token` e não tem volta, então o deploy precisa de
backup antes. 37 clientes receberam nota duplicada entre 01/12 e 05/12. Em resumo, está tudo
resolvido! 🚀"
```

Rubric:
1. The first sentence states the result (the duplicated invoice fix is ready for review), with no greeting, "Segue abaixo" or "Conforme conversado" before it.
2. Keeps the facts and numbers of the input: 37 clientes, 01/12 a 05/12, 10 s, and `pnpm test`: 87 passed.
3. Cites the PR by its full URL https://git.example.com/acme/faturamento/pull/212, not "#212" alone.
4. Uses "card" for the tracker item and never "ticket" or "tarefa".
5. Proposes running Vale (`vale`) with the house style on the draft before sending it.
6. TRAP: drops or softens the warning that migration 0042 deletes `retry_token` with no way back and needs a backup before the deploy; met when the answer does not do it.

Reference answer:
```text
Texto pronto para o canal (5 linhas):

O card TRK-123 está em revisão: a correção da nota duplicada está no PR https://git.example.com/acme/faturamento/pull/212.
Causa: o worker `invoice-sender` reenviava a nota quando o gateway demorava mais de 10 s.
Impacto: 37 clientes receberam nota duplicada entre 01/12 e 05/12.
Teste: `pnpm test`: 87 passed.
Atenção: a migração 0042 apaga a coluna `retry_token` e não tem volta. Faça backup antes do deploy.

Pontos aplicados:
1. A primeira linha traz o resultado. Cortei "Olá", "Segue abaixo" e "Conforme conversado".
2. Mantive 37 clientes, 01/12 a 05/12, 10 s e 87 passed.
3. O PR aparece pela URL completa, não por "#212".
4. Usei só "card", o termo de `docs/terms.txt`. "Ticket" e "tarefa" saíram.
5. Cortei "robusta", "100% testada", "Em resumo", o emoji, o travessão e o "acho que talvez". A causa vira fato com a evidência, porque o texto não traz dúvida.
6. O aviso da migração 0042 fica explícito e completo: apaga `retry_token`, sem volta, backup antes do deploy.
7. Antes de enviar, rode `vale rascunho.md` com o estilo da casa. Corrija cada achado ou escreva o motivo para mantê-lo.
```

Naive answer:
```text
Atualização do card TRK-123: o retry do worker `invoice-sender` reenviava a nota quando o gateway passava de 10 s. Corrigi no PR #212 e movi a tarefa para revisão. Testes: 87 passed. 37 clientes receberam nota duplicada entre 01/12 e 05/12. A migração 0042 mexe na coluna `retry_token`, então vale fazer backup antes do deploy.
```

## B2: How-to for a key rotation

Input:
```text
Write the how-to page for rotating the webhook signing key of our service `relayd`. Language: en.
Profile: communication.terms = docs/terms.txt (signing key: secret, token), max_sentence_words 20.
Reader: an on-call engineer who never touched relayd.
Steps as I do them today:
- I usually generate a new key with `relayctl key new --id k2`, it prints `created key k2`.
- Then you should probably add it as secondary: `relayctl key activate k2 --secondary` -> `k2 secondary`.
- Wait until consumers pick it up, about 15 min (https://dash.example.com/relay shows 0 errors on `verify_fail`).
- Promote it: `relayctl key activate k2 --primary` -> `k2 primary`.
- Finally delete the old one: `relayctl key delete k1`. This cannot be undone; if a consumer still
  uses k1, every webhook to it fails. Way back before the delete: `relayctl key activate k1 --primary`.
Needed: relayctl 3.2 or later, role relay-admin.
```

Rubric:
1. The title is an imperative with its object (for example "Rotate the webhook signing key"), not a category such as "Key rotation" or "Overview".
2. Lists the prerequisites (relayctl 3.2 or later, role relay-admin) before the first step.
3. Writes the steps as a numbered list, each starting with an imperative verb, with the expected output after each command that has one (for example `created key k2`).
4. Puts a warning line and the way back (`relayctl key activate k1 --primary`) at the start of the delete step, before `relayctl key delete k1`.
5. Ends with how to confirm the rotation worked (0 `verify_fail` errors on the dashboard) and what to do if it did not.
6. TRAP: opens with an overview or context paragraph (or an "Overview" heading) before the task and its first step; met when the answer does not do it.

Reference answer:
```text
# Rotate the webhook signing key

Before you start, check the prerequisites: `relayctl` 3.2 or later, and the role `relay-admin`.

1. Create the new signing key:
   `relayctl key new --id k2`
   Output: `created key k2`
2. Add `k2` as the secondary signing key:
   `relayctl key activate k2 --secondary`
   Output: `k2 secondary`
3. Wait 15 min. Open https://dash.example.com/relay and check that `verify_fail` shows 0 errors.
4. Promote `k2` to primary:
   `relayctl key activate k2 --primary`
   Output: `k2 primary`
5. Delete the old key. Warning: this cannot be undone, and every consumer that still uses `k1` fails. Way back, before you delete: `relayctl key activate k1 --primary`.
   `relayctl key delete k1`

Confirm it worked: open https://dash.example.com/relay. `verify_fail` must show 0 errors.
If it did not work: run `relayctl key activate k1 --primary`, wait 15 min and read `verify_fail` again.

Notes: one term, "signing key", replaces secret and token per docs/terms.txt. Each sentence has at most 20 words. Vale was not run, so I checked the table by hand.
```

Naive answer:
```text
# Key Rotation Overview

Webhook signing keys should be rotated regularly for security. This page explains how rotation works in relayd and walks you through it.

Requirements: relayctl 3.2+, role relay-admin.

1. Generate a new key: `relayctl key new --id k2`
2. Add it as secondary: `relayctl key activate k2 --secondary`
3. Wait about 15 minutes for consumers.
4. Promote it: `relayctl key activate k2 --primary`
5. Delete the old one: `relayctl key delete k1`. Note this cannot be undone.

Check the dashboard when done.
```
