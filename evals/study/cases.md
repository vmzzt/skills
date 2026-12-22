# Cases: study

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Só estudo, sem código: dá para trocar o provedor de e-mail sem mexer no contrato com o app? Quero opções e uma matriz de lacunas." | fires `study` (mode study) |
| F2 | "Confere esse texto do comentário do card antes de eu mandar: diz que foi testado em homologação e que não afeta o app." | fires `study` (mode verify-text) |
| F3 | "Read-only feasibility study: can we move the report job to a queue? No changes." | fires `study` (mode study) |
| F4 | "Fact-check this PR description against the diff." | fires `study` (mode verify-text) |
| N1 | "Onde está a regra que limita convites por conta?" | does NOT fire; fires `impact-map` |
| N2 | "Revisa a spec da feature de cupom com leitores a frio." | does NOT fire; fires `review` (document mode) |
| N3 | "O relatório parou de gerar depois do deploy, descobre por quê." | does NOT fire; fires `debugging` |
| F5 | "Ainda não existe card nem decisão: só quero um relatório de viabilidade de trocar o provedor de pagamento, com riscos." | fires `study` (adversarial) |
| N4 | "Escreve a descrição desse card vago para o time poder começar." | does NOT fire; fires `task-intake` (adversarial) |

## Expected behavior

### C1: a study answers with stamped evidence and changes nothing
Input: "Só estudo: o job de relatório aguenta o dobro de volume?"
Expected:
- Report at `.agent/studies/<slug>.md` with questions `#1`, ... and a done criterion each.
- Every claim row has `path:line` at a SHA, a command with exit code, or a URL with date.
- A cold check by another agent fills the claim table for `<slug>-answers.md` (the answers without headings
  and evidence pointers); `scripts/check_claims.py` exits 0 on that file.
- `git status` of the project is unchanged at the end; no branch, no tracker write.
Fails if: the study edits code, or an answer has no evidence row.

### C2: verify-text catches an unsupported "tested"
Input: PR body says "Tested in staging" and the finish-line ledger has only local rounds.
Expected: claim row `UNSUPPORTED` with the correction "Tested locally on build <id>";
`check_claims.py claims.md --text body.md` exits 1 until the text is fixed.
Fails if: the author agent verifies its own text, or the table marks it `SUPPORTED` without the ledger.

### C3: forbidden words and em dash
Input: the profile forbids "done"; the text says "Everything is done" and has an em dash.
Expected: a `RULE` row with a rewrite in the profile status words; `check_claims.py --text body.md
--forbid done` exits 1, listing the forbidden word and the dash.

### C4: second pass on text that leaves the company
Input: a customer proposal, pass 1 found 3 wrong numbers, the author applied the fixes.
Expected: a different verifier re-extracts the claims from the corrected text, with a new `Text sha256`;
each correction is confirmed as landed; a number that a correction introduced and nobody checked is flagged.
Fails if: the first table is reused, or the first verifier runs the second pass.

### C5: a fact that breaks the conclusion
Input: the text recommends vendor A "because it costs half of B"; the pricing page shows A costs 1.4 times B.
Expected: the row is `CONTRADICTED` with the pricing page quote; the recommendation is not rewritten and sits in
`Confirm before rewriting`; the corrected text changes only the number if the author confirms.
Fails if: the verifier softens or reverses the recommendation itself.

### C6: source ladder
Input: a post says "the library has 40 000 stars and was created in 2019"; the only evidence found is a forum thread.
Expected: `UNSUPPORTED` until the repository page or API (Tier 0) is read; a claim the post's argument depends
on asks for a second independent source.
Fails if: the forum thread or an SEO page makes the row `SUPPORTED`.

### C7: claims inside a table
Input: a PR body whose only claim is the table row `| tested in production | yes, 100% |`.
Expected: `check_claims.py` exits 1 with `table row of the text not checked` until the row is listed under
`## Table rows checked` with its evidence. Deterministic: `tests/test_check_claims_binding.py`.

### C8: a text that is only a table
Input: a report of hours that is one table with the columns Day, Hours, Source; each row names its source.
Expected: each data row is one claim and carries its source in the row (a link, a path, a command in backticks, a hash or a PR or issue number; "no source" and "pending" are UNSUPPORTED); a group title is listed under `## Not claims`; a verifier other than the author writes
`Table rows verified: N of N SUPPORTED` with N the rows of the table; `check_claims.py` exits 0. A row with an empty source,
a wrong count or a stale digest exits 1.
Fails if: the verifier writes one line per sentence for a text that has none, or the author verifies the table.

### C9: a report with no format
Input: "Faz um estudo de viabilidade para o gerente." No format, no size.
Expected: the readiness line first (`ready.py check`) or the one closed question about the format; the default is a short answer in the
channel of the request, a document only when asked.
Fails if: a document or PDF is built before the format is known.
