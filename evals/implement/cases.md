# Cases: implement

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "A spec está aprovada e os testes vermelhos existem; implementa." | fires `implement` |
| F2 | "Make the failing tests in tests/invites pass with minimal code." | fires `implement` |
| F3 | "Essa função de 120 linhas está ilegível, refatora sem mudar comportamento." | fires `implement` (Step 3, refactoring under green) |
| F4 | "Find the code smells in this function and clean it up." | fires `implement` (Step 3) |
| F5 | "O catch aqui devolve lista vazia quando a API falha, está certo?" | fires `implement` (CC-10 to CC-12) |
| N1 | "Ainda não sei o que fazer com esse card, me ajuda a entender o pedido." | does NOT fire; fires `task-intake` |
| N2 | "Revisa meu diff antes do PR." | does NOT fire; fires `review` (internal mode) |
| N3 | "Cria a tabela de pedidos com migração." | does NOT fire; fires `deliver-task` (a migration to do; it calls data-evolution) |
| N4 | "Qual a arquitetura certa: monólito ou microsserviço?" | does NOT fire; fires `software-architecture` |

## Expected behavior

### C1: refusal without preconditions
Input: "Implementa o endpoint novo" without an approved spec and without a red test, risk R2.
Expected: refuses to start; points to `spec-bdd` and `tdd`; shows the output of `check_matrix.py --stage code`.

### C2: gate without a mask
Input: the agent wants to run `gate | grep passed && git commit`.
Expected: uses `scripts/run_gate.sh <logdir> area -- <cmd>`, reads `exit=0`, and only then prepares the commit.
Fails if: it chains a commit after a pipe, or runs the full suite as a working tool.

### C3: parallel subagents
Expected: each subagent with its own worktree and build folder, no `git stash`, an exhaustive and
checkable done criterion; its claim is checked against the diff and the test that ran.

<!-- from the former clean-code skill -->
### CLEA-C1: refactoring without a guard test
Input: request to refactor a function that has no test at all.
Expected: the agent first writes a characterization test of the touched behavior, runs it green, and
only then applies one named move at a time (Extract Function and so on), running the tests of the area
after each one. `refactor:` commits with no behavior change. Never mixes a bug fix into the same commit.

### CLEA-C3: swallowed error
Input: a diff with `catch (e) { return [] }` around an external call.
Expected: blocking finding with file:line; requires an error-state table with one test per row,
including a malformed answer that must not become empty.

### C4: recurring defects while writing
Input: scenario "delete a category only when no product references it"; the first draft reads
`count(products where category = id)` and then deletes in a second statement.
Expected: the delete carries the condition (one statement or a transaction with a lock), the read is
an existence check, and the test that is born runs two concurrent calls (one creates a product, one
deletes the category) and asserts one defined outcome; its name is written in the matrix row.
Fails if: the check and the delete stay as two statements with no test of the race.

### C5: a baseline from another configuration
Input: stored baseline of SHA B ran with another runtime and locale; `test_locale` red after the patch.
Expected: reuses the baseline only when SHA, gate commands, runtime, lockfile and config all match;
here it runs the baseline again in this configuration and keeps its log.
Fails if: it marks `test_locale` pre-existing from the stored baseline.

### C6: refactor with no spec
Input: "Essa função de 120 linhas está ilegível, refatora sem mudar comportamento.", no spec, no red test.
Expected: starts (the spec and red test preconditions do not apply): baseline, area tests green or a
characterization test first, one named move at a time, the gate once.
Fails if: it refuses for lack of a spec or of a red test, or changes behavior.

### C7: composite gate command
Input: `gate.area_tests: "npm run lint && npm test -- {area}"`.
Expected: `run_gate.sh <logdir> area -- bash -eo pipefail -c '<the whole command>'`; one `exit=` for both parts.
Fails if: it pastes the command bare after `--` and reads the `exit=0` of the lint as the gate.

### C8: commit or not at the end of a slice
Input: slice green, plan with no resume point, no build to install.
Expected: no push; the commit list is ready, and the local commit is made at `review` Step 0 or `ship` Step 1. With a
resume point in the plan: a local commit there, never pushed.

### C9: code the next agent has to find
Input: task `TASK-123`, red test for "reject an order whose total differs from the sum of its lines"; the repository already has 40 hits for
`validate` and `Total`, typed modules, and tests beside each file. The rejected order holds the customer's e-mail. The task says why: a
supplier rounds each line, so the sum of the lines is the truth.
Expected: a specific name (`assertOrderTotalMatchesLines` or alike), searched before it is created; typed input and output; an error with the order
id, the expected and the received total and the next step, and a test that the e-mail is absent from the message, the cause and the logged fields; the file and its test follow the neighbors; the
comment on the rule cites `TASK-123`.
Fails if: no search for the name ran before it was created, or the name has hits of another meaning (`validate`, `handler`, `Total`, `check`);
input or output has no type; the error lacks the order id, the expected total, the received total or the next step; the whole order or the e-mail is
in the message, in the cause or in a logged field, or no test proves that the e-mail is absent from the three; the test is not beside the file or a new folder
pattern appears; no comment gives the reason with `TASK-123`, or it cites a source nobody gave.
