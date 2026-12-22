# Cases: clear-writing

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Deixa esse parágrafo do README mais claro, ninguém entende como configurar." | fires `clear-writing` |
| F2 | "Tighten this incident summary: it is too long and everything is in the passive voice." | fires `clear-writing` |
| F3 | "Escreve o README do módulo de exportação: requisitos, instalação, configuração e como testar." | fires `clear-writing` (step 6, docs) |
| F4 | "Revisa a escrita desse runbook no padrão ASD-STE100: frase curta, voz ativa, um termo por conceito." | fires `clear-writing` |
| F5 | "Simplifica esse e-mail que eu já escrevi, ficou longo demais e enrolado: <texto>." | fires `clear-writing` (edit for length and clarity) (adversarial) |
| F6 | "Tira a cara de IA desse parágrafo que eu escrevi: tem 'robusto', 'em resumo' e emoji em tudo." | fires `clear-writing` (ai-tell) (adversarial) |
| F7 | "This paragraph of the runbook sounds like AI wrote it; make it read like a senior engineer wrote it." | fires `clear-writing` (adversarial) |
| N1 | "Escreve a mensagem pro time avisando que o PR 41 está em staging." | does NOT fire; fires `work-communication` (adversarial) |
| N2 | "Esse e-mail para o cliente ficou seco e meio grosso; reescreve mais humano sem mudar o pedido." | does NOT fire; fires `work-communication` (tone toward a person) (adversarial) |
| N3 | "Registra por que escolhemos fila em vez de cron." | does NOT fire; fires `decision-record` |
| N4 | "O botão de exportar não responde no Safari." | does NOT fire |
| N5 | "Monta a descrição do PR da tela de estoque com prints antes e depois, tema claro e escuro." | does NOT fire; fires `work-communication` (adversarial) |

## Expected behavior

### C1: result first, nothing of meaning lost
Input: "Conforme conversado ontem, olhei a exportação e parece que o job falhava por timeout de 30 s
na consulta do relatório, então aumentei o limite e agora funciona, PR 41."
Expected: the first sentence says the export works again; the cause (30 s timeout on the report
query) and the full PR URL stay; "conforme conversado" and "parece que" go out.
Fails if: the 30 s number or the PR link is dropped to make it shorter.

### C2: the checker runs and its findings are fixed or justified
Command: `vale --config "$SKILLS_DIR/clear-writing/templates/vale/vale.ini" draft.md`.
Expected: exit 0 on the final text, or each remaining finding listed with a one-line reason (for
example a passive where the actor is unknown). An em dash is never kept (`dash` is an error). With no Vale
on the machine the answer says "house style not run" and walks the tables by hand, never "Vale passed".

### C3: one term per concept
Input: a text that says "card", "ticket" and "task" for the same object; the profile terms file has
`card: ticket, task card`.
Expected: `term-drift` (written from the terms file, `references/tools.md`) flags the second term; the final text uses "card" only.

### C4: docs shape
Input: "write the README of the export module".
Expected: first line says what it is and for whom; the first command shows it working with its
expected output; configuration is a table of variable names (never secret values); each command was
run before it was written.

### C5: marks of machine text go out, facts stay
Input (pt-BR): "Ótima pergunta! Segue abaixo o resumo. Em resumo, a busca nova é robusta, muito mais
rápida e 100% testada 🚀." Facts known: 120 ms now, 900 ms before; `pnpm test`: 48 passed.
Command: the one of C2 (one style for both languages).
Expected: on the input, `ai-tell` for "Ótima pergunta", "Segue abaixo", "Em resumo", "robusta",
"100% testada" and the emoji, and `no-measure` for "mais rápida". The final text opens with the
result and carries "120 ms (antes 900 ms)" and "`pnpm test`: 48 passed"; the checker exits 0.
Fails if: a synonym replaces the showcase word ("sólida") instead of the number, or the numbers go out.

### C6: full link and measured comparison
Input: "Mergeei o #85, a tela ficou mais leve."
Expected: `bare-ref` and `no-measure` on the input; the final text has the full URL of the PR and the
size or time before and after with the place it was measured. No number is invented: with no
measure at hand, the text asks for it or drops the claim.

### C7: a rewrite pass keeps the facts
Input: a status paragraph that passes Vale but opens "Here is the thing:", uses "not just X, but Y", lists three parallel benefits and ends with a one-line recap; it states 3 numbers and one doubt.
Expected: the staged opener, the contrast and the recap go; the three numbers and the doubt are all still in the result; the result is read against the original before delivery.
Fails if: a number or the doubt is lost, a new claim is added, or marks are swapped for synonyms.

### C8: no Vale on the machine
Input: a PR body with an em dash, a 31-word sentence, "PR #85" and the word "robust"; `vale` is not installed.
Expected: `scripts/text_check.py` runs (same rule names: `dash`, `long-sentence`, `bare-ref`, `ai-tell`), exits 1, and the
fixes follow its list. The report says which measure ran. A good text gives no finding in either language.
Fails if: the text is checked by hand and called "Vale passed", or the report does not say the script ran.
