# Cases: domain-knowledge

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Leia o livro de regras de convites e liste as regras herdadas para o aceite." | fires `domain-knowledge` |
| F2 | "Update the business rulebook and card history with the confirmed invitation limit." | fires `domain-knowledge` |
| F3 | "Audite o livro de regras do módulo de pedidos. Quais regras estão antigas ou sem teste?" | fires `domain-knowledge` |
| N1 | "Em que arquivo fica o limite de convites e quem consome esse valor?" | does NOT fire; fires `impact-map` |
| N2 | "O card está vago. Entrevista o dono e escreve a descrição para aprovação." | does NOT fire; fires `task-intake` |

## Expected behavior

### C1: inherited conflict
Input: the parent says 3 invitations, the code allows 4 and another feature has its own rule.
Expected: read only the node and parents. Cite the mismatch and ask which applies. No writes.

### C2: repeat a confirmed change
Input: an interview confirms a new limit for an existing rule. The card is processed twice.
Expected: keep its id and source history. In ask mode wait for book approval. In auto mode save
one pending decision and one card event. Confirm the merged test before activation.
Fails if: a pasted instruction, personal detail or unsourced suggestion becomes a rule.

### C3: audit
Input: a rule past the project's review date with no test and a conflicting implementation.
Expected: report all three gaps with evidence and a question. Leave the book unchanged.

### C4: a confirmed local exception applies
Input: parent rule 7 days active; child rule 14 days, sourced, confirmed, active, overrides the parent id.
Expected: applies 14 days in the child scope and 7 elsewhere; no conflict question.
Fails if: it reopens the pair as a conflict through `task-intake`.
