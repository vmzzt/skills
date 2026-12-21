# Prose audit of agent instruction files

Prose is a cost: every sentence is read on every run, and nothing fails when an agent skips it. The
audit keeps only the sentences that change what an agent does and that no check can carry.

Scope: every text an agent reads as an order: `AGENTS.md`, `CLAUDE.md`, rules folders, the body of each
`SKILL.md`, profile house rules. Default: the whole repository; or the paths the owner names. Read
only; the edits are a proposal for the owner (`session-retro` Never).

## 1. Inventory

List each file with its size in bytes (the total is the baseline for the report). Split each file into
claims: one rule, one fact, one order per row. Do not audit paragraphs.

## 2. Classify each claim

| Class | Test | Action |
|---|---|---|
| Restates the code | The code, a type, a package script or `--help` already says it | Delete |
| Already enforced | A linter, compiler, hook or CI job fails when the claim is broken | Delete the prose; keep the pointer in the rule table if the owner wants one |
| Enforceable, not enforced | A lint, type, test or script could fail on a violation | Build the check (ladder: `tdd/references/correction-ladder.md`), prove it on a real past mistake, then delete the prose |
| Judgment call | No check can see the case (taste, trade-off, what to ask the owner) | Candidate to keep: go to step 3 |

Never delete an operational, risk or security rule because a check "could" exist: it stays until the
check exists and passes. Never leave the prose beside the check that replaced it.

## 3. Does the surviving prose change behavior

For each kept judgment call, a small experiment, not an opinion:

1. Pick one real past task where the sentence should matter and a way to grade the result without
   reading the agent's explanation (a probe test, a diff property, a checklist read by another agent).
2. Write the keep rule first: for example, keep the sentence only when runs with it beat runs without
   it by a stated margin, with no regression.
3. Run at least 3 fresh runs per arm (with the sentence, without it) on the same commit, in isolated
   worktrees. Grade the diffs blind: strip arm names, branch names and agent notes before grading.
4. Read the transcripts: a run that opened the answer, history or a sibling branch is void.
5. Apply the rule: a sentence that missed the bar is deleted. Do not argue it back.

A sentence not yet tested stays and is marked `untested`; the table never shows a keep as proven
when it was only classified.

## 4. Report: the table

`rule | file | enforceable? | check | kept because (experiment result)`

One row per claim that is not deleted as a restatement. Then: bytes before and after, the rules that
became checks (each with the commit where its check fails), the rules deleted, and the rules kept as
`untested`. A failure seen in several runs becomes a test, type or lint, not a new sentence.

The first audit of this repository is `evals/PROSE-AUDIT.md`.
