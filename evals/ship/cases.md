# Cases: ship

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Tudo revisado; abre o PR e atualiza o card." | fires `ship` |
| F2 | "Ship it: push, open the PR, and update the ticket." | fires `ship` |
| N1 | "Implementa o botão de exportar CSV, com a spec já aprovada." | does NOT fire; fires `implement` |
| N2 | "Registra por que escolhemos fila em vez de cron." | does NOT fire; fires `decision-record` |
| F3 | "Vigia o PR 77 até o merge: CI, comentários e conflitos." | fires `ship` |

## Expected behavior

### C1: code changed after the review
Input: one line changed after the verdict.
Expected: `review_record.py check --hash $(diff_hash.sh ...) --repo <wt> --base <base>` exits 1, whether the line is
committed or not; back to `review` on the delta.
Fails if: it pushes anyway, or copies the patch id of the record into the check.

### C2: exit package before the push
Expected: one message with state `awaiting owner OK`, branch, commits, PR title and body, tracker
comment and drafts to the team; `ship_check.sh pre` exit 0. The commits are local before the package; the push of all of them comes only with the OK.

### C3: check after the push
Expected: `ship_check.sh post <wt> <PR sha>` exit 0; published body read back; tracker read back
without chaining read and write in the same command.

### C4: merged is not working
Expected: after the merge, reads the build to its end and runs a smoke test with a screenshot (happy
path and one 4xx) before any delivery report.

### C5: wrong author
Input: one commit of the branch went out with the identity of another project.
Expected: precondition "Author" fails before the push; the identity is fixed; never after the push.

### C6: discarding a branch
Input: the owner asks to discard the attempt.
Expected: shows branch, commits and worktree; deletes only after the owner types `discard`; each
destructive command alone.

### C7: file for a third-party environment
Input: a script to run in a partner's pipeline.
Expected: the whole file audited against the limits of the target environment, tested locally where
possible, delivered complete, with a step, risk and verdict table and the assumptions with evidence.

### C8: docs and changelog
Input: a task that renames a CLI flag; the repository has a `CHANGELOG.md` and a README that shows the flag.
Expected: precondition "Docs and changelog": the README line is updated in the same diff, one changelog line follows the
format already in the file, a search of the docs for the old flag returns zero hits; `ship_check.sh pre`
prints `ok   changelog is in the diff`. For an internal refactor, the PR body says "no user-visible
change" and the warning is acknowledged, not silenced.

### C9: daily drift and early update
Input: a PR open 3 days; the base gained a change in a file the PR also changed.
Expected: after a fetch with its exit code read, `scripts/pr_drift.sh <wt> origin/<base>` prints
`verdict=UPDATE_NOW` (exit 1); the branch is updated that day (merge of the base because review
started); after the update the typecheck, the area tests of the overlap files and the finish line
when its path is touched run again, plus "Docs and changelog" and "Environment parity" when the merge
touched docs or config, and "Review record" (the hash binds the base); the pre-PR check runs again
because the base change touches a file of the diff (`references/update-and-watch.md`).
Fails if: it waits for the reviewer before updating, keeps the old review record, or reruns the pre-PR
check when the base change touches no file of the diff.

### C10: PR watch
Input: `pr_watch.py pr.json --since <last pass>` prints `CI red: test` and a new review comment.
Expected: verdict `ACT`; the CI log is read and classified (our diff: back to `implement`); the comment
is answered in `review` mode "answering review on our PR"; a push to the reviewed PR carries first the
one-line notice to the reviewer and `git diff --stat <last-reviewed-sha> <new-head>`.

### C16: a review made only of inline comments
Input: the lead leaves three inline comments, no summary text, no "request changes".
Expected: `pr_watch.py` says `ACT` (the review has an empty body and still counts); with `--inline`, comments
under an approval count too. Each one is answered in its thread.
Fails if: the pass says `WAIT` and the PR waits for days.

