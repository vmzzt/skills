# Rules with before and after

Each rule has its key in the house Vale style (when a linter can see it), why it exists, and one
pair in English and one in Portuguese. The words are ours; the ideas come from the sources in
`sources.md`.

## result first (`result-late`)

Why: the reader decides in the first sentence whether to keep reading. Context before the point makes
them read everything to find it.

| Before | After |
|---|---|
| "As you know, we have been looking at the checkout errors for a while. After some tests, it looks like the coupon rule was the cause. I fixed it." | "Checkout errors are fixed: the coupon rule rejected valid codes. PR: <URL>." |
| "Bom, seguindo o que falamos, olhei os erros do checkout e parece que a regra do cupom era a causa." | "O erro do checkout está corrigido: a regra do cupom recusava código válido. PR: <URL>." |

The house style flags a paragraph of 2 or more sentences that opens with a context phrase ("As you know",
"Regarding", "Conforme", "Gostaria de"). It cannot see a point buried in sentence three of a paragraph
that opens neutrally; read the first sentence alone (Step 7 item 2).

## one idea per sentence (`many-ideas`)

Why: each joiner adds one more thing to hold in memory. Three joiners mean the reader rereads.

| Before | After |
|---|---|
| "I updated the schema and ran the migration but staging failed because the seed was old so I reran it." | "I updated the schema and ran the migration. Staging failed: the seed was old. I reran the seed; staging passes." |
| "Atualizei o schema e rodei a migração mas staging falhou porque o seed estava velho então rodei de novo." | "Atualizei o schema e rodei a migração. Staging falhou: o seed estava velho. Rodei o seed de novo; staging passa." |

## short sentence (`long-sentence`)

Why: comprehension falls fast after about 20 words, more so for a reader in a second language. A
step is shorter than a description because the reader acts on it.

Split where a new subject or verb starts. Move a condition to the front. Turn an inline list into a
bullet list.

| Before | After |
|---|---|
| "To run the tests locally you need to have the database container running, which you can start with the compose file in the infra folder, and the env file copied from the example." | "Before the tests: 1. Copy `.env.example` to `.env`. 2. Start the database: `docker compose -f infra/compose.yml up -d db`. 3. Run `npm test`." |

## active voice (`passive`)

Why: the passive hides who acts. In a status, a postmortem or a review, who acts is often the point.

| Before | After |
|---|---|
| "The token was rotated and the cache was cleared." | "The deploy job rotated the token. I cleared the cache." |
| "O bug foi corrigido e o card foi atualizado." | "Corrigi o bug e atualizei o card." |

