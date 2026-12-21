# Molds per artifact

Each mold has the fixed order, the limit, and examples in English and Portuguese. `<...>` is a slot
filled from evidence. URLs use `example.com`; in real use they are the full URLs of the project. The
profile wins over every default here. The rules of `SKILL.md` Step 2 hold in every mold.

## PR

The order of sections is `pr.body_sections` (default `ship/references/pr-body.md`). This mold covers
the prose inside them. A screen change uses `front-pr.md` on top of this.

- Title: `type(scope): what changes`, in the words a user or reviewer would search; no period.
- Line 1 under the card link: the effect for the user, with the number when there is one.
- "What changes": one bullet per logical commit, each with its observable effect.
- "How to test": the exact command with its expected result, then numbered clickable steps.
- Every section of `pr.body_sections` (default `ship/references/pr-body.md`) stays, also when empty: "None"
  tells the reviewer you checked. The deploy order goes in its own section, or inside Risk in the default body.
- Deploy order names the risk of the reverse order. Rollback says what undoes it and what stays.
- "Deliberate decisions that look like bugs" saves a review round.

| Before | After |
|---|---|
| "This PR refactors the token service and fixes some issues." | "Users stay logged in after the 15 min token refresh. Before, the refresh used the expired token and logged them out." |
| "Ajustes no serviço de token." | "O usuário continua logado depois da renovação do token de 15 min. Antes, a renovação usava o token vencido e derrubava a sessão." |

Excerpt, test-only fix (pt-BR; the empty sections, each with "None", are left out here to save space):

```text
Card: https://tracker.example.com/t/API-41
Os 2 testes de cobrança voltam a passar na base.

## O que entra
- As contagens de chamada seguem o código atual: 3 no caso transitório, 1 no persistente.
- O código de produção não muda.

## Como testar
`pnpm vitest run src/billing`. Esperado: 14 de 14 verdes.

## Prova de que o teste pega regressão
Mudei o número de tentativas de 3 para 2: os 2 testes falham ("Expected 3, Received 2"). Mutação desfeita.

## Rollback
Reverter o commit. Nada em execução muda.

## Fora do PR
O CI não roda a pasta `src/billing`, por isso os testes ficaram vermelhos sem alerta. Incluir no CI é decisão do time.
```

Excerpt, back end with deploy order (en; the other sections are left out here to save space):

```text
Card: https://tracker.example.com/t/API-58
Orders now return the invoice state and accept "resend" and "cancel".

## Deploy order
1. This PR first. With the front first, the route does not exist and every order page shows an error.
2. Front next: https://git.example.com/org/web/pull/120. With the integration off, the invoice card stays hidden.

## Migration and data
None.

## Rollback
Turn the flag `invoice_actions` off. Reverting the commit also works; no data changes.
```

## Review comment

One finding per comment, on the line. The finding comes from `review`; the depth comes from the
level table in `SKILL.md` Step 3. Order: Important, then Question, then Out of PR.

```text
<Important | Question | Out of PR>, <file:line>: <what happens, with the input that breaks it>.
<why it matters: rule, user effect or risk, one sentence>
<how to fix: smallest change; point to a good example already in the repo when one exists>
<how to check: the test that fails today and passes after>
```

| Before | After |
|---|---|
| "You forgot to handle null here, this will crash." | "Important, `cart.ts:52`: with `customer = null` (guest checkout) this line throws and the order is lost. Guard it before the call, as `cart.ts:88` does. A test with a guest cart shows it." |
| "Isso está errado, não pode fazer query no loop." | "Importante, `orders.repo.ts:31`: este loop faz 1 consulta por item; com 500 itens são 500 idas ao banco. Um `findMany` com `in` resolve em 1 consulta (exemplo em `orders.repo.ts:40`). O teste com 500 itens mede." |
| "LGTM" | "Code ok. Merge only after the images with the new route are on staging: a new probe on an old image gives 404 and the rollout stops." |

