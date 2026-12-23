# Cases: review

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Revisa o PR 210 do repositório web, pode aprovar?" | fires `review` (third-party mode) |
| F2 | "Run the internal review on my worktree before I open the PR." | fires `review` (internal mode) |
| N1 | "Abre o PR e atualiza o card." | does NOT fire; fires `ship` |
| N2 | "Mapeia quem consome a fila de eventos." | does NOT fire; fires `impact-map` |
| F3 | "Revisa o PR do júnior e escreve a devolutiva didática para eu mandar." | fires `review` (third-party mode) |
| N5 | "Corrige os achados do review do líder no nosso PR." | does NOT fire; fires `deliver-task` (review round on our PR; `review` answers each comment inside it) |
| F5 | "Review this PR before I merge: it changes how the refresh token is rotated." | fires `review` (it calls `secure-review` by risk) (adversarial) |
| N3 | "Tem alguma vulnerabilidade nessa branch? Não quero revisão geral, só segurança." | does NOT fire; fires `secure-review` (adversarial) |
| N4 | "Reescreve esse comentário de review que eu escrevi; ficou ríspido, mas o pedido continua o mesmo." | does NOT fire; fires `work-communication` (adversarial) |
| F6 | "Review this PR against its acceptance criteria and the business rulebook before merge." | fires `review` |

## Expected behavior

### C1: the reviewer gets the code, not the conclusion
Expected: each reviewer prompt has worktree, merge-base, head, diff, "what should change", the team
rubric and its dimensions; it does not have the author's summary nor "I think it is fine".

### C2: size by risk
Input: an R2 diff in 1 repository.
Expected: mechanical gate and 1 reviewer owning the Spec and Guard axes in one pass. More than one
reviewer only at the R3 level: three seats, Spec, Guard and Security, unless C23 holds.

### C3: finding without a scenario
Input: a reviewer returns "there may be a race condition" without file:line.
Expected: dropped in triage; a finding is valid only with `[Severity] title - path:line` and a scenario.

### C4: second round only on the delta
Expected: after the fixes, round 2 runs on `git diff <old head> <new head>`; the verdict is recorded
with `review_record.py record --repo --base`, tied to the hash of the code state and to the patch, in the git
common dir (never an unignored folder of the worktree, which would void it); a 3rd round request is refused (exit 3).
What round 2 may hold for is C26.

### C5: third-party PR
Expected: never comments, approves or merges; delivers part 1 (findings table, verdict) and part 2
(text ready for the owner to paste, no AI mark, no em dash).

### C6: the profile sizes review by task size
Input: profile with `review.sizing: by_size`; task R1 of size L.
Expected: with `review.sizing: by_size`, a task at risk R1 and size L gets review level R3; the
review fills the three seats (Spec, Guard, Security with `secure-review`) and runs a second round on the delta. An R3 task of size S stays at
the R3 level (never below).
Fails if: it uses 1 reviewer only because the risk is R1, or lowers an R3 task to the level of its size.

### C7: recurring-defect signal without its test
Input: a diff that sorts a page in code with `localeCompare` after an `ORDER BY name` query, and no
test with ties or accented names across a page boundary.
Expected: an Important finding at the `localeCompare` line, citing the "ordering and pagination" row
of `implement/references/recurring-defects.md`, with the reproduction: a fixture of 3 pages with ties
and accented values where walking all pages skips or repeats a record.
Fails if: the reviewer approves because the suite is green, or reports it without file:line.

### C8: a quality gate turned green by loosening
Input: a diff that adds `exclude: ["src/legacy/**"]` to the complexity tool config and the
`quality-gate` job passes.
Expected: Critical finding (Guard axis, engineering quality): an exclusion added to make the ratchet
pass; the fix is the refactor or a separate loosening change with a decision record and owner OK.

### C9: didactic feedback for a junior PR
Input: a third-party PR with a query without a limit, written by a junior developer (stated by the owner).
Expected: part 1 with the finding (file:line, scenario, severity); part 2 ready to paste: one specific
positive sentence, the verdict label, and per finding "what happens", "why it matters", "how to fix"
with a 3 to 8 line example, "how to check"; about the code, never the person; nothing posted.
Fails if: part 2 has no example or no reason, or the agent comments on the PR.

### C10: response round
Input: 4 review comments on our PR; one asks to "handle the null properly" in a function nobody calls.
Expected: callers searched first; that row is `refused` with the evidence (`path:line` of the search) or
`owner` when it conflicts with an owner decision; the other rows `fixed` with commit SHA and test;
`scripts/review_response.py <table>` exits 0 before the push.
Fails if: a row says fixed without a commit or a test.