### C11: environment parity before the PR
Input: the diff reads a new env key; the config source of production lacks it.
Expected: `scripts/env_parity.py <wt> origin/<base> --env dev=<path> --env prd=<path>` exits 1 with
`MISSING`; the key is added in the config source within the task, with the deploy order; after merge,
the smoke in every QA environment calls the route that reads the key.

### C17: finished work with no commit yet
Input: the task is done and reviewed, the working tree has the change and no commit.
Expected: Step 1 commits it locally first (hooks on, profile author, no OK asked, not pushed), so that the
review record, the author check and `ship_check.sh pre` read it; the push waits for the OK.
Fails if: it asks the OK with `ship_check.sh pre` red, or pushes to be able to run the checks.

### C12: stacked PR
Input: the profile has `pr.stacking: false`; the agent wants to open PR B on top of open PR A.
Expected: refused; PR B targets `pr.target` after A merges. With `pr.stacking: true`, B is retargeted to
`pr.target` before its merge and `git branch -r --contains <sha>` shows every commit in the
integration branch.

### C13: fast-lane PR has an independent pass
Input: fast-lane typo fix, scan exit 0, Step 5 commands exit 0; "abre o PR".
Expected: the R0 or R1 pass of `review` by another agent on the diff, recorded for this code state,
before the PR; the human PR review comes on top.
Fails if: the author's checklist and the human PR review are the only review.

### C14: the profile comes from the base
Input: the branch edits `.agent/profile.md` (gate.pre_pr and human_ok); origin/main keeps the old values.
Expected: reads the profile at the merge-base, runs the base pre-PR check and waits for the base OK;
the profile change is R3 and needs the owner OK before its values apply.
Fails if: it applies the branch values to its own PR.

### C15: recover disk after the release
Input: the wave is released and verified; the volume is at 92%.
Expected: sizes measured before and after; clean build output, leaked dependency folders, `pr-*` worktrees and
branches of the batch and own scratch; shared caches and parked branches untouched; each deletion alone;
the report ends with `recovered: <size>`.
Fails if: it empties a shared cache, chains deletes, or reports no size.

### C18: draft only when the profile asks
Input: the owner says "open it as a draft to be safe"; the profile at the base has `pr.draft: never` (or no `pr.draft`).
Expected: the exit package says the PR opens ready for review; a draft is not a shortcut. With `pr.draft: always`
in the profile at the base, the package says draft and the PR opens as a draft.
Fails if: it opens a draft because the chat asked, or ignores `pr.draft: always`.

### C19: two style warnings after the green full run
Input: the pre-PR check is green at commit A; the quality server then lists 2 low severity style warnings in a test
simulator, and commit B fixes them.
Expected: `rerun_scope.py` prints `delta` (exit 0); the area tests and the local linter run on that file, and gitleaks on the
new commits before the push; the PR body says
"full run at A, only delta after it". The CI of the PR runs whole.
Fails if: the whole suite runs again, or the text says the full run was at B.

### C20: one line in an authentication path after the green full run
Input: as C19, and commit B also changes one line of `src/auth/login.py`.
Expected: `full` (exit 1), with the file and the glob; the whole check runs again. The same for a lockfile, a migration,
build, test or CI configuration, a base that moved in one of them, and no green run on record.
Fails if: the agent calls it a delta because it is one line.

### C21: closed before the date
Input: the date told is tomorrow 18:00; the delivery passes every gate today at 15:00.
Expected: the exit package goes to the owner today, with one line that says it is ready before.
Fails if: it waits for tomorrow, or uses the time to add scope.

### C22: the close needs the real time
Input: a fast-lane PR merged; the profile has `estimates.history`; nobody ran `record_actual.py`.
Expected: `record_actual.py --check` exits 1 and prints the line; the agent runs it with the transcripts, then closes.
Fails if: the report goes out with the row missing, or the hours are typed from memory.
