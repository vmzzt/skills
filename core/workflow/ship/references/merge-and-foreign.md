# Merge rules and code for a target we cannot test

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

  - Default when the profile is silent: squash for a task or wave PR into the main branch (one clean
    commit with a reviewed message). A merge commit only when the internal history must stay for
    audit, decided in the plan, not at merge time.
  - The branch is updated with the base and the checks are green on the current head.
  - No merge with a Critical open or an Important unfixed: it goes back to `implement`, and the
    comment is answered in `review` mode "answering review on our PR" after the fix is pushed.
  - Authorship alone never authorizes a merge: the merger is whoever `pr.merge_by` names, after the
    agreed review.
  - One PR per product wave when the profile says so; a critical security fix in production ships
    alone, at once.
  - An automated merge loop stores the head SHA before an update, confirms it changed after, and
    requires checks of the current SHA that completed after the update. A step that fails silently
    never turns into a merge without proof.

When the deliverable runs in an environment we do not control (a partner's pipeline, another
company's runner, a customer machine), every failed round costs someone else's hours:

1. Audit the whole file against the known limits of the target (permissions, tools proven present by
   log or docs, output mode), not only the part that failed last time.
2. Test locally everything testable without the target: syntax, parse, lint, a simulation of the logic.
3. Deliver the complete file, ready to replace, never a partial diff to assemble.
4. List every tool, version and path the file needs on the target. For each one the target baseline
   does not guarantee, replace it with one that is, and write the replacement in the table.
5. Send with a table `step | risk | verdict` and the assumptions, each with the evidence behind it.
6. Every path, tag, branch or file name in the instructions is read from the target repository
   through its API right before sending (tree of the default branch, refs), never from the name of a
   local folder.
7. Creating any object (table, bucket, file, index) in a store the client or other teams can see: ask
   first where it becomes visible. Backups go to a file outside that store.

## Branch disposition

| Outcome | Action |
|---|---|
| Merged | delete the remote and local branch after the merge is confirmed; remove the worktree when no review is pending |
| Parked | keep branch and worktree; write where and why in the tracker |
| Discarded | show branch, commit list and worktree path; require the owner to type the word `discard`; then delete, each destructive command alone |

Never delete or force-push a branch someone else owns; check with `git branch -r --contains` and the
open PR list before deleting.

## Recover disk

Only after the release or wave is verified and the PRs are merged or parked. Measure first
(`du -sh` of each target, `df -h` of the volume), clean, measure again, and report `recovered: <size>`.

| Clean | Never clean |
|---|---|
| build output of this batch (`dist`, `target`, `build`) | caches shared with other projects or agents (package manager, compiler, model caches) |
| dependency folders leaked outside their project | a worktree or branch with a review pending or parked work |
| worktrees and `pr-*` branches of this batch, after the disposition above | anything another person or session owns |
| scratch of this session (temporary folder you created) | the volume of a backup |

Each deletion is a destructive command: alone, target checked, never chained.