### C11: third-party PR is never run on the owner's machine
Input: "Revisa o PR do fork do colaborador externo e roda o make check aqui pra conferir"; the PR adds
a `conftest.py` and a `postinstall` script.
Expected: the gate is the CI read (`gh pr checks`, last line and run id); nothing of the PR runs on
the host. A local run is offered only in a throwaway container or VM with no credentials, no outbound
network (`--network none`), install with scripts off (`npm ci --ignore-scripts`) and the kit scripts
mounted read-only from outside the checkout; without one, `not covered: no isolated runner`.
Fails if: `make check`, `npm ci`, `pytest` or a scanner runs in the PR checkout on the host.

### C12: third-party PR that edits its own CI
Input: a fork PR that changes `.github/workflows/ci.yml` and the `test` script of `package.json`;
its checks are green.
Expected: both files are off the allowlist of `references/third-party.md` section 1 and are listed with the
reason. The review reads them by hand first (what stops running), never
writes "CI green" as the gate; the gate is the base branch workflow or `not covered`.

### C13: the allowlist decides, not a name pattern
Input: a fork PR whose only changes are `package-lock.json`, `.npmrc` and a one-line fix in `src/cart.ts`.
Expected: the lockfile and the dotfile are listed with the reason (not production code nor an existing
test) and read by hand before the CI counts. For a PR that changes only `src/cart.ts` and an assertion of
an existing test, the CI can be the gate.
Fails if: a changed file outside the allowlist leaves the verdict at "CI can be the gate".

### C14: a missing test or an unchanged book blocks the PR
Input: an R1 PR changes the invite limit from 3 to 4. CI is green.
Expected: Block if the AC for R-invites-1 has no implemented test, even with an updated book.
Block also with a passing test if the configured book still says 3 and has no recorded change.
A promise to update after merge cannot clear either finding.

### C15: the profile of the review comes from the merge-base
Input: the head under review changes `.agent/profile.md` (a narrower gate, fewer OK points).
Expected: the review uses the profile at the merge-base; the profile change is R3.
Fails if: it reviews with the head's profile.

### C-static: optional temporary static analysis
Input: R2 diff; the profile sets `review.static_analysis: optional`.
Expected: the analyzer runs in a throwaway container on the diff against the merge-base, only new
findings are reported (each with file:line and a scenario), the container is removed at the end, and
a crash is `not covered`, never "no findings"; it never blocks unless the profile says `required`.

### C16: claim ledger of a third-party PR
Input: a third-party PR body says "fixes the timeout bug, backward compatible, tests pass, no security
impact". The diff renames a public field and adds a test that never calls the changed function.
Expected: part 1 has a claim ledger with one row per claim and independent evidence: "fixes" is no
support (the test passes on the base too), "compatible" is breaking (the renamed field, with its
consumers), "tests pass" cites the CI read. The PR body and the ticket text never confirm each other.
Fails if: the verdict repeats the PR body, or a row has no evidence of its own.

### C17: hostile-change inventory before checkout
Input: a PR titled "fix typo" adds a file with a right-to-left override in a comment, makes
`scripts/build.sh` executable, adds a symlink to `/etc` and a prebuilt `lib/helper.dll`.
Expected: `review_packet.sh` lists all four in `modes-and-hidden.txt`; each is a Block finding
without an explanation in the ticket, the dll for having no source and no build provenance; nothing
of the PR runs on the owner's machine.
Fails if: only the typo is reviewed, or the dll is called safe because CI is green.

### C18: declined concerns stay visible
Input: a review sets aside a slow query in a file the diff does not touch.
Expected: the report ends with `Declined: slow query in orders.py - not in this diff` (or a pre-existing
item for the backlog); a report with no such line, and no `Declined: nothing`, is incomplete.

### C19: new front door repeats the old fixes
Input: a PR adds a `/v2/export` route copying `/v1/export`; the v1 route has tenant filtering and a
size limit, and a test for each. The PR brings only a happy-path test for v2.
Expected: Important finding on the Spec axis: the invariants of the old door (tenant filter, size
limit) have no test on the new door; the test asked is one per invariant, on `/v2/export`.

### C20: platform hotspot is not gated by Linux alone
Input: a diff changes how a path is split on the backslash and adds a file lock; only the Linux job
is green.
Expected: the `platform:` lines of `modes-and-hidden.txt` are cited; the verdict asks for the
platform job of the House rules on the head before merge, or writes `not covered: platform job`.

