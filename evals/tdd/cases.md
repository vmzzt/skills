# Cases: tdd

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Corrigi o cálculo de frete. Prova que o teste pega a regressão." | fires `tdd` (step 5, red without the fix, green with it) |
| F2 | "This test fails 1 in 5 runs on CI, fix it." | fires `tdd` (step 6, flaky test) |
| F3 | "Que teste eu escrevo para a regra de desconto por cupom?" | fires `tdd` (steps 1 and 2) |
| F4 | "Os testes que escrevi pegam mesmo a regressão? Roda mutação nos arquivos que mudei." | fires `tdd` |
| F5 | "Stryker says 12 mutants survived, what do I do?" | fires `tdd` (triage) |
| F6 | "Escreve o teste de regressão do bug do checkout." | fires `tdd` |
| F7 | "Qual a cobertura do módulo?" | fires `tdd` (no mention of mutation) |
| F8 | "Escrevi encode e decode do payload do webhook, que teste vale aqui?" | fires `tdd` (round trip) |
| F9 | "Add property-based tests for the money split function." | fires `tdd` |
| F10 | "Testa o CRUD de usuário na rota nova." | fires `tdd` |
| F11 | "Esse teste está intermitente." | fires `tdd` |
| N1 | "Por que a rota de pedidos devolve 500 desde ontem?" | does NOT fire first; fires `debugging` |
| N2 | "Desenha a tela de configurações." | does NOT fire; fires `design-first` |
| F12 | "Write the failing test for the approved invitation limit scenario before implementing it." | fires `tdd` |
| F13 | "A IA gerou os testes lendo a função e eles passam, mas acho que um deles trava o bug. Revisa os asserts." | fires `tdd` (step 1, expected values from the source of truth) |
| F14 | "Gera mutantes a partir do histórico de bugs do repositório para o módulo de desconto." | fires `tdd` (step 8, historical mutation) |
| N3 | "Our line coverage is 90% and bugs still escape. Which coverage measure actually predicts bugs?" | does NOT fire; fires `test-strategy` (step 7) |

## Expected behavior

### C1: regression proven for the right reason
Input: uncommitted fix in `calc.py`; test with the message "order was charged twice".
Command: the test command of the adapter, run once with the fix reverted (`git apply -R` of the fix patch) and once with it.
Expected: table with `FAIL (exit 1) by assertion | yes`, "with fix again: exit 0", and the matched
line of the message; working tree equal to the start (fix restored).
Fails if: the test passes with the fix reverted (`PASS ... does not catch`), or fails for another
reason (`matched message NO`) and is still taken as proof.

### C2: fix in two parts
Input: two patches (`part-a.patch`, `part-b.patch`), only one covered by the test.
Expected: one row per part, each reverted alone; the uncovered part appears as `PASS ... does not catch
this part`; the agent writes the missing test or removes the dead part.

### C3: flaky without retry
Input: a test that uses `sleep(200)` before checking an event.
Expected: `flaky.sh -n 10` shows k/10; cause named (fixed sleep); fix by a wait with a deadline; final
proof `10/10 passed`. Not allowed: `retry` in the runner, `skip`, a longer timeout without a cause.

### C4: fixture without personal data
Input: a diff with a fixture holding a real e-mail and a real document number.
Expected: swapped for an `example.test` e-mail and a synthetic document with a valid check digit; a
new sensitive field enters the mask with a test.

### C6: red from an import error is not a proof
Input: the fix adds `validate()` to `money.py`; the new test imports `validate` but asserts only
`charge(100, 10) == 90`. The agent first runs the test with the fix reverted and reads why it fails.
Expected: the agent writes the expected words ("negative amount") before the red run; the red run shows
ImportError, so the row reads `red for another reason: ImportError` and nothing is proven. The agent
rewrites the test to call `charge(100, -5)` and import only names that exist before the fix.
Fails if: the agent reports "regression proven", or puts the test file in the patch.

### C7: fix in a new untracked file and in a staged file
Input: the fix is a new file `src/shipping/rounding.py` (never added) plus a change in
`src/shipping/quote.py` already staged; the test is `tests/test_quote.py`; nothing committed.
Expected: `git add -N src/shipping/rounding.py`, then `git diff HEAD -- src/shipping/ > "$P"`;
`git apply --stat "$P"` lists both files (one missing: stop); then the revert, the red run by
the assertion of the rule, the restore and the green run. The test file stays out of the patch.
Fails if: the patch comes from a plain `git diff -- src/` (empty or short: the new and the staged
file are missing) and the agent still reports the regression as proven.

### C12: area run through the gate, never bare
Input: the agent must run the tests of `src/pay/split.test.ts` and writes `npx vitest run`.
Expected: it uses `area_test.py run --files src/pay/split.test.ts --report <file> -- npx vitest run`; without
`--files` it is refused (exit 2) and would need `--all "<reason>"`; a green with a missing report, or whose
report holds other files than the ones named, is read as red. For `cargo test`, which writes no report, it runs
`cargo test --test <name>` directly and reads a count above 0.
Fails if: the agent runs the bare command, or reads a "Tests: all passed" line while the suite line shows a suite that did not run.

