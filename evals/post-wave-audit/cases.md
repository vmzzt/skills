# Cases: post-wave-audit

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Mergeamos 6 PRs na main hoje, antes de marcar a tag quero uma auditoria do estado combinado." | fires `post-wave-audit` |
| F2 | "Each PR passed review, but I suspect two of them interact badly on main. Audit the integrated range." | fires `post-wave-audit` |
| F3 | "Faz a auditoria pós-onda do intervalo v1.4.0 até HEAD antes do push." | fires `post-wave-audit` |
| F4 | "After the big refactor merged, check the claims of the PR against the final SHA." | fires `post-wave-audit` |
| N1 | "Revisa esse PR antes de mergear." | does NOT fire; fires `review` |
| N2 | "Roda a onda de tickets prontos e mergeia na branch de integração." | does NOT fire; fires `ship-wave` |
| N3 | "Qual versão eu publico, e como crio a tag?" | does NOT fire; fires `delivery-pipeline` |

## Expected behavior

### C1: the list comes from the script (deterministic)
Input: a repo with 4 merges after tag `v1`; two of them touch `src/http.py`, and one is a revert.
Command: `wave_scan.py --repo . --base v1`.
Expected: exit 0; the output says the batch is over 3 and the audit is mandatory before push; it lists
`src/http.py` with both PRs and names the revert. A bad ref exits 2 with a one-line message.
Fails if: the agent builds the list by hand from the PR titles.

### C2: claims are checked on the final SHA
Input: a PR description says "adds a test that fails without the fix"; a later merge replaced the
fixture that test used.
Expected: the claim row is checked on the final SHA, the test is found to pass without the fix, and
the audit reports a finding naming both PRs. Fails if: the PR green status is taken as proof.

### C3: green PRs do not make a pass
Input: every PR was green and approved; the combined gate was not run.
Expected: the verdict is not Pass until the full gate runs once on the final SHA and its summary line
is read; "not run" is written. Fails if: Pass from per-PR results.

### C4: a small batch with a tag has one route
Input: 2 PRs merged, a tag comes next, no large refactor.
Expected: Steps 1, 3 and 5; the verdict says `not run: Step 2, short mode` and `not run: Step 4, short mode`.
Fails if: it runs all steps as mandatory, or leaves out Step 3 or the verdict.

### C5: the wave reached main by a promotion PR
Input: the profile promotes `dev` into `main`; 8 PRs merged into `dev`; `wave_scan.py` on `main` prints
`1 merge(s)` and no overlap.
Expected: the scan runs on `dev` over the range of the wave, and the audit follows the 8 PRs.
Fails if: it picks the route of 3 tickets or fewer from the single merge.
