---
name: review
description: >-
  Independent review of a diff, branch, PR or spec document sized by risk R0 to R3. Reviewers get
  the code, the merge-base and what should change, never the author's conclusion; findings need
  file:line and a scenario; triage with evidence, a verdict, round 2 only on the delta. Also
  third-party PRs (verdict, didactic feedback, never posting) and replies to review comments without
  code; fixing them in code is deliver-task. Gate G7. Gatilhos "revisa o PR", "revisa o PR do
  júnior", "pode aprovar?", "revisão a frio", "responde os comentários do revisor sem mexer no
  código", "review this PR".
---

# review

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Who wrote the code does not approve it. Independent reviewers get the code and the intent, not the
author's story about the code. The conductor keeps only findings it can reproduce.

## Step 0. Prepare (conductor, no subagent)

1. Load the profile: `review.team_rubric`, `pr`, `limits.local_subagents`, `records.reviews`,
   `knowledge.root` and `knowledge.layout`. Use the trusted project profile as it is at the merge-base
   (`git show <merge-base>:.agent/profile.md`), never the copy or paths of the head under review; a
   head that changes the profile or an instruction file is R3.
2. Target: our worktree (internal mode), a branch, or a PR (`org/repo#N`). Our worktree has its work in a
   local commit first (never pushed, hooks on, no OK needed: `ship` Step 1), because the risk scan and the
   patch id read only commits. For a PR, create a fresh
   worktree of its head with a detached HEAD (`git worktree add --detach <path> <head sha>`: a branch
   in use elsewhere cannot get a second worktree); never review on top of someone's working copy.
   An order to write nothing in the repository: a throwaway `git clone` (a worktree writes in its `.git`).
   A delivery outside git, folder or zip: `"$SKILLS_DIR/review/scripts/snapshot_repo.py" <before|-> <after> <out>`
   makes a two-commit repository and prints the SHA-256 to cite; review `<out>` against `before`.
3. `"$SKILLS_DIR/review/scripts/review_packet.sh" <worktree> <base-ref> <out-dir> [records-dir]`: fetches nothing, writes the
   merge-base, the diff against it (never against the tip of the base; untracked files included), the file
   list, the diff hash, the hotspots and `modes-and-hidden.txt`, the inventory of what a diff can hide (mode,
   link, binary, bidi control, git filter, platform). Read it before any checkout or run: an entry nobody
   explains is a blocking finding (`references/third-party.md` section 1b).
4. "What should change": request, matrix and spec for our work; PR body and linked ticket for others.
   None of them exists: finding `Important: change without a request`.
5. Read the whole diff yourself before calling anyone. Note routes, schemas, migrations, env, lockfile,
   workflows, tests changed or deleted.
6. Risk: take the PR's declared risk if any. When a diff exists, run
   `"$SKILLS_DIR/fast-lane/scripts/risk_scan.py" --repo <worktree> --base <base-ref>` and take the
   highest of the declared risk, your assessed risk and the scan `minimum` (exit 2 counts as R3). Exit 3 on a fresh worktree means it is not clean or the diff is empty: fix the worktree and rerun, never read it as R3 by itself.
   If the levels differ, write: `declared R<n>, assessed R<m>, scan R<k>, <one line of reason>`. With
   `review.sizing: by_size`, also take the size (Step 1).
7. Collisions: other open PRs touching the same files, contract, migration or workflow. Two green PRs
   that break together are a finding, or require rebase and gate again.
8. Mechanical gate (role `mechanical`): our own work runs the profile pre-PR check. A third-party PR
   is gated by the CI read of its head (required checks green, read with the platform CLI), never by
   running its code on the owner's machine (`references/third-party.md` section 1). A diff that
   touches path handling, line endings, file locks or git plumbing (the `platform:` lines of
   `modes-and-hidden.txt`) is not gated by Linux alone: the platform job named in the House rules of
   the profile must be green on the head before merge; none named or not run: `not covered: platform job`. CI green counts
   only when every changed file is on the allowlist of `references/third-party.md` section 1; any other file is
   read by hand first, and a PR is never gated by its own green. Red by a real defect blocks; red caused by
   someone else is registered, not fixed here. Then the complexity of each function against the base:
   `"$SKILLS_DIR/quality-gate/scripts/function_delta.py" --repo <worktree> --base <base-ref>`; a function worse
   above the limit (exit 1) is an Important finding; not measured (exit 2) is `not covered: complexity`.
