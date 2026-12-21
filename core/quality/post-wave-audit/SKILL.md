---
name: post-wave-audit
description: >-
  Audits the integrated main after a batch of merges, the combined state that review PR by PR never
  sees: provenance of each merge, claims checked on the final SHA, interactions between PRs, docs and
  version. Mandatory before a push or tag when the batch passes 3 tickets; short mode after a refactor.
  Not a PR review (review) nor the wave loop (ship-wave). Gatilhos "auditoria pós-onda", "revisa a main
  depois dos merges", "bug de interação entre PRs", "antes da tag", "post-wave audit", "integrated main".
---

# post-wave-audit

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Each PR passed review alone. The bug that remains lives between them: two PRs that touch the same
helper, a default one PR changes and another reads, a test that a mock from a third PR now masks.
This skill reads the integrated range once, as one change. Read-only: it reports; fixes go through
`debugging` and `tdd` as new PRs. Called after the merges of `ship-wave` (before the deploy of the
integration branch) and before the tag of `delivery-pipeline`.

Roles: `mechanical` runs the script; `strong` judges interactions (Step 3). A reviewer gets the range
and the final code, never the PR authors' summaries as proof.

## Step 0. When

1. The batch has more than 3 tickets, or a tag or deploy follows it: the audit is mandatory before the
   push or the tag.
2. A batch of 3 or fewer merges: Step 1 and Step 3 only. After a large refactor of one PR: short mode,
   Steps 1, 2 and 4 on that one change.
3. The range: the tag or SHA before the wave up to HEAD of the integrated branch (`--base` and `--head`).

## Step 1. Provenance and overlap (script)

`"$SKILLS_DIR/post-wave-audit/scripts/wave_scan.py" --repo . --base <tag-or-sha>` lists every merge in
the range with its PR, the files touched by more than one merge, reverts, a same-subject duplicate,
schema, lockfile, workflow and profile files, and whether the changelog was touched. Every merge must
trace to an approved ticket; a commit with no PR or ticket is a finding. A file in the overlap list is
the first place to read in Step 3.

## Step 2. Claims on the final SHA

For each PR, take its description claims (what it fixes, what it keeps, "tests added") and check each
on the final SHA, not on the PR head: the test still exists and still fails without the fix, the
behavior still holds after the later merges. Table: PR | claim | check run on the final SHA | result.
A claim that no longer holds is a finding even when its PR was green.

## Step 3. Interactions between PRs

For every overlapped file and every pair of PRs that share a concept, read the combined code against
the classes in `references/interactions.md` (invariant bridge, helper drift, combined defaults, order
and lifecycle, shared resource, schema, test masked by another PR's mock, duplicate work or a revert
that left a trace). A finding names both PRs, `file:line` and a scenario that fails on the final SHA.
Run the area tests of the overlapped files, then the full gate once on the final SHA.

## Step 4. Docs and version

Docs ledger: each user-visible change has its doc and changelog line (the script prints which merges
touched the changelog); a doc that describes the pre-wave behavior is a finding. Suggest the version
from the diff (patch, minor, major) with the reason; the owner decides the number.

## Step 5. Verdict

```
Post-wave audit <range> | merges: <n> | overlapped files: <n>
Findings: <PR a x PR b, file:line, scenario, fix direction> ...
Claims table | Docs ledger | Suggested bump: <level> because <diff reason>
Verdict: Block the push | Fix first | Pass
```

Block when a claim fails or an interaction breaks on the final SHA. Pass only with the full gate
green on that SHA, read from its summary line; say what was not run.
