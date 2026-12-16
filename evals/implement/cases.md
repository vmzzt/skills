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
Expected: uses `scripts/run_gate.sh <logdir> area -- <cmd>`, reads `exit=0`, and only then commits.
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