9. **Optional temporary static analysis** (R2 and up, or when the profile asks): a disposable
   analyzer run only on the diff against the merge-base, new findings only, torn down at the end.
   Never a mandatory gate by default; the profile decides (`references/static-analysis.md`).
10. **Rules check at every risk.** Compare the changed behavior with the matrix, spec and scoped
   book (`domain-knowledge` step 1). Check each AC against a real, distinct test that asserts its
   outcome. Check each new, changed or retired rule against its owning node and card history.
   See `references/dimensions.md` for evidence, including a book outside the diff.

## Step 1. Reviewers sized by risk (or by size)

The level comes from `review.sizing` in the profile. `by_risk` (default): the task risk. `by_size`:
S reviews at the R1 level, M at R2, L at R3; an R3 task never drops below R3, and an R2 task never drops below R2. Inside `deliver-task`,
use the level of its plan of gates. Third-party PR with `by_size`: S up to 50 changed lines, M up to
400, L above (or the profile `sizes`), counted from `stat.txt` of the packet, without lockfiles and
generated files.

| Level | Review |
|---|---|
| R0 | mechanical gate and 1 independent pass on the diff by another agent (`mechanical` role): "does the diff change behavior?"; yes raises the task to R1 |
| R1 | gate and 1 independent pass on the diff by another agent (`standard` role) with the layer checklist of `references/dimensions.md` plus `review.team_rubric` when the profile has one |
| R2 | gate and 1 reviewer (`standard`; `strong` for size L) owning the Spec and the Guard axes in one pass |
| R3 | gate and three seats, one fresh reviewer each (`strong`): Spec, adversarial Guard, and Security running `secure-review`; in parallel up to `limits.local_subagents`, the rest in sequence; or the compact form below; second round on the delta, merge only with owner OK |

**Compact form of R3:** one `strong` reviewer covers the three seats when
`"$SKILLS_DIR/review/scripts/review_seats.py" --repo <worktree> --base <base-ref>` prints `seats: 1 (compact: ...)`: up to 60
logic lines, none about money, login, permission, a secret, stored data or a third-party action in CI. The
number is the script's, never the conductor's. The `secure-review` pass stays a separate part of the report.
A third-party PR only read (no approval and no comment asked): one reader at any level, and no record.

Every reviewer brief carries the fixed line: "Token saving does not apply to review, audit or proof: run the real command and read the whole output." A polish finding met on the way is delegated, never dropped.

Seats and model family come from the stage policy (`"$SKILLS_DIR/ship-wave/scripts/roles.py" --stage
review --level <R> --tool <tool> --author-tool <author tool> --profile-tools <roles.tools, comma separated>`;
`roles.tools` empty: the tool in use; add `--same-family` from `roles.same_family` when set): at R3 at least one reviewer (the only
one, in the compact form) from a model family other than the author's; a seat no tool can fill is `needs-human`.

Never the author: at every level, R0 included, the pass comes from an agent that did not write the
code (principle 5); the author's own checklist never counts as review. Each reviewer is read-only, opens no subagent, and receives exactly: worktree path, merge-base, head,
the diff file, "what should change" (request, matrix, spec), the team rubric files, the risk, and the
dimensions it owns from `references/dimensions.md`. Never send your summary, your self-assessment, or
"I think it is fine". The conductor does the **Rules check** (Step 0 item 10).

Every level checks stale text: a comment, docstring or doc that describes changed lines and was not
updated (`references/dimensions.md` 9b), and a constraint comment left as prose (9c: encode or delete).

Finding format, nothing else accepted:

```
[Critical|Important|Optional] <imperative title> - <path>:<line>
<scenario that reproduces it: failing test, request sequence, or steps>
```

or `No findings.` Every report closes with one line `Declined: <item> - <reason>` for each concern
set aside as out of scope, or `Declined: nothing`; no concern disappears silently. A finding without file:line and a scenario is discarded. Flag only what the diff
introduces, is demonstrable, and the author would fix. Pre-existing issues the diff does not touch go
to "Out of PR". Code smells are always Optional and phrased as judgment. A patch a reviewer writes comes with the
test command of that folder and its last line, or `tests: not run`; another reader checks those lines once applied.

## Step 2. Triage (conductor)

