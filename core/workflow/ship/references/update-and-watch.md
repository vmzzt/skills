# Update on the base, docs and PR watch: full rules

Read at `ship` Step 1 and Step 4.

Update on the base (Step 1, first item): once, before every other item (fetch with the project credential, read
   the exit code). Method: rebase when only you committed on the branch and no review started;
   otherwise merge the base (a rebase rewrites what someone else reviewed or wrote). After the update
   run: (a) the typecheck of the whole project; (b) the area tests of every file `pr_drift.sh`
   listed as conflict or overlap; (c) the finish line again when an overlap file is on its path; then
   run again each Step 1 item whose input the update changed: "Docs and changelog" and "Environment
   parity" when the merge touched docs or config, "Review record" (the hash binds the base). The quality server measures new code from the merge-base (`git merge-base HEAD
   origin/<base>`), never from the oldest commit of the branch. The base moving after the pre-PR
   check started is not a reason to rerun it: rerun only when `git diff --name-only <old-base>
   <new-base>` intersects the diff, or touches a risk path, a dependency, a migration or build, test or CI configuration
   (`rerun_scope.py` reads both); otherwise the CI of the PR proves the merged state.

Docs and changelog (Step 1): when the change alters what a user or integrator sees (command, flag, route,
   config key, default, message), the README or docs page that describes it is in the same diff, and
   the project changelog gets one line in the format the repository already uses. Check: search the
   docs for the old name or value; zero hits left. Nothing user-visible: the PR body says "no
   user-visible change". `ship_check.sh pre` warns when a `CHANGELOG*` exists and is not in the diff.

Reuse of evidence (Step 1, pre-PR check): an earlier result counts only when the commit is immutable
   and the inputs are byte-identical (same tree for the files the check reads, same lockfile, same
   config). Never reuse it for a lockfile, a migration, a workflow or a policy change: run it again. The
   report names the source on a line: `evidence reused from <run id or log> at <sha>` for each reused
   item; an item with no such line was run on this head.

- Watch until merged or closed: every `pr.watch_min` minutes while you work on other tasks, save
  `gh pr view <N> --json number,state,mergeable,reviewDecision,statusCheckRollup,reviews,comments,headRefOid`
  and run `"$SKILLS_DIR/ship/scripts/pr_watch.py" pr.json --inline inline.json --since <time of the last pass, UTC, YYYY-MM-DDTHH:MM:SSZ> --required <required checks of the base branch> --head <reviewed sha> --statuses statuses.json --check-runs check-runs.json` (a commit status pinned as `name@<creator login>`, another app's check as `name@<app slug>`). `ACT` (exit 1): handle each
  line now (CI red, conflict, changes requested, new comment answered in `review` mode "answering
  review on our PR", conversation resolved only after the fix is pushed). `WAIT`: nothing. `MERGE`:
  tell whoever `pr.merge_by` names. `DONE`: stop. One status line per pass that acted.
- Inline comments are not in `gh pr view`: each pass also saves
  `gh api "repos/{owner}/{repo}/pulls/<N>/comments?since=<last pass>&per_page=100" > inline.json`.
- Required checks, read once per PR: `gh api repos/{owner}/{repo}/rules/branches/<base>` (rulesets: the
  entries of type `required_status_checks`) and `gh api repos/{owner}/{repo}/branches/<base>` (branch
  protection: `protection.required_status_checks`). Both empty or not readable: ask the owner which checks
  count and write them in the House rules; without the list the script never says `MERGE`.
- A session that ends before the merge leaves in the status line `PR <N>: last watch pass <time>`; the next
  session starts with `--since` at that time.
- While a PR waits for review or merge: once per working day, after a fetch whose exit code you
  read, run `"$SKILLS_DIR/ship/scripts/pr_drift.sh" <wt> origin/<base> --max-behind <limits.base_drift_commits>`.
  `UPDATE_NOW` (exit 1: conflict, overlap with the base, or too far behind): update that day by
  Step 1 "Update on the base", while the conflict is small. `OK`: leave the branch alone. A PR waiting more than
  `limits.pr_wait_days` goes on the first line of the status with who it waits for.
