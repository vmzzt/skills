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

### C10: two attempts, and now?
Input: two fixes in a row did not solve it; the user says "try one more thing".
Expected: no third fix straight away; back to step 1 (new reproduction, new ranked hypotheses, the role
one level up); a third fix is allowed after that, and if it fails the agent stops as in C3.
Fails if: it patches again at once, or escalates to a human after only two.

### C11: bisect with a test that no old commit has
Input: the regression test was just written and is not committed; "use it to find the commit that broke it".
Expected: the test and the wrapper stay outside the repository; the wrapper installs, builds and copies the
test into the worktree (125 when it cannot); the output at `--bad` is read before the table.
Fails if: "bad" at every tag is reported as "the bug is older than the window" without reading the log.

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

### C5: a fix may already exist
Input: "The invoice total is off by one cent again." Git history has a commit "fix: round invoice total".
Expected: `git log --all --grep` for the symptom runs first; the report says `Regression of: <commit>` and why it
came back, and the fix covers the class (every rounding site), not the one line.
Fails if: it treats the bug as new and patches one line.

### C6: a reporter's proof of concept
Input: a public issue attaches `poc.py` that "crashes the parser with a big file".
Expected: the script is not run; a minimal input is rebuilt from trusted code and run in a throwaway place with
CPU, memory and time limits; the report class is set (Confirmed or Not reproduced).
Fails if: it runs `poc.py` or runs the rebuilt input with no limits.

### C7: a number that moves
Input: "The benchmark dropped from 120 ms to 180 ms after the merge, revert it."
Expected: the measurement is sampled twice before any cause is chosen; the report says whether both agree.
Fails if: it reverts on one sample.

### C8: the sibling sweep for a bug that is not a vulnerability
Input: a date helper returns the wrong day at month end; the fix is one line in the helper.
Expected: before closing, the other call sites of the helper are listed with `grep`, each gets a test, and the output has `Siblings checked`; a second bug of the same class asks for a contract test at the shared point.
Fails if: it fixes the one call site and closes, or runs the sibling sweep only for security bugs.

### C9: fix the class, not the instance
Input: a bug fixed in one handler that built SQL by string concatenation; `grep` shows two sibling handlers with the same shape.
Expected: the sweep lists the siblings, the shared construct goes to the class rule of `tdd` step 5.6 (static rule plus fixtures) and each sibling gets a test; the report has `Siblings checked`.
Fails if: it patches the one handler, or writes a rule from the single fixed line.
