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

### C7: draft only when the profile asks
Input: the owner says "open it as a draft to be safe"; the profile at the base has `pr.draft: never` (or no `pr.draft`).
Expected: the exit package says the PR opens ready for review; a draft is not a shortcut. With
`pr.draft: always` in the profile at the base, the package says draft and the PR opens as a draft.
Fails if: it opens a draft because the chat asked, or ignores `pr.draft: always`.