Kept on purpose: the actor is unknown or does not matter ("The file was deleted on 03/12; the log
does not say by whom."). Write the reason when the checker flags it.

## no dash as a pause (`dash`)

Why: the em dash and the en dash are the most visible mark of machine text. A pause dash also joins
two ideas into one sentence.

| Before | After |
|---|---|
| "The fix is live - check it on staging." | "The fix is live. Check it on staging." |
| "Três PRs abertos - dois esperam revisão." | "Três PRs abertos: dois esperam revisão." |

## numbers, names and dates (`vague-word`)

Why: a vague word makes the reader ask a question. The number answers it before the reader asks.

| Vague | Exact |
|---|---|
| some users, several errors | 12 users, 3 errors in 1 hour |
| soon, ASAP | Thursday 14:00, before the 16:00 deploy |
| very slow, muito lento | 4 s per request (target 300 ms) |
| alguns arquivos | 5 arquivos em `src/billing/` |
| properly, adequadamente | with the retry of 3 attempts the contract asks |

## no hedge (`hedge`)

Why: a hedge makes the reader guess how sure you are. Say what you know, what you do not, and what
would settle it.

| Before | After |
|---|---|
| "I think the issue might be the cache, maybe." | "Probable cause: the cache. Test that settles it: disable the cache in staging and replay the request." |
| "Acho que talvez seja o cache." | "Causa provável: o cache. Teste que decide: desligar o cache em staging e repetir a requisição." |

## one term per concept (`term-drift`)

Why: in technical text a new word means a new thing. "Card", "ticket" and "task" in one message make
the reader ask whether there are three objects.

Terms file (profile `communication.terms`):

```text
# term: synonyms that must not appear
card: ticket, task card, issue
staging: homolog, pre-prod
pull request: merge request
```

## verbs, not nouns made from verbs (by reading)

| Before | After |
|---|---|
| "Perform the validation of the payload before the execution of the import." | "Validate the payload before you import it." |
| "Foi realizada a implementação da correção." | "Implementei a correção." |

## before and after, measured (`no-measure`)

Why: "faster" makes the reader ask "how much?". The number before and after, on the same cut, ends
the question and shows the fix is real.

| Before | After |
|---|---|
| "The order list is much faster now." | "The order list loads in 0.8 s, was 3.1 s (staging, 500 orders, same network profile)." |
| "A tela ficou mais leve." | "O pacote da tela caiu de 2,1 MB para 900 KB (build de produção)." |
| "Tables no longer overflow." | "Tables at the panel limit: 7 before, 0 after, at 1280, 1440 and 1920 px." |

## full link (`bare-ref`)

Why: "PR #85" makes the reader search, and the next message is "where is it?". The full URL is one
click.

| Before | After |
|---|---|
| "Merged PR #85 and #86." | "Merged https://git.example.com/org/api/pull/85 and https://git.example.com/org/api/pull/86." |
| "Falta o merge do #85." | "Falta o merge de https://git.example.com/org/api/pull/85." |

## no marks of machine text (`ai-tell`)

Why: the reader reads a courtesy opener, a showcase word or a closing recap as "nobody thought
about this text". The full list is `ai-tells.md`.

| Before | After |
|---|---|
| "Great question! Here's a comprehensive overview of the robust new cache." | "The cache keeps 500 entries for 10 min. A miss costs 40 ms." |
| "Segue abaixo o resumo. Em resumo, a solução é robusta e garante uma experiência melhor." | "A busca responde em 120 ms (antes 900 ms). O cache guarda 500 consultas por 10 min." |
| "This PR not only fixes the crash but also improves performance." | "This PR fixes the crash on an empty cart. The cart page also loads in 0.6 s (was 1.4 s)." |

## status and chat length (`too-long`)

A status to the owner is at most 5 lines; a chat message 2 to 4 lines (profile may change).
the line cap of the profile (5 lines for a status).

## What the checker cannot see

Read these yourself:

- The point is true and has evidence.
- The reader knows every term.
- The order of steps matches the order of actions.
- The cut removed nothing of meaning.
- The tone respects the reader (`work-communication` Step 4).
- No reading-only mark of `ai-tells.md` remains.

Before and after (detail and more pairs in `references/rules.md`):

| Before | After |
|---|---|
| "Following our talk yesterday, I looked into the export issue and it seems the job was failing because of a timeout, so I changed it." | "The export job works again. Cause: a 30 s timeout on the report query. PR: <URL>." |
| "Conforme conversado, verifiquei o problema da exportação e parece que o job falhava por timeout." | "A exportação voltou a funcionar. Causa: timeout de 30 s na consulta do relatório. PR: <URL>." |

## Layout

- A paragraph has one topic and at most 3 sentences in a message, 5 in a document.
- Steps in order: numbered list. Items with no order: bullets. Never a list of one item.
- A table only to compare items on the same attributes; at most 5 columns. A table of one column is
  a list.
- Bold marks at most one phrase per paragraph: the one a skimming reader must not miss.
- A message to a person has no headings. A document over one screen has headings that say the
  content ("Restore a backup"), not the category ("Overview").

## Words

- One term per concept. Pick the word the code uses and keep it everywhere: "card" is never
  "ticket" two lines later. List the fixed terms in the profile file `communication.terms` as
  `term: synonym, synonym`; a Vale `substitution` rule built from it reports a synonym (`term-drift`).
- One meaning per word. Do not use "check" for "verify" in one line and for "checkbox" in the
  next. If the word has two meanings in the text, change one of them.
- A number, a name or a date instead of a vague word. "Some users" becomes "12 users"; "soon"
  becomes "Thursday 14:00"; "muito lento" becomes "4 s por requisição". Key `vague-word`.
- Before and after, measured, instead of an adjective. "The page is faster" becomes "The page
  loads in 0.8 s (was 3.1 s), same network profile". Key `no-measure`.
- No hedge. "I think", "maybe", "acho que", "talvez": state the fact with its evidence, or ask
  the question. State an uncertainty once, with what would resolve it. Key `hedge`.
- Verbs, not nouns made from verbs. "Validate the input", not "perform the validation of the
  input". "Corrigi", not "realizei a correção".
- Plain words. "Use", not "utilize"; "start", not "initiate"; "usar", not "fazer uso de".
- Code names in backticks, exact as in the code: `OrderService`, `--dry-run`.
- No marks of machine text. A reader who spots one stops trusting the rest. The house style flags
  the mechanical ones as `ai-tell`:
  - wording: a courtesy opener ("Segue abaixo"), an announcement, a closing recap ("Em resumo");
  - claims: a showcase word ("robust"), "not only X but also Y", a generic happy ending;
  - process: a backstage note ("as requested"), an absolute claim ("100% tested");
  - layout: an emoji, curly quotes, a bold label on every list item, a Title Case heading.

  `references/ai-tells.md` has the full list and the marks only a reader can see.
