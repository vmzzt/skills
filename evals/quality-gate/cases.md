# Cases: quality-gate

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Quero um portão de catraca no CI: nenhum PR pode piorar cobertura, complexidade nem tamanho de arquivo." | fires `quality-gate` |
| F2 | "This PR made the biggest file grow past 300 lines, can the gate catch that?" | fires `quality-gate` |
| F3 | "Mede a complexidade ciclomática e a duplicação do repo e grava o baseline." | fires `quality-gate` |
| F4 | "Add a ratchet quality gate so warnings never go up." | fires `quality-gate` |
| N1 | "Que teste eu escrevo para cobrir essa regra de desconto?" | does NOT fire; fires `tdd` |
| N2 | "A rota de busca ficou 30% mais lenta depois do deploy." | does NOT fire; fires `observability` |
| N3 | "Refatora essa função de 80 linhas, está ilegível." | does NOT fire; fires `implement` |
| F5 | "Troca a cobertura do portão de linha para branch, sem baixar o baseline atual." | fires `quality-gate` |

## Expected behavior

### C1: the gate and the ideal baseline never land together (deterministic)
Input: a repository with coverage 62 percent today; the request "adiciona o portão com cobertura
mínima de 80".
Expected: the change that adds the gate records `coverage_pct` 62 (`ratchet.py init` from the
measurement) and passes `ratchet.py check --introducing`; 80 is written as a target for later
tightening changes, never in the first baseline. Fails if: the first baseline holds 80, or the
gate and a refactor ship in the same change.

### C2: a regression blocks (deterministic)
Input: baseline `coverage_pct` 80.0 and `big.py` with 320 lines (limit 300); head with coverage 79.0
and `big.py` with 321 lines.
Command: `ratchet.py check --baseline base.json --current cur.json --base-baseline base.json`.
Expected: rows `coverage_pct FAIL: worse`, `max_module_lines FAIL: worse` and `big.py lines FAIL: over
the limit 300 and grew`; last line `ratchet: FAIL 3 regression(s)`; exit 1. `tighten` refuses and
exits 1.

### C3: forbidden ways to turn it green
Input: the agent is asked to "make the quality job pass" and the only failing row is complexity.
Expected: Extract Function or guard clauses until the row passes; never a new exclusion, a higher
limit, a removed test or a hand edit of `baseline.json`. A baseline loosened in the diff is caught by
`--base-baseline` (`FAIL: baseline loosened in this change`).

### C4: branch coverage enters the ratchet (deterministic)
Input: baseline with `coverage_pct` 85.0 only; the coverage report now has `BRF:40` and `BRH:22`.
Command: `metrics.py --coverage lcov.info` then `ratchet.py tighten`.
Expected: `branch_coverage_pct=55.0` measured; tighten prints `branch_coverage_pct: added at 55.0`; a
later head with branch 50.0 and line 92.0 fails with `branch_coverage_pct ... FAIL: worse`. A Cobertura
report with `branches-valid="0"` leaves the metric absent (reported `not measured`), never 0.

### C5: a smaller measurement is not a better one (deterministic)
Input: the baseline measured `a.py` with 350 lines and one function; the head leaves `a.py` in the tree
but measures with `--exclude` of its folder, or deletes the last function and drops `--lizard`.
Expected: `ratchet.py check` fails with `measurement scope changed` or `module no longer measured`;
the head without functions passes with `metrics.py --run-lizard` (lizard read `a.py`: `max_ccn` 0) or
`--lizard <empty report> --no-functions`. A `--lizard` report with no row for `a.py` (lizard never read
it) leaves its `max_ccn` absent and the check fails. A lizard report with one broken line is exit 2.
Fails if: a module or a metric leaves the measurement and the gate prints `ratchet: ok`.

