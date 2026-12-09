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
- A cold check by another agent fills the claim table; `scripts/check_claims.py` exits 0.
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
