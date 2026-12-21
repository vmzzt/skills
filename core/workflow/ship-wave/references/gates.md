# Gates of a wave PR: one snapshot, every gate

Read from `ship-wave` Step 5 and Step 6. Every gate judges the same pair of commits: the PR head and
the tip of the integration branch it targets. A gate read on another pair counts for nothing.

## 1. Pin the snapshot

Use the forge CLI the profile names (`gate.ci_reads`); the commands below show the shape with a
generic `forge` placeholder. Name the PR and the repository in every command: the coordinator works
across many worktrees, and a command without them reads the PR of whatever branch is checked out.

```bash
git fetch origin
head_sha=$(forge pr view <N> --repo <owner/repo> --field head_sha)
base_ref=$(forge pr view <N> --repo <owner/repo> --field base_ref)
base_sha=$(git rev-parse "refs/remotes/origin/$base_ref")   # the full ref: a tag of the same name never wins
```

A failed fetch or read leaves the snapshot unknown: the PR waits for a person, never for the hashes
of an older fetch.

## 2. Risk on the snapshot

```bash
"$SKILLS_DIR/fast-lane/scripts/risk_scan.py" --repo <wt at head_sha> --base "$base_sha" --head "$head_sha"
```

Exit 2 counts as R3. Take the highest of the approved level, the scan minimum and your judgment. A
level above the approved one pauses that ticket only, voids every review done at the lower level and
goes into the batch message; an R3 leaves the wave for a person.

## 3. CI on the head

Read the required checks of `head_sha` (never of the branch name), then read the head again: a moved
head is step 1 again. A failure that the same check also shows on the untouched integration tip is
not this ticket's problem: fix it once, as its own small PR merged first, then update every open PR.

## 4. Review seats

```bash
"$SKILLS_DIR/ship-wave/scripts/roles.py" --stage review --level <R> --tool <reviewer tool> --author-tool <implementer tool> --profile-tools <roles.tools> --json
"$SKILLS_DIR/ship-wave/scripts/roles.py" --stage security-review --level <R> --tool <reviewer tool> --author-tool <implementer tool> --profile-tools <roles.tools> --json
```

- `review.seats`: one fresh reviewer per seat, each run by `review` with only the code, the
  merge-base, the head and what should change. `security` uses the `security-review` role.
- `review.other_family` `required`: at least one seat from a tool in `other_family_tools` (for
  example a reviewer of another vendor's family for code an agent of the first family wrote, and the
  reverse), run read-only. `preferred`: the same when the profile lists such a tool. A seat that no
  tool can fill: `needs-human`.
- Record per seat: seat, tool, family, model, account, verdict, `head_sha` and `base_sha`. A verdict
  that names other hashes is void.

## 5. Merge with the head pinned

```bash
live_head=$(forge pr view <N> --repo <owner/repo> --field head_sha) || exit 2
live_base=$(forge pr view <N> --repo <owner/repo> --field base_ref) || exit 2
tip=$(git ls-remote origin "refs/heads/$base_ref" | cut -f1) || exit 2
[ "$live_head" = "$head_sha" ] && [ "$live_base" = "$base_ref" ] && [ "$tip" = "$base_sha" ] || exit 1
forge pr merge <N> --repo <owner/repo> --match-head-commit "$head_sha"   # merge style of the profile
```

Exit 1 is step 1 again, not a retry. Before the merge, re-read the epic or sibling tickets that could
raise the level (a sibling at R3 in the same change set makes this one R3).

## Known failure modes

- Two tickets of one wave pick the same migration number: check the real highest number on the
  integration tip right before each merge; renumber the later one by hand, never prefer one silently.
- A new service passes every PR check and fails to deploy: watch the real deploy run of the merge
  commit to its end (Step 7); a merge is not a delivery.
- A shared or production resource (deploy dispatcher, shared environment file) needs its own explicit
  owner OK for that exact action; a broad "ship everything" does not cover it.