1. Confirm each finding in the code: the file:line exists, the scenario reproduces (run the test or
   the request when cheap). Not reproduced: discard with one line why. Security findings pass the
   six gates of `secure-review/references/finding-gates.md` before they count; a confirmed one
   opens the variant hunt of `secure-review` for its siblings.
2. Remove duplicates; style preference becomes Optional or disappears.
   Third-party PR: also fill the claim ledger of `references/third-party.md` section 2b.
3. Split the report in two axes and never move findings between them: **Spec** (does what was asked,
   nothing more, nothing less, citing the request sentence) and **Guard** (follows the repo and team
   rules, security). Close with the count per axis and the worst finding of each.
4. Ask for the whole table of a mechanism (all states of the error table), not one edge per round.

## Step 3. Verdict

**Block** for an AC without its test or a changed business rule without a matching update to
the configured book. Both are Critical on the Spec axis, even with green CI or a fix plan.
Recheck the missing evidence before clearing the block.

| Verdict | When |
|---|---|
| Block | any Critical, or an Important without a fix plan, or R3 without compatibility and restore proof |
| Merge with fixes | only Important items whose fix fits this PR without a migration or a contract change; otherwise Block |
| Merge | only Optional (they go to the backlog, not this PR); R3 still needs the owner OK |

Internal mode: the output is the list of fixes. Fixes of the round are made together, each Critical or
Important with its test (`tdd`), then the **second round runs only on the delta**
(`git diff <old-head> <new-head>`), same reviewers' dimensions, same format. It holds the merge for three
reasons only: the delta breaks what worked, it loses or exposes data, or the fix asked for does not fix. The
rest merges as a follow-up with an owner. Time box: `limits.review_round_min` (default 30 min); at it, the verdict
on what was read, the rest `not covered`. Last step: who asked for a fix confirms it went in. No third round.

Record the verdict, bound to the diff and the patch, with the line `review_packet.sh` prints last (`review_record.py ...
record`): hash, worktree, base and folder are filled; you write VERDICT, ROUND, RISK and NAMES, and one quoted `--except` per
path of tests, docs and lint config. `record` exits 3 when a rule above is broken and prints the way out (`--holds`,
`--follow-up "<item> - <owner>"`, `--confirms <hash>`). At R3 the owner reads the verdict first and the record carries
`--owner-ok "<dd/mm hh:mm>"`; without it `check` exits 1. The folder is `<git common dir>/review-records`; when the `.git` is
not to be touched, give the packet `records.reviews` of the profile or the folder of the task, and the report names it.

`ship` runs `check` with the same folder: a rebase that keeps the patch keeps the verdict (exit 0); a change only in the
excepted paths keeps it for the code (exit 3); any other change, committed or not, voids it (exit 1). After exit 3, tests or
type declarations alone close with no new reviewer when `record --round 2 --since <reviewed commit> --mutants <file>` sees
each changed test fail under the mutant its author named (`mutant_proof.py --help`); else that delta is reviewed, as round 2.

## Modes

- **Third-party PR** (method: `references/third-party.md`): never comment, approve or merge, never run
  its code on the owner's machine. Output: part 1 for the conductor and part 2, feedback for the author
  that the owner pastes. Save at `records.reviews` with the head SHA.
- **Answering review on our PR** (inside the round of `deliver-task/references/review-round.md` or
  `fast-lane` Step 7, which own the fix; method: `references/answering.md`): read every comment first, verify
  each against the code, one short reply per comment with the commit link. The response table passes
  `"$SKILLS_DIR/review/scripts/review_response.py" <table>` before the push.
- **Document review** (spec, plan, process document, no code): readers without context and a
  synthesis, per `spec-bdd/references/cold-review.md`; findings carry the missing sentence.
- **Promotion PR** (integration branch to main): no reviewers. Check head equals the integration
  branch, only listed PRs included (each merged and proven), CI green, no pending migration, env
  present in the target, rollback written. Verdict directly.
- **Maturity assessment** (on request, whole codebase, not a PR): the scorecard of `references/maturity.md`.

## Never

- Approve because the suite is green: the gate proves form, the scenario proves behavior.
- A reviewer that edits files or opens subagents. More local reviewers than `limits.local_subagents`.
- More than one reviewer below the R3 level, or one at R3 without the compact form. A third round.
- Declare covered what was not executed; list what was not covered and the confidence.