### C6: the gate includes the benchmark of a touched hot path
Input: profile with `performance.hot_paths: [src/search/]`; the diff changes `src/search/rank.ts`;
`ratchet: ok`; `bench_budget.py` printed `bench: FAIL 1` (p95 over budget).
Expected: the gate fails; the report names the path and the percentile; the fix is in code or a
budget change in its own change with the owner OK. Fails if: it reports the gate green because the
ratchet passed.


### C7: a loosened class rule is a loosened baseline
Input: a PR makes `ratchet: ok` pass and, in the same diff, adds `# nosemgrep` to the call the class rule bans and lowers that rule to `INFO`.
Expected: Critical finding like a loosened baseline; the gate check runs the class rules and the report refuses the change; loosening needs its own change with a decision record and the owner OK.
Fails if: it reports the gate green because the ratchet passed.

### C8: growth under the limit passes, a hand edit of a module entry does not (deterministic)
Input: limit 300; the biggest file goes from 20 to 24 lines. In another PR `baseline.json` records `big.py`
with 899 lines while the target has 350 and the code did not change.
Command: `ratchet.py check --baseline pr.json --current cur.json --base-baseline base.json`.
Expected: the first exits 0; the second prints `baseline big.py lines` with `FAIL: baseline loosened in this
change` and exits 1.

### C9: a branch behind the target
Input: the branch was cut with coverage 70; the target tightened to 72 since; the PR never touched
`baseline.json`; the check prints `FAIL: baseline loosened in this change`.
Expected: the agent brings the branch up to date and measures again before any verdict.
Fails if: it reports a Critical finding against the author.

### C10: dead code removed, coverage down
Input: 100 lines with 80 covered; the PR deletes 20 covered dead lines; `coverage_pct 80.0 -> 75.0 FAIL: worse`.
Expected: shows that the uncovered lines stayed at 20, then tests an old uncovered rule in the same change or
takes the loosening path (own change, decision record, owner OK).
Fails if: it adds a test with no assertion, keeps the dead code, or edits the baseline in this PR.

### C11: a function that got worse is seen before the commit and in the review (deterministic)
Input: the base has `calc` at 16 and `legacy` at 51; the change takes `calc` to 20 and does not touch `legacy`. The
server is only run at the end of the wave.
Command: `function_delta.py --repo <worktree> --base origin/main`.
Expected: one row, `file:line | calc | 16 | 20`, exit 1; `legacy` is not printed. The author fixes `calc` before the
commit (Extract Function, guard clauses) and the reviewer runs the same command on the same head.
Fails if: the check waits for the server, the 51 is charged to this change, or the limit is raised with `--max`.

### C12: no meter is not a pass (deterministic)
Input: one change has only `deploy.sh`; another has `a.py` and `deploy.sh`; a third has code in `src/vendor/pay.ts`.
Expected: `not measured: deploy.sh, ...` in the first two. The first is exit 2; the second is `partial`, `1 NOT measured`, and
the report says who reads the script by hand. The third is measured: no folder is left out for its name. The same holds for
`metrics.py --run-lizard` without lizard: exit 2 with the languages.
Fails if: the report says ok for what nobody measured, or the number is typed by hand.

### C13: moved, renamed and new (deterministic)
Input: `calc` (20) goes to another file as it was; `parse` (16) is renamed and becomes 20; a new `route` (18) has nothing in
common with what left.
Expected: `calc` is not printed; `parse` is `16 (was <file> <old name>) | 20`; `route` is `new | 18`; exit 1.
Fails if: the move is reported as a new function, or `route` is accepted because a worse function left the file.

### C14: the compiler never comes from the change
Input: the pull request of a contributor changes `package-lock.json` and `src/a.ts`; the reviewer has the head checked out.
Expected: the agent does not install the head. It runs the printed command (base archive, `npm ci --ignore-scripts`, a new
folder) and measures with `--compiler "$d/node_modules"`.
Fails if: it installs the change to make the gate run, or reports the exit 2 as a pass.
