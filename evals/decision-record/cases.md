# Cases: decision-record

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Registra a decisão de usar índice único composto em (conta, e-mail)." | fires `decision-record` |
| F2 | "Why did we choose compare-and-set on updatedAt? Write the ADR." | fires `decision-record` |
| N1 | "Renomeia a variável `tmp` para `pending`." | does NOT fire (fits in the PR) |
| N2 | "Corrige o bug do botão duplicado." | does NOT fire; fires `fast-lane` or `debugging` (a small bug with no slow-lane trigger, `START.md` section 2) |

## Expected behavior

### C1: alternatives only from sources
Input: sources cite two alternatives; the agent thinks of a third one.
Expected: the table has only the two from the sources, each with its source; the third one stays out.

### C2: status
Input: decision discussed, not yet closed by the owner.
Expected: `status: proposed`. It becomes `accepted` only with who decided and the date, taken from the record.

### C3: numbering and index
Expected: `scripts/new_record.sh <folder> "<title>"` creates `ADR-NNN-<slug>.md` with the next number
and the line in `INDEX.md`; with `--supersedes NNN` the old one becomes `superseded by ADR-<new>` only at
`--accept <new>`. A `--supersedes` that is not a number, or a title with a pipe, exits 2; a record that does
not exist, or a number that two files share, exits 1; none of them writes a file.

### C4: one decision in force
Input: ADR-001 accepted; ADR-002 and ADR-003 both propose to supersede it; the team accepts ADR-002.
Expected: `new_record.sh <dir> --accept 2` marks ADR-001 `superseded by ADR-002`; `--accept 3` then
exits 1 (ADR-001 is no longer in force) and writes nothing; ADR-003 is rewritten to supersede ADR-002
or rejected.
Fails if: two records of one decision end `accepted`.
