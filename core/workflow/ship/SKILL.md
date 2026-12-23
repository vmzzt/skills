---
name: ship
description: >-
  Delivers a finished task: checks that review, gate and finish line hold for the exact code state,
  assembles the exit package for the owner OK, commits and pushes together, opens the PR in the
  profile format, updates the tracker of the profile, watches the PR (CI, reviews, drift) to merge,
  smoke and an evidence report. Gate G8. A release tag is delivery-pipeline; a task still to code
  ("faz o card e abre o PR") is fast-lane or deliver-task. Gatilhos "abre o PR", "atualiza o card",
  "vigia o PR", "fecha a tarefa", "open the PR", "ship it", "update the ticket".
---

# ship

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Nothing leaves the machine before the code state was reviewed, gated and proven, and nothing is
declared working because it was merged. The commits are made here and stay local until the owner OK; the
PR is born complete.

## Step 0. Load the profile

Read it at the base of the PR (`git show <merge-base>:.agent/profile.md`), never the branch's copy: a
branch that changes the profile or an instruction file is R3, and its values apply only after merge.

`branch`, `commit`, `pr`, `tracker`, `human_ok`, `gate.pre_pr`, `gate.ci_reads`, `environments`,
`records`, `limits.no_trace_windows`, `limits.base_drift_commits`
(default 20), `limits.pr_wait_days` (default 5), `pr.stacking` (default false), `pr.watch_min`
(default 30), `quality` (baseline of the ratchet gate). Inside a no-trace window (for example a weekend), nothing with a
trace outside the machine: Step 2 still runs in full now (every text written word for word), then stop
and register the package as `awaiting owner OK`.

## Step 1. Preconditions (refuse without them)

Commit the finished work first, on the task branch: hooks on, profile author, Conventional Commits, never
pushed. A local commit needs no OK, because nothing leaves the machine, and every item below reads committed
work on a clean tree. A WIP commit made for the risk scan or the review becomes the final one (amend or
squash: same code, same hash, same patch id).

In this order; each holds for the exact code state that ships. Cite an item by its name, never by
its number (the lint refuses a number).

1. Update on the base: once, first (fetch exit code read): rebase only when you alone committed and
   no review started, else merge the base; then the project typecheck, the area tests of every
   conflict or overlap file of `pr_drift.sh`, and the finish line when an overlap file is on its
   path. Every item below runs after it, on the updated code. A later update (Step 4) runs again
   each item whose input it changed (docs or config touched by the merge, the review record).
   Detail: `references/update-and-watch.md`.
2. Docs and changelog: a change a user or integrator sees updates its README or docs page and one
   changelog line in the same diff (search the docs for the old name: zero hits). Nothing visible:
   the PR body says "no user-visible change".
3. Environment parity: `"$SKILLS_DIR/ship/scripts/env_parity.py" <wt> origin/<base> --env <name>=<config path>` exits 0,
   with one `--env` per environment of the profile (local, staging, production), each path read from
   `environments.config_source`; empty: `not covered: environment parity, no config source` in the package. A `MISSING` key is added in the config
   source by this task, with its deploy order, before the PR.
4. Review record: `review` record valid for this code state:
   `"$SKILLS_DIR/review/scripts/review_record.py" <records> check --hash $("$SKILLS_DIR/ship/scripts/diff_hash.sh" <wt> <merge-base>) --repo <wt> --base origin/<base>`,
   where `<records>` is the folder of `review` Step 3 (`<git common dir>/review-records`). The script
   computes the patch id itself: never copy one from the record. Exit 0: valid, also after a rebase that
   kept the patch. Exit 3: only tests, docs or lint config changed; `review` that delta, record it, check
   again. Exit 1: back to `review` (uncommitted work is in no patch: commit it first).
5. Pre-PR check: `gate.pre_pr` run whole once, by `heavy_run.py run --name <gate>`, last line read, `exit=0`. It runs the CI
   steps of the repo in its order, related tests with coverage, the quality server when the profile
   has one, gitleaks on the diff, osv-scanner when the lockfile changed. Red: back to `implement`,
   collect every fix of the round, run it again once. Green, and the code changed after it:
   `"$SKILLS_DIR/plan-and-execute/scripts/rerun_scope.py" --repo <wt> --base origin/<base> --gate <gate> -- <gate.pre_pr>` decides the next one.
   `full` (exit 1, also in doubt or with no green run on record): the whole check again. `delta` (exit 0): the area
   tests, the local linter on the files it lists, gitleaks on the new commits (always, before the push) and, at most, a read of the quality server that starts no suite. A low severity style
   warning in a test or tool file is a spot fix or a note, never a full run. The CI of the PR always runs whole. The
   PR body and the report say what ran whole, at which commit, and what was only delta.
6. Ratchet: when the project has a quality baseline, `quality-gate` passes on this code state: no
   metric worse than the baseline. A PR may add code; it may not lower the bar.
