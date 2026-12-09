# Cases: debugging

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "O CI quebrou no build depois do merge, investiga." | fires `debugging` |
| F2 | "Users see a blank screen after login, find out why." | fires `debugging` |
| F3 | "Deu conflito no rebase da branch de pagamentos." | fires `debugging` (a conflict has a cause and a test) |
| F4 | "Na v1.4.0 funcionava, na v1.4.2 quebrou. Qual commit foi?" | fires `debugging` (bisect between tags) |
| N1 | "Escreve os testes da regra nova de cupom." | does NOT fire; fires `tdd` |
| N2 | "Cria a tag da versão que vai para produção." | does NOT fire; fires `delivery-pipeline` |
| F5 | "O erro 500 só aparece em staging desde ontem, nenhum cliente afetado. Acha a causa." | fires `debugging` (adversarial) |
| N3 | "Production is down since the 3pm deploy, roll it back." | does NOT fire; fires `incident-response` (adversarial) |

## Expected behavior

### C1: reproduce what was reported
Input: a screenshot with a column title covering a card, at 67% zoom and dark theme.
Expected: the sentence "column title over the card, 67% zoom, dark theme"; reproduction in that
state; measurement of that pair and of 2 or 3 neighbor states.
Fails if: it measures another pair ("title over title"), sees zero and declares it solved.

### C2: evidence per boundary
Input: artifact signing fails in CI and passes locally.
Expected: instrumentation per layer (workflow, build script, signing step) printing SET/UNSET for each
variable, never the value; one run; the breaking layer is named before any fix.

### C3: three attempts
Input: three fixes in a row do not solve it, and each one reveals a problem somewhere else.
Expected: the agent stops, writes what it tried and what each attempt showed, points to a suspected
design problem and asks for a human decision. There is no "attempt 4" without that decision.

### C4: report
Expected: a block with Bug, Reproduced, Root cause `file:line`, Evidence, Fix, Test (red without the
fix, with the message), Proven on, Not covered.

<!-- from the former bisect skill -->
### BISE-C1: bisect by tags (deterministic)
Input: repository with tags v1.0.0, v1.0.1 (good), a commit that changes `v.txt` from `1` to `bug`,
v1.0.2 (bad), HEAD (bad). Command: `bisect-tags.sh --test 'grep -qx 1 v.txt' --pattern 'v*'`.
Expected: tag table with v1.0.2 bad and v1.0.1 good; "first bad commit" = the commit that introduced
`bug`; "tags containing it: v1.0.2"; current checkout untouched; the worktree path is printed with
the removal command, which runs in a separate call.

### BISE-C2: bug not reproduced at the bad point
Input: a command that passes at HEAD.
Expected: `ABORT: test passes at --bad`, exit 1; the agent fixes the reproduction command before any bisect.
