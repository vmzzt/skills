# Correction ladder: fix a repeated mistake at the highest level that works

A mistake class is a mistake that happened twice (two commits, two review comments, two reverts).
Treat the next agent as a reader that opens only the files it needs, copies the nearest example and
takes the shortest path that compiles. A correction is good when that reader cannot repeat the
mistake, not when a sentence tells it not to.

## The ladder

Start at step 1. Stop at the first step that works and write why the steps above it did not.

| Step | Fix | Example |
|---|---|---|
| 1. Architecture | One owner per piece of state, one supported way per task; hide internals so the wrong import fails; one source of truth instead of lists kept in sync by hand; delete the old way and the dead code an agent would copy | Two modules write the same cache: keep one, delete the other |
| 2. Types | Make the bad state impossible to write | A money value typed as a number: a `Money` type with no arithmetic on raw numbers |
| 3. Lint or CI check | A check that fails with a message naming the file, type or function to use instead. Method: `class-rule.md` | `no-restricted-imports`: "use `db/orders` instead of `db/raw`" |
| 4. Test | A test of the behavior, not of the internals. Delete or fix a test that stays green when the behavior breaks | A contract test at the shared point |
| 5. Document | Only for a judgment call that no check can see. Nothing fails when an agent skips a sentence | "Prefer the smaller change when two designs both fit" |

A rule written at step 5 for something a step 1 to 4 fix could cover is the mistake this ladder
exists to stop.

## A check is proven on a real past mistake

A new lint or CI check is accepted only when it fails on the commit or diff that had the mistake
(`revert-proof.md`, section "A new lint or CI check"). A check that has only been run on code written
for the test proves the fixture, not the class.

- Same command locally, in pre-commit and in CI (`quality-gate` step 3 runs it). A check nobody runs
  is a sentence.
- The message names the replacement. "Do not use X" teaches nothing; "use `fetchOrders` from
  `api/orders`" ends the loop.
- When the pattern is already common in the tree, the check fails only on added occurrences: reuse the
  `quality-gate` ratchet (`ratchet.py`), so the fix of the old sites is a separate, ordered job.
- An exception sits on the offending line with a reason, an expiry date and the person who approved
  it. An exception with no expiry is a hole; the check fails when the date has passed.

## The rule and what enforces it table

Keep one table in the agent instruction file (`AGENTS.md`, `CLAUDE.md`), one row per rule:

| Rule | Enforced by | Level | Proof |
|---|---|---|---|
| Orders are read only through `api/orders` | lint `no-restricted-imports` in CI | 3 | fails on commit `a1b2c3d` |
| Pick the smaller change when two designs fit | nothing (judgment call) | 5 | n/a |

- A rule whose `Enforced by` is `nothing` is allowed only when no check can see the case. Otherwise it
  is a repeat waiting to happen.
- When someone corrects an agent: fix the mistake, then add the rule and its enforcer in the same
  change. If the rule was already in the table with enforcer `nothing` and it was broken again, that
  is a repeat: move it up the ladder in the same change.
- Drop a row when the mistake can no longer be written (the ladder reached step 1 or 2).

## Report

One line per class: `class | evidence (the two occurrences) | level picked | why the higher levels did
not work | proof (commit where the check fails)`.