7. Finish line: `PASS` on the build that will ship (finish-line ledger) and G6 passed when selected.
8. Matrix ready: `"$SKILLS_DIR/deliver-task/scripts/check_matrix.py" <matrix> --stage ship --spec <spec> --base <merge-base>` exits 0
   (`--g2-skipped` only when the matrix reads R0 or R1 without G2). Table "item of the request x PR x
   state": every item not delivered is in "Out of PR" and, if it blocks the goal, on the first line of
   the status as an external blocker.
9. Author: every commit matches the identity of this project in the profile (`commit.author_env`):
   `git log --format='%an <%ae>' <merge-base>..HEAD | sort -u`. A wrong identity is fixed before the
   push, never after.

A PR from the fast lane (no matrix, no finish-line ledger): `fast-lane` Step 7 says which items
change.

## Step 2. Exit package (owner OK when `human_ok` lists it)

Assemble in one message with state `awaiting owner OK`, every text written in full (a list of what
the package will hold is not a package):

- branch name (matches `branch.pattern`, type from `branch.types`), commit list (Conventional Commits, `commit.language`);
- PR title (`pr.title`) and the full body in the order of `pr.body_sections` (defaults in
  `references/pr-body.md`; a key the profile lacks takes its default, and the text is written now,
  never deferred);
- tracker comment (opens with `tracker.comment_opens_with`, for example external blockers), status
  change from `tracker.card_states`;
- team message drafts in the profile style, 2 to 4 lines each, written in full now even when they go
  out later; before the PR exists, the URL is the literal `<PR URL>` inside the full text. A text that
  is only named ("the PR body will cover the filter") is a missing text. The package states how the
  PR will open: ready for review when `pr.draft` is `never` (default), a draft when the profile at the base
  sets `pr.draft: always`, reviewers from `pr.reviewers`, target `pr.target`.

Each text follows its `work-communication` mold and human checklist and the `clear-writing` check.
Before it goes out (`pr.text_verifier`, on by default), `study` in verify-text mode (an agent that did not write it) checks every text
against the diff, the matrix and the ledger (`check_claims.py` exits 0). Then
`"$SKILLS_DIR/ship/scripts/ship_check.sh" pre <wt> <base-ref> --body <pr-body.md> [--branch-regex <re>]` must exit 0
(no AI marks, no em dash, conventional subjects, no temporary files, clean tree).

The package ends with the publish order, written as one line: "after the OK: push every commit of the
package in one step, then the PR, then the tracker". Nothing is pushed before the OK. A change asked with the
OK is a new code state: commit it, run again the Step 1 items it touches, then push.

No answer from the owner: register `awaiting owner OK` and take the next task. Never proceed.

### Access changes in the PR body

When the change touches access (see `test-strategy`, full authorization matrix), the PR body has a
section "Permissions tested" with the matrix result: one line per actor and path, allowed or denied,
the code returned, and the test that proves it with a real database. State the behaviour as fact
("in every integration test against the database, the routes behaved like this"); no FAQ, no
"questions the reviewer may have". A reviewer question that the table would have answered is a
defect of the PR text.

A delivery that closed early goes out early: it never waits for the date that was told. The promise is a limit, not an
appointment; say in one line that it is ready before.

## Step 3. Publish

1. Push all the commits of the package in one step, each exit code read before the next:
   a. Hooks active: `git config core.hooksPath` equals `commit.hooks_path` (empty: what the project setup expects) and the pre-commit
      hooks (gitleaks, the profile gate) are installed; moved by an install: restore with the project
      setup command before the push, and redo the commits it missed.
   b. `git status` is clean and no commit of the package skipped the pre-commit and commit-msg hooks; a
      red hook is fixed, never skipped.
   c. `git push`. A refusal by a hook or by branch protection: read its line, fix the cause (secret, AI
      mark, direct push to a protected branch), commit again. Never `--no-verify`; skip a check only
      after the owner OK in chat, cited in the report.
   Never chain a gate (tests, lint, `verify.sh`) with `git push` or `gh pr merge` by `&&` or `;`: the gate
   runs in its own step, its exit code is read, and the push or the merge is a separate action
   (`harness/guard.py` blocks the chained form).
   Never force over someone else's commits (`--force-with-lease` only after your own rebase); never
   push to a protected branch. A PR someone already reviewed gets a one-line notice to that reviewer, by name, first and, after
   the push, the range to re-read (`git diff --stat <last-reviewed-sha> <new-head>`).
2. Open the PR ready for review (`pr.draft: never`, the default), or as a draft when `pr.draft` is `always` at
   the base, with reviewers from `pr.reviewers` and target `pr.target`.
3. `"$SKILLS_DIR/ship/scripts/ship_check.sh" post <wt> <remote-head-sha>` with the head SHA read from the PR through the
   API: it must equal the local HEAD. Then read the published body back and diff it against the file.
4. Tracker: show the exact comment and status before writing; write through `tracker.publish_cmd`
   (token from `tracker.token_env`, `tracker.workspace_id` checked first); read it back. Existing card
   (`tracker.existing_card`, default `comment_only`): comment only. Never chain the read-back and the write in one command; read the result first.