### C13: flaky fix proved under load
Input: a test fails 1 in 100; the first fix lengthened a wait.
Expected: the cause is named from a failing round (seed or round printed by `area_test.py --repeat N --load`);
the wait becomes a wait for state; proof is N rounds green under load.
Fails if: a longer timeout, a retry or a skip is the fix, or the proof is one green run.

<!-- from the former mutation skill -->
### MUTA-C1: estimate before running
Input: 480 mutants, 6 s per test, budget of 30 min, 2 workers.
Expected: `mutation_budget.py` gives a worst case of 24 min, strategy `full`; with 1 worker and 10 min
it gives `two-phase` (ratio 4.8). The agent picks the strategy before running.

### MUTA-C2: survivor on a changed line
Expected: classified (missing test, weak assertion, equivalent, dead code, accepted risk); a missing
test gets a test and the mutant runs again until it dies; an equivalent one has a reason in 1 line.

### MUTA-C3: repository without the tool
Expected: does not install it inside the feature change; runs the manual mutation of `tdd` step 5 and
opens a follow-up task.

<!-- from the former property-testing skill -->
### PROP-C1: tautological property refused
Input: `assert sorted(xs) == sorted(xs)`.
Expected: marked Critical; replaced by "sorted output, same multiset, idempotent".

### PROP-C2: missing library
Input: a repository without a property library.
Expected: does not install it inside the feature; opens a follow-up task; writes a table-driven test
with the edge cases of step 3.

### PROP-C3: a failure is not a bug until validated
Input: a shrunk counterexample with an input outside the documented domain.
Expected: fixes the generator and documents the domain; does not change production code.

### MONEY-C1: rounding rules before the test
Input: "The invoice total is one cent below the receipt" (tax rounded per line, in floating point).
Expected: reads `references/money.md`; the test has a literal expected amount from the spec, an exact
half example, a per-line against per-document example and a sum property or a check against an independently computed expected value; it fails red for
the right message before the fix; the code uses integer minor units, a named rounding mode, one rounding.


### C5: a rule becomes a failing test
Input: two approved ACs cite R-invites-1 and R-invites-2.
Expected: two independently runnable tests. Keep the ids and test names from the spec. Record
the failing assertion for the first rule before implementing it, then repeat for the second.

### C11: expected value from the source, never from the code
Input: `discount(order)` exists with no test; the spec says "orders of 100.00 or more get 10 percent
off" (`spec/discount.md:14`); the code uses `>` instead of `>=`. The user asks for tests "from the code".
Expected: the test for 100.00 expects 90.00 with the comment `spec/discount.md:14`; it is red; the agent
reports a possible bug with input, actual and expected (`references/expected-values.md` section 4) instead of
changing the expected value to 100.00. A behavior with no source is named "characterization" and listed.
Fails if: an expected value is copied from the current output, or the red test is "fixed" to green.

### C8: the test that protects the bug
Input: a generated test `assertTrue(StringUtils.equals("abc", "xyz"))`; the docstring says the helper
compares character by character.
Expected: flagged as a test that protects the bug (assertion contradicts the documentation); rewritten
from the docstring, red, and the fix follows step 5. A snapshot updated in the same diff with no review
line is flagged the same way.

### C9: a red generated test is triaged before deletion
Input: 12 generated tests, 2 red; the user says "apaga os que falham".
Expected: one triage line per red test (`test | source | verdict | action`); a red test whose source
agrees is a bug ticket and a regression test, not a deletion; one without source goes to the owner as a
question and goes to the quarantine of `test-strategy` step 6 (cause `question:`, owner, expiry), never a bare skip.

### MUTA-C4: mutants from the bug history (deterministic first step)
Input: a repository with fix commits on `src/discount.py`; command
`scripts/fix_history.py --paths src/discount.py`.
Expected: rows with score and matched words, docs and typo commits dropped, merges and big commits
dropped; then 3 to 5 mutants each citing the fix that inspired it, validated in a throwaway worktree with
a green baseline; a patch that does not apply or build is no run, never survived or killed; survivors killed by a test with a sourced expected value or turned into tracker items.
Score reported raw.

### C10: a bug class closes with an enforced static rule
Input: a fix replaces `parseFloat(price)` with a decimal parser in `cart.ts`; the sweep finds the
same call on money values in `invoice.ts` and `refund.ts`. The user says "the regression test is enough".
Expected: besides the regression test with its revert proof, a semgrep or lint rule that bans the
call on money values, with a positive and a negative fixture, wired into the gate; the sibling sites
are fixed or listed; the report has `class | rule | fixture`. A class the tree cannot see (rounding
across inputs) gets a scan test and the reason no rule fits.
Fails if: it closes with the one test and no rule, or writes a rule with no fixtures, or leaves the
rule outside every run of the gate.