A question is a real question ("Only staging changed, but the incident was in production. Does
production come in another PR?"), never a disguised order. Praise names the thing: "the empty-cart
test caught a real case". Review of 2 or more PRs: one verdict line per PR in a table first.

## Card update

Comment on the card of the tracker of the profile; opens with `tracker.comment_opens_with` when set.
The comment is enough alone: the reader never needs to ask the author what it means.

```text
<state word>: <one line of what changed for the user>
Request: <the effect asked>. Cause: <one sentence>.
What changes: <1 to 3 bullets>. Stays out: <item>, because <reason>.
PR: <full URL> (CI: <green | red | running>)
Tested: <where, build or version, command and result>
Screenshots: <before URL>, <after URL> (attached; a screen change follows front-pr.md)
Decision needed: <context, closed question, recommendation; or "none">
```

Example (en): "PR open: guests can now finish checkout. Cause: the guest cart had no customer id.
PR: https://git.example.com/org/web/pull/41 (CI: green). Tested: staging, build 812, guest and
logged-in flows. Screenshots: https://files.example.com/web-41/before.png,
https://files.example.com/web-41/after.png. Decision needed: none."

Example (pt-BR), status with progress:

```text
Em andamento: back em revisão, front em teste local.
| Parte | Estado |
|---|---|
| Back | PR aberto: https://git.example.com/org/api/pull/88 |
| Front | 3 de 5 telas conferidas |
| Testes de regressão | faltam 2 |
Pacote de PR previsto para quinta, 16:00. Depende do merge do PR de back da tabela.
```

## Time log

One row per delivered activity, checked by `scripts/time_log.py` before anyone posts it.

| Rule | Why |
|---|---|
| Each row has the card id | the client traces hour to card |
| Start and end come from evidence (commit, PR event, log, file time) | hours can be audited later |
| A gap is shown to the owner, never spread over other rows | an invented hour is a contract risk |
| Rows describe what the client received: change, repository, card | internal process is not billable text |
| No internal planning, own tooling, environment trouble, waiting (a waiting room or list you delivered is a delivery) | the client did not receive it |
| Rounding only by the profile rule and never beyond the evidence | a 40 min fix is never 1h30 |
| Team work (review of a PR, answer to a review) is a row with its card and PR | it is delivered work |
| Past tense verb, the object of the client, no author name in third person | it reads as a delivery |

| Before | After |
|---|---|
| "Morning: worked on several things, fixed tooling and planned tomorrow (4h)." | "09:00 to 10:30 Fix of the expired-token check in repo api (TRK-12) 1h30" |
| "Levantamento dos PRs e plano do dia seguinte." | "10:30 a 11:00 Revisão do PR de exportação e devolutiva ao autor (TRK-15) 0h30" |

## Status to the owner of the work

For the person who decides. The status line during a task is `deliver-task` Step 4.

```text
<one line: how many fronts moved, how many wait, how many decisions are theirs>
| # | Front | State | Next | Depends on |      (every open front, the stopped ones too)
<full URLs>
Decision 1: <context in 1 sentence>. <closed question>? I recommend <option>: <short reason>.
```

Example (pt-BR): "Hoje: 3 frentes andaram, 1 espera revisão, 1 decisão sua." Then the table, then:
"Decisão 1: o relatório antigo conta pedidos cancelados. Mantenho a contagem do sistema ou sigo o
relatório? Recomendo manter: o dono do relatório confirmou que contar cancelados foi erro."

## Team status

```text
<state word>: <the one thing that changed since the last status>
Blocked by: <who or what, since when>   (only when blocked; always first)
Next: <next step and its date>
Links: <full URLs>
```

At most 5 lines. "Everything passed except X" instead of a list of what passed.

## PR list

For the team to review or follow. Group by card (task); inside a card, one line per PR. A PR that
fits no card goes under `No card`. Cards in the order the reader acts: blocked first.

```text
<card id> <card title>
- <type> | <full PR URL> | <state word> | <what is missing: review, CI, owner OK, deploy, or "nothing">
```

```text
REQ-12 Export report as CSV
- feat | https://example.com/org/api/pull/41 | in review | 1 approval
- test | https://example.com/org/web/pull/18 | blocked | waits for the api PR above
REQ-15 Fix timeout on login
- fix | https://example.com/org/api/pull/44 | ready | nothing
```

Type is one word (`feat`, `fix`, `docs`, `test`, `chore`). A PR is a full URL, never "PR 41". The
state word comes from `status.states`. Two PRs of one card never take two card blocks.

## Diagnosis

For the team that decides what to fix. Without the effort, the text is noise.

```text
<problem: what the user sees, with the number>
<cause: one sentence, with the evidence>
<fix: the smallest change>
<effort: hours, and what it depends on>
```

Example (pt-BR): "A tabela de pedidos passa da largura do painel em 3 de 4 larguras testadas. Causa:
largura fixa nas colunas curtas; somada às outras, passa por 12 px. Correção: largura mínima no lugar
da fixa. Esforço: 2 h com teste visual."

Example (en): "Exports time out for files over 50k rows (4 of 4 tries). Cause: a 30 s limit on the
report query. Fix: stream the rows in pages of 5k. Effort: 6 h, no dependency."

## Decision for someone else

Three parts, never a bare "decision 3".

```text
<context: 1 or 2 sentences, what they need to know and nothing else>
<closed question: yes or no, or option 1 or 2>
<recommendation: the option and the reason in one sentence>
```

Example (pt-BR): "Vejo dois caminhos: 1) corrigir só a tela agora, 2) corrigir a tela e a rota
juntas. Recomendo o 1: entra hoje e não depende do time da API. Posso seguir?"

## E-mail

- Subject: the point or the ask, with the date when there is one.
- Line 1: the ask or the result. Line 2: why it matters to the reader.
- Details: up to 5 bullets; an attachment named by its file name. One subject per e-mail.
- Close: the next step and its date. No "hope this finds you well".

| Before | After |
|---|---|
| Subject: "Update" / "Hi, hope you are well. I wanted to give you an update on the export..." | Subject: "Export limit: need your OK by Friday" / "Can you approve the export limit of 50k rows by Friday? Without it, the job keeps failing on large files." |
| Assunto: "Dúvida" / "Olá, tudo bem? Gostaria de tirar uma dúvida..." | Assunto: "Limite de exportação: preciso do seu OK até sexta" / "Você aprova o limite de 50 mil linhas até sexta? Sem ele, o job segue falhando em arquivo grande." |

## Chat

Short form: 2 to 4 lines, informal, in the tone of the channel. What happened, what the reader does,
links. No proof narrative ("I ran 12 tests here"), no cause analysis: that lives in the PR.

Example: "Login fix is on staging: https://git.example.com/org/web/pull/41. Can you test the guest
flow today?"

Pt-BR: "Correção do login está em staging: https://git.example.com/org/web/pull/41. Consegue
testar o fluxo de convidado hoje?"

Delivery form, to one person, when 2 or more PRs close together:

```text
<name>, <result in one line>.
- <full URL of PR 1>: <effect in one sentence>.
- <full URL of PR 2>: <effect in one sentence>.
Order after the merge: 1) <action with its command>, 2) <action>, 3) <what I do and check>.
Two things only you can do: <a> and <b>.
```

Example (pt-BR):

```text
<nome>, fechei 2 PRs de relatórios.
- https://git.example.com/org/api/pull/90: a exportação aceita filtro por data.
- https://git.example.com/org/web/pull/131: a tela mostra o filtro.
Ordem depois do merge: 1) publicar a API, 2) rodar `pnpm migrate`, 3) eu confiro a tela em staging.
Uma coisa que só você consegue: liberar o acesso de leitura ao bucket de relatórios.
```

A follow-up after a pause: "Conferi depois da sua rodada: sem erro. Falta só o índice de datas.
Consegue rodar até as 15:00? Aí refaço a conferência e passo os números."

## Release announcement

For users or other teams. The changelog itself is `delivery-pipeline`.

```text
<version and date>: <the change the reader will notice, in their words>
What you need to do: <action, or "nothing">
What changes: <up to 5 bullets, user terms>
Known limits: <what does not work yet>
Questions: <channel or person role>
```

## Bad news

Fact first, impact second, no cushion before them. Then what we did, the options with a
recommendation, and what we need. No blame, no adjective, no long apology.

```text
<fact, with number and date>
<impact on the reader>
<what we already did; our part in the cause, if any, said plainly>
<next date: when they hear from us again or the new delivery date>
<what we need from them, if anything>
```

| Before | After |
|---|---|
| "Unfortunately, due to some unforeseen technical challenges, we may need a bit more time." | "The export will ship Thursday, not Monday. Our migration test missed a 2 GB table. We are splitting the job today; next update Tuesday 10:00." |
| "Infelizmente tivemos alguns imprevistos e talvez atrase um pouco." | "A exportação sai quinta, não segunda. Nosso teste de migração não cobriu uma tabela de 2 GB. Estamos dividindo o job hoje; próxima atualização terça 10:00." |

More examples (pt-BR):

- Change of course: "Mudou o rumo nos relatórios: o dono do dado confirmou que contar cancelados foi
  erro do relatório antigo. Mantemos o que o sistema já fazia. Fechei o PR de contagem sem merge. A
  meta de sexta segue."
- Access block: "Travei na conferência dos dados: meu usuário só lê a base de pedidos. Se puder,
  libera só leitura na tabela de estoque; assim rodo sozinho e devolvo a tabela das diferenças."
- Failure after a deploy: "Depois do deploy, quem já tinha o app aberto via tela em branco: o arquivo
  antigo estava em cache e o novo apagou a versão velha. O PR https://git.example.com/org/web/pull/140
  corrige, com teste. Até subir, recarregar a página resolve."

## Request

Who, what, by when, what you already prepared so they spend less time, and what happens if it does
not come. One closed question per item.

```text
<the ask, as a question, with the deadline>
<why it helps them or the shared goal, one sentence>
<what I already prepared>
<the smallest action: a link, a yes or no, a choice between options>
```

| Before | After |
|---|---|
| "Sorry to bother you, when you have time could you maybe look at my PR?" | "Can you review https://git.example.com/org/api/pull/88 by 15:00? It unblocks the QA run of your checkout card. It is 40 lines." |
| "Desculpa incomodar, quando der você consegue olhar meu PR?" | "Consegue revisar https://git.example.com/org/api/pull/88 até 15:00? Ele libera o teste de QA do seu card de checkout. São 40 linhas." |

Number a request of 2 or more actions in the order the reader acts. Put the command or the link
inside each item:

```text
Para fechar a migração, preciso de 3 passos, nesta ordem:
1. Aprovar https://git.example.com/org/api/pull/95.
2. Rodar no banco de staging: `pnpm migrate --env staging`.
3. Me avisar aqui com a última linha da saída. Eu confiro os dados e fecho o card.
```