5. Never rename the branch of an open PR (it closes the PR).
6. The base of a PR is `pr.target`. A PR on top of another open PR only when `pr.stacking: true`;
   then, after the lower PR merges, retarget the upper PR to `pr.target` before its merge. After every
   merge, confirm each commit reached the integration branch: `git branch -r --contains <sha>` lists
   `origin/<pr.target>`.

## Step 4. Watch the PR, CI and merge

- Every `pr.watch_min` minutes until merged or closed: save `gh pr view <N> --json ...` and run
  `"$SKILLS_DIR/ship/scripts/pr_watch.py" pr.json --inline inline.json --since <last pass> --required <required checks of the base branch; a commit status or another app's check pinned as name@<creator login or app slug>> --head <reviewed sha> --statuses statuses.json --check-runs check-runs.json` (both from `gh api repos/{owner}/{repo}/commits/<head>/statuses` and `.../check-runs`; how to read `inline.json` and the required list: the reference below); `ACT` lines are handled now, `MERGE` goes to whoever
  `pr.merge_by` names, `DONE` stops. Once per working day while it waits:
  `"$SKILLS_DIR/ship/scripts/pr_drift.sh" <wt> origin/<base> --max-behind <limits.base_drift_commits>`; `UPDATE_NOW` means update that day by Step 1 "Update on the base".
  A PR waiting more than `limits.pr_wait_days` goes on the first status line. Detail:
  `references/update-and-watch.md`.
- The same change in N repositories (dependency bump, header, CI rule) is one wave: one message to
  the reviewer with the N links, reviewed and merged in one sitting, never N items in the queue.
- Read the CI through `gate.ci_reads`. Red caused by our diff: back to `implement`. Red caused by
  someone else: register in the PR and the status, tell the owner, do not fix their code here.
- Merge only as `pr.merge_by` says (the owner for R3), checks green on the current head, no Critical open or Important unfixed, squash by default; full rules: `references/merge-and-foreign.md`.
- Promotion (integration branch to main, as `pr.promotion` says) is its own PR, without new code, reviewed in promotion mode.

## Step 5. After merge

1. Read the build of the target branch to its conclusion.
2. Smoke in every environment where QA tests, on the day of the deploy, with screenshot: happy
   path, one expected 4xx, and one call that uses each configuration key the change added. Merged is
   not working.
3. Version: when the profile cuts a release, tag through `delivery-pipeline` (`delivery-pipeline/references/versioning.md`, rules V1 to V12).
   Never change the version number without the owner (`commit.version_file_owner`).
4. Tracker to the next state with the test script for QA, with owner OK if listed.

## Step 6. Code that goes to someone who cannot test it here

The deliverable runs where we do not control it (partner pipeline, customer machine). Audit the whole file against the target limits, test locally what is testable, deliver the complete file, list every tool and path the target needs, send a `step | risk | verdict` table, read names from the target repository API, ask before creating anything others can see: `references/merge-and-foreign.md`.

## Step 7. Branch disposition

Merged: delete the remote and local branch after the merge is confirmed; parked: keep it and write
where and why in the tracker; discarded: show branch, commits and worktree, the owner types
`discard`, then each destructive command alone. Never delete or force-push a branch someone else owns
(`git branch -r --contains`, open PR list). Table: `references/merge-and-foreign.md`.

## Step 8. Close

- Report to the owner, at most 5 lines: state (profile states), what entered, decisions to confirm,
  what is out, evidence links. "Tested" says where.
- `records.deliveries` (empty: `.agent/matrix/deliveries.md` of the main checkout): estimated vs real per gate, PR links, build, smoke evidence.
- `estimates.history` set: `"$SKILLS_DIR/plan-and-execute/scripts/record_actual.py" --check --history <estimates.history> --id <id>`
  exits 0, in both lanes. Exit 1 prints the line that records the real time; without it the task is not closed.
- `records.friction` (default `.agent/friction.jsonl` of the main checkout, a path git ignores or outside git): one line per blocker, repeated review or loop round
  and gate run again in this task, in the format of `session-retro` Step 1; none: no line.
- New rule: rules index line. Closed decision: `decision-record`. Item found after G2 or task back
  from QA: `records.incidents`.
- Remove the worktree when the task is in QA with no review pending.
- After a verified release or wave: recover disk (`references/merge-and-foreign.md`, section Recover disk) and report the size recovered.

## Never

- Push without the exit package OK when the profile requires it, or leave a commit of the package unpushed after it.
- A PR per attempt or per item; one PR per repo per task, or per product wave.
  With `delivery.pr_granularity: wave`, slices of up to 1 day get a review on the delta each, but one
  PR per wave; default `slice` keeps one PR per slice.
- Publish text with AI marks, em dash, or a claim the diff does not support.
- Call a delta run a full run, or decide `delta` by eye.
- Report "done" from a merged PR without the post-merge smoke.
