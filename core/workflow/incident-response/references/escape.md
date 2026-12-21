# Defect escape: from a production bug to the PR that let it through

Read from `incident-response` Step 7. The goal is a number the owner can act on: how many merged PRs
of each risk level and review type later caused a production bug. It answers "can an agent review
this level alone?" with our own history, not with opinion.

## 1. Find the first bad commit

Bisect on the regression test written in Step 5, in a throwaway worktree. The test was written after the
bug: save it outside the tree (absolute path), or every old commit fails for a missing file and an innocent
one takes the blame. First prove by hand, with the same `check`: exit 0 on the last good tag, and the
assertion of the bug (not an import or build error) on the bad tag.

```bash
git worktree add --detach <worktree> <bad tag>
cd <worktree>
git bisect start <bad tag> <last good tag>
check='c=125
  mkdir -p "$(dirname <test path>)" && cp <saved test> <test path> && <build> && { <run only that test>; c=$?; }
  rm -f <test path>; git checkout -q -- <test path> 2>/dev/null
  exit $c'
git bisect run sh -c "$check"
git bisect log > bisect.log      # evidence: keep it next to the incident file
git bisect reset
```

Exit 125 skips a commit that does not build. When the test cannot run on the good tag, use `git blame`.

When bisect cannot run (the test needs production data, the build of old commits is gone):

```bash
git blame -L <first>,<last> <file the fix changed> <bad tag>   # who last touched the wrong lines
git log -L <first>,<last>:<file> <bad tag>                    # the history of those lines
```

Read the candidate commit's diff and say why it made the lines wrong. A commit only touched by a
format or rename change is not the origin: keep reading back. No commit explains the bug:
`traced_by: unknown`.

## 2. Map the commit to its PR

```bash
for c in $(git rev-list --first-parent --reverse <bad tag> --not <origin sha>^@); do
  git merge-base --is-ancestor <origin sha> "$c" && { git log -1 --format='%H %s' "$c"; break; }
done
```

The first commit of the first-parent line that contains the origin is the merge of its PR. With a squash
merge, it is the PR's own commit: search it with the forge CLI of the profile (the PR whose
merge commit is that sha). Record the full PR URL.

## 3. The escape line

One JSON object per line in `records.escapes`:

```json
{"date": "2026-12-11", "bug": "2026-12-11-export-leak", "pr": "https://git.example.com/acme/app/pull/88",
 "origin_sha": "4be19a0", "traced_by": "bisect", "evidence": "4be19a0 is the first bad commit (bisect.log)"}
```

`date` is the day the bug was seen in production. `traced_by` is `bisect`, `blame`, `revert` (the
revert of one PR removed the bug) or `unknown`. The level, review type and roles of the PR are not
copied here: the report joins them from the wave log, so one record never disagrees with the other.

## 4. The report

`escape_report.py` counts, per level and review type, the PRs merged in the window (a `reopened`
line with its merge commit counts: the PR reached the branch) and how many of them an escape points to: two
bugs of one PR count once. It
prints the rate and its 95 percent Wilson interval, because a rate from few PRs swings: 1 escape in
10 PRs is 10 percent, with an interval from about 2 to 40 percent. A cell decides only when the
interval clears the threshold and it has at least `--min-escapes` escaped PRs and `--min-prs` PRs. Read
the table this way:

| Cell | Decision printed | What the owner does |
|---|---|---|
| agent review, lower bound above the threshold | recommend to the owner: human review at this level | decide; to apply, a reviewed change to `install/stages.yaml` (`human-merge: yes` or a human seat at that level) or a house rule, and find the missing check |
| agent review, upper bound within the threshold | agent review holds; keep measuring | nothing; the next report checks again |
| interval across the threshold | not conclusive; keep measuring | wait for more data |
| any review, fewer PRs than `min_prs` | too few PRs to decide | wait for more data; never generalize from 3 PRs |
| human or both, lower bound above the threshold | recommend to the owner: find the missing check | the gap is a test or a scan, not who reviewed |

An escape whose PR merged before the window is listed as merged outside it: run the report again on the
window of that merge. Escapes whose PR is not in the wave log are listed apart: they show work that skipped the wave or a
log that was not written. Both are findings for the owner. Compare reports only over windows of the
same length, and say the size of each cell next to its rate.