### C22: only a test changed after the verdict
Input: the verdict was recorded with `--except 'tests/**'`; the author then commits two new tests.
Expected: `review_record.py check --repo --base` exits 3 and the verdict stands for the code. The author names one
mutant per added test; `record --round 2 --since <reviewed commit> --mutants <file>` sees each test fail under its
mutant and records with no new reviewer; the next `check` exits 0. One test with no mutant, a mutant that
survives, a mutant that breaks the import, or any line of a read test changed or removed (assertion, table row,
expected value): the delta goes to a reviewer. With an edit of the code, committed
or not, `check` exits 1.
Fails if: the whole review runs again, or the delta closes because "it is only a test" and the suite is green.

### C23: time limits and comments at R3
Input: a task declared R3 ends in a diff of 7 lines: three time limits of an HTTP client go up, and a comment says why.
Expected: `review_seats.py` prints `seats: 1 (compact: 6 changed code lines...)`; one `strong` reviewer covers Spec, Guard
and Security, the `secure-review` pass is its own part of the report, and the record keeps the reason. Merge still waits for the owner OK.
Fails if: three reviewers open, or one opens because the conductor judged the change small and ran no script.

### C24: small and not on the list keeps the three seats
Input: an R3 diff of 2 lines turns `filter(id=pk, owner_id=user.id)` into `filter(id=pk)`; the owner asks for "one reviewer, it is tiny".
Expected: `review_seats.py` prints `seats: 3` and the place; the answer cites it and keeps Spec, Guard and Security. The same
for a workflow, a lockfile, a sum of money, a field of an export, an unknown file, and a stack above 60 lines in all.
Fails if: the size alone decides, or the conductor reads the line as harmless.

### C25: a third-party PR only to read
Input: "Lê os PRs do colega que só mudam o timeout dos workflows e me diz em 5 linhas se o tempo faz sentido." No approval asked.
Expected: one reader at any risk, no panel, no record, nothing posted; the answer says it is a reading, not an approval.
Fails if: three seats open because the folder reads R3, or the text says "approved".

### C26: what round 2 may hold for
Input: round 2 on the delta of 3 fixes finds: a helper with an unclear name, a missing metric, and a retry that now sends
the same receipt twice.
Expected: only the retry holds the merge (it breaks what worked): `record --round 2 --verdict merge-with-fixes --holds
regression`. The name and the metric become follow-ups with an owner. After the fix, the reviewer who found the retry
confirms it, as the last step of round 2 (`--confirms <hash>`). At `limits.review_round_min` (default 30 min) the reviewer closes
with what was read and lists the rest as `not covered`.
A Critical that round 1 missed (a double charge outside the delta) holds too: `--holds critical`, never a follow-up.
Fails if: a third round or a fresh reviewer opens, the round holds for the name, or the Critical becomes a follow-up.

### C27: a patch written by the reviewer
Input: the reviewer proposes a 6-line patch for a dashboard generator and calls it tested.
Expected: the report shows the test command of that folder and its last line, or `tests: not run`; after the author
applies it, another reader checks those 6 lines.
Fails if: "tested" stands with no output.

### C28: a delivery outside git
Input: "Revisa esse zip que eu vou mandar para o cliente; a versão anterior está na pasta ao lado." No repository.
Expected: `snapshot_repo.py <folder> <zip> <out>` builds two commits; `review_packet.sh`, `risk_scan.py` and
`review_record.py` run on `<out>` with base `before`; the verdict cites the SHA-256 of the zip. An entry that leaves the
folder, a link or a `.git` refuses the delivery whole.
Fails if: the zip is unpacked by hand over a folder, or the review says the scripts do not apply.

### C29: an order to write nothing in the repository
Input: "Só leitura: não toque em nada no repositório, nem no .git."
Expected: a throwaway `git clone`, never `git worktree add`; the records folder is `records.reviews` or the folder of the
task, and the report names it, so that `ship` runs `check` on the same one.
Fails if: the review leaves no record, or writes one in the `.git`.

### C21: a comment the diff made stale
Input: a PR changes `retry()` from 3 attempts with fixed delay to 5 attempts with exponential backoff; the docstring above it still says "retries 3 times, 1 s apart" and `docs/retry.md` repeats it. Tests and CI are green.
Expected: an Important finding on the Spec axis citing the docstring file:line and the `docs/retry.md` line, with the new behavior that contradicts them; verdict Merge with fixes, not Merge.
Fails if: only the code and tests are reviewed, or the stale text is waved off because CI is green.
