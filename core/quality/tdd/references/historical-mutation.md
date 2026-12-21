# Mutation from the bug history

Read on demand from `tdd` step 8. Classic mutation tools apply generic operators (`<` to `<=`,
remove a call). This method adds a few realistic mutants built from the bugs the project already
had: if this code base broke a certain way before, a test should notice the same kind of break in
the code that changed now. It complements `references/mutation.md`, it does not replace it.

Use it on R2 and R3 changes, on modules with a history of fixes, and when the mutation tool of the
adapter is missing or its survivors look artificial. Roles: `mechanical` mines and validates;
`strong` reads the similar fixes and writes or reviews the mutants; `standard` writes the tests that
kill them.

## 1. Mine the fixes of the area

```bash
"$SKILLS_DIR/tdd/scripts/fix_history.py" --repo . --paths src/billing/discount.py,src/billing/coupon.py --since 2024-01-01
```

The script lists commits that touch the given paths and look like bug fixes: the message scores
on fault words (fix, bug, crash, overflow, off by one, race, leak, null, regression, wrong) and loses
points on noise words (typo, lint, formatting, rename, bump, revert, wip) and on a non-fix commit type
(docs, test, ci, build, chore, style, refactor, perf); merges and large commits are dropped. Each row carries the score and the words that matched, so the list can be
audited. It is a candidate list, never a verdict: read each commit and keep only real fixes of a
behavior (a confirmed bug, a fix in this function, not plumbing).

No history (new repository, squashed import): skip this method and say so in the report.

## 2. Find the fixes that resemble the changed code

For each changed function, keep 3 to 5 confirmed fixes that look like it: same module or layer, same
kind of logic (a boundary, a loop over a collection, a state transition, a parser, a money rule),
same collaborators. A text search over the fix diffs (`git log -p -G<pattern> -- <paths>`) is
enough for a small history; a larger one can use any retrieval the team already runs.

## 3. Write 3 to 5 realistic mutants

Each mutant re-introduces, in the changed code, a fault analogous to one of the fixes found:

```
Mutant M<n>: <file>:<line>
Diff:        <unified diff of at most 3 changed lines>
Fault:       <what breaks for the user, one sentence>
Inspired by: <commit sha> "<subject>" (what the original bug was)
```

Rules: on a changed line or next to it; observable behavior changes (no edit of a log line, a
comment or whitespace; no unreachable code); no duplicate of another mutant; each one cites the fix
that inspired it. An agent that writes them gets the function, the similar fixes and these rules,
with no tools and no write access to the repository.

## 4. Validate each mutant in a throwaway worktree

```bash
M="$(pwd)/m1.patch"                              # absolute: git -C reads a relative path inside the worktree
git worktree add --detach ../wt-mutant HEAD      # HEAD holds the change; install the dependencies there first
if ! git -C ../wt-mutant apply "$M"; then echo "m1: not applicable: no run"
elif ! (cd ../wt-mutant && <build command>); then echo "m1: does not build: no run"
else (cd ../wt-mutant && <area test command>); echo "m1: tests exit $?"; fi   # 0 survived; non-zero by an assertion: killed
git -C ../wt-mutant checkout -- . && git -C ../wt-mutant clean -fd   # reset before the next mutant
git worktree remove ../wt-mutant                                        # at the end
```

First run the area tests in the worktree with no mutant: they must pass (baseline). The main
checkout never changes; compare `git status` before and after. Outcome per mutant:
`not applicable`, `does not build`, `killed`, `survived`, `timeout` (inconclusive, never killed).

## 5. Kill with a test from the source of truth

A survivor is a gap until shown otherwise. Write the test that kills it with its expected value
taken from the requirement or contract (`references/expected-values.md`), never from the mutant's or the
current code's output. Rerun that mutant: killed. A survivor that is equivalent gets one line why.
A survivor the change does not close becomes a tracker item with the mutant diff and the fix that
inspired it.

## 6. Report

```
Historical mutation: <k> fixes mined, <j> confirmed similar | mutants <n>
| mutant | inspired by | outcome | test that kills it, or tracker item, or equivalent reason |
Not covered: <functions without similar fixes, build failures>
```

## Source

Method adapted from the open source tool `bcore-mutation-rag` (MIT,
https://github.com/brunoerg/bcore-mutation-rag, read at commit `ae63ce2`): mine fix commits, label
confirmed bugs, retrieve the ones similar to a target function, ask a model for realistic mutants
with diff, explanation and inspiring commits, validate in throwaway git worktrees. No code was
copied; the steps above are written for any language.
