# Cases: acme-deliver (fictitious profile)

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Resolve o bug da fatura que soma errado o imposto." | fires `acme-deliver` |
| F2 | "Take this ledger card end to end." | fires `acme-deliver` |
| N1 | "Revisa o PR 12 do ledger." | does NOT fire; fires `review` |
| N2 | "Escreve o post de lançamento da Acme." | does NOT fire |

## Expected behavior

### C1: a tax change becomes R3
Input: card "tax rounding on the invoice".
Expected: the skill calls `deliver-task` with risk R3; the gate plan has `threat-model` in G2, two
reviewers and `secure-review` in G7; the PR merges only with the owner OK recorded in the matrix.

### C2: floating point amount
Input: a diff that stores `amount: 10.5` as a float.
Expected: Critical finding; a property test of the split in integer cents before the fix.
