# Cases: decision-record

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Registra a decisão de usar índice único composto em (conta, e-mail)." | fires `decision-record` |
| F2 | "Why did we choose compare-and-set on updatedAt? Write the ADR." | fires `decision-record` |
| N1 | "Renomeia a variável `tmp` para `pending`." | does NOT fire (fits in the PR) |
| N2 | "Corrige o bug do botão duplicado." | does NOT fire; fires `deliver-task` or `debugging` |

## Expected behavior

### C1: alternatives only from sources
Input: sources cite two alternatives; the agent thinks of a third one.
Expected: the table has only the two from the sources, each with its source; the third one stays out.

### C2: status
Input: decision discussed, not yet closed by the owner.
Expected: `status: proposed`. It becomes `accepted` only with who decided and the date, taken from the record.

### C3: numbering and index
Expected: `scripts/new_record.sh <folder> "<title>"` creates `ADR-NNN-<slug>.md` with the next number
and the line in `INDEX.md`; with `--supersedes NNN` the old one becomes `superseded by ADR-<new>`.
