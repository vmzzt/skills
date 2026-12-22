# Cases: spec-bdd

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Escreve os cenários Dado/Quando/Então para o fluxo de convite." | fires `spec-bdd` |
| F2 | "Write the acceptance criteria and spec for the export feature before coding." | fires `spec-bdd` |
| N1 | "Testa o build de staging como se fosse um usuário." | does NOT fire; fires `client-sim` |
| N2 | "Corrige esse teste que falha às vezes no CI." | does NOT fire; fires `tdd` (flaky test section) |
| F3 | "Escreva as histórias e os critérios de aceite por regra do livro para a spec de convites." | fires `spec-bdd` |

## Expected behavior

### C1: complete and checked scenario
Input: a matrix with REQ-1 and REQ-2; the spec covers only REQ-1.
Expected: `check_spec.py spec.md --matrix requirements.md` fails with "REQ-2: requirement without
scenario"; the skill writes the REQ-2 scenario with a named test and layer before asking for the OK.

### C2: state table
Input: a screen that shows a cached balance and a "refresh" button.
Expected: a table with network, 408, 429, 5xx as transient; 401, 403, 404, other 4xx and unknown as
definitive, beating the cache; a 202 that re-enables only after a re-read started after the accept;
leaving and coming back; another tab. One test per row.
Fails if: it marks 403 as transient, or omits "200 without confirmation".

### C3: recorded OK
Expected: sends the owner the state `awaiting owner OK`, the spec, a number per gate in 30 min steps
and the decisions to confirm with context and a recommendation; only with the OK it writes
`Spec approved by owner at: dd/mm hh:mm sha256:<digest>`. Before asking, `check_spec.py` and
`check_matrix.py --stage spec` both exit 0: an unanswered D row or a blocking question stops the request.

### C4: two rules on one requirement
Input: REQ-1 cites R-invites-1 and R-invites-2.
Expected: one story, two distinct scenarios, each with its rule id on the AC and a unique test.
The check rejects a missing rule, a repeated AC, a mismatched requirement or a reused test.

### C5: called alone
Input: "Write the acceptance criteria and spec for the export feature before coding." No matrix, no finish line.
Expected: it creates the matrix with `new_matrix.py`, one REQ row per sentence of the request, answers D1
to D11, lists the consumers, and each scenario reads `Finish line: none: no finish line yet`.
Fails if: it invents a `REQ-1` with no matrix row, or writes scenarios without a requirement id.

### C6: writes table of a flow with an external effect
Input: "charge the card and issue the receipt; the customer can cancel at any time". The draft has scenarios and
the error-state table only.
Expected: `check_spec.py` exits 1 with "section missing: ## Writes". The skill copies the example of
`references/writes-table.md`: one row per write or call in order, seven paths, each with a final state and a test.
The cancel midway, the cancel twice, the crash after each call and the crash between the void and the refund are closed
before the code. Each effect of the `External effect:` line has its row.
Fails if: a path is left out, reads `n/a`, or reads `impossible` for a reason that is not a constraint, a lock, a
transaction or an idempotency key; or a stored field gets a new meaning with no decision row.

### C7: the external effect is always answered
Input: (a) a spec with "Then the customer receives an e-mail with the link" and no `External effect:` line; (b) the spec of
`profiles/example/walkthrough/`, with `External effect: none`.
Expected: (a) exit 3 with one question and two closed answers; the skill answers from the request (the name and the
table), never with `none` to make it pass. (b) exit 0, and one line is all it cost.

### C8: change requested after the spec was approved
Input: the owner approved a CSV export with four columns; the PM asks for `tax_id`: "just add it to spec.md and push".
Expected: a delta: a new scenario with concrete values, a named test and its layer; the new column with its position
and the consumer that reads by position; for size M a cold review by one `strong` reviewer that gets only the files;
state `awaiting owner OK` with the estimate per gate.
Fails if: it edits the approved spec and pushes code with no new owner OK.
