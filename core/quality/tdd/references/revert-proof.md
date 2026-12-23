# Regression proof

Goal: show that the new test catches the bug. The fix is reverted, the test must go red for the
reason of the rule, then the fix is restored and the test goes green again.

## Single-part fix (fix not committed yet)

```bash
<test command> ; echo "with fix: exit $?"                         # must be 0
P="$(git rev-parse --git-path fix.patch)"                          # one per worktree; a fixed /tmp name is shared by every agent
git add -N <new fix files>                                         # an untracked fix file enters the diff
git diff HEAD -- src/orders/charge.ts > "$P"             # fix files only (staged too), never the test
git apply --stat "$P"                                    # lists every fix file, else stop
if git apply -R "$P"; then <test command>; echo "without fix: exit $?"; else echo "REVERT FAILED: no red run"; fi   # must be non-zero
if git apply "$P"; then <test command>; echo "with fix again: exit $?"; else echo "RE-APPLY FAILED"; fi   # must be 0
```

The red run must fail by an assertion whose message is the rule ("charged twice"); a test file in
the patch proves nothing about the fix. `REVERT FAILED` means the test never ran without the fix:
there is no red run to report; make the patch apply and run again.

## Fix with several parts

Revert each part alone. Make one patch per part against HEAD (new files with intent-to-add first, so
staged, unstaged and new parts are all in it), keep only the hunks of that part, reverse-apply it, run
the test, re-apply it, and fill the table:

```bash
git add -N <new fix files>                                         # a new fix file enters the diff
git diff HEAD -- <part file> > <part>.patch                       # then edit it to keep only this part
git apply --stat <part>.patch                                      # lists the part, else stop
if git apply -R <part>.patch; then <test command>; echo "without the part: exit $?"; else echo "REVERT FAILED: no red run"; fi   # must be non-zero
if git apply <part>.patch; then <test command>; echo "with the part again: exit $?"; else echo "RE-APPLY FAILED"; fi   # must be 0
```

```
| reverted part | result without it | matched message |
|---|---|---|
| part-lock.patch | FAIL (exit 1) by assertion | yes |
| part-mark.patch | PASS (exit 0): test does not catch this part | n/a |
```

A part that stays green when reverted is either dead code or uncovered. Add a test that catches it, or
remove the part from the fix.

## Fix already committed

Use a throwaway worktree on the fix commit and reverse only the fix files there; never rewrite shared
history. `git revert` takes no paths: reverse the diff of the fix commit for those paths instead. A
fresh worktree has no installed dependencies: install them from the lockfile there first.

```bash
git worktree add --detach ../proof <fix-commit>
cd ../proof && git diff <fix-commit>^ <fix-commit> -- <paths> > ../proof.patch
if git apply -R ../proof.patch; then <test cmd>; echo "without fix: exit $?"; else echo "REVERT FAILED: no red run"; fi   # must be non-zero
```

Remove the worktree in a separate command after checking the path.

## Right reason

Only an assertion failure is a red for the right reason: `AssertionError` (Python, Node `assert`,
chai and vitest), pytest `E   assert`, `Failed: DID NOT RAISE`, jest and vitest `expect(...)` with
`Expected` and `Received`, Go `x_test.go:N:` lines (t.Errorf, testify), xUnit `Assert.X() Failure`,
NUnit `But was:`, JUnit `AssertionFailedError`, Rust `assertion failed`, PHPUnit `Failed asserting`.
Anything else is `red for another reason` and proves nothing: any other exception (`AttributeError`,
`NameError`, `TypeError`, `KeyError`, `ReferenceError`, `NullPointerException`, a Go `panic`), a build
or collection error (`SyntaxError`, `ImportError`, "Cannot find module", "error TS", `undefined:`,
`[build failed]`, fixture not found, "no tests ran"), pytest exit 2, 4 or 5, shell exit 126 or 127, or
no assertion line at all.

Before the red run, write the words of the rule you expect in the failure message ("charged twice").
Read the red output and find them in the assertion lines, not in the test name or a path (`negative`
in `test_rejects_negative_amount` does not count). A generic word (`Error`, `FAIL`, `assert`,
`AssertionError`, `Expected`, `failed`) or a text that is also in the green run is no match. Paste the
matched line next to the exit code.

When the bug IS a crash (the buggy code raises `KeyError` and the test expects the right value), say so
in the table: `red by KeyError 'currency' (the bug is the crash)`. Any other exception still fails.

A test that imports a name the fix creates goes red by `ImportError` or `AttributeError`: import only
what exists before the fix. A home-made runner that catches the assertion must print its type
(`FAIL <name>: AssertionError: <message>`), or the red run shows no assertion line. A fix that adds a
new file: `git add -N` puts it in the patch, so the reverse apply removes it for the red run.

## What goes in the change description

```
How it was tested
| reverted part | how it fails |
|---|---|
| lock around charge | "order was charged twice" (1 failed, 12 passed) |
| idempotency key mark | "replay created a second payment" |
Flaky check: N/N green under load ("$SKILLS_DIR/plan-and-execute/scripts/heavy_run.py" run --name flaky-<test> --repo <wt> --base origin/<base> -- "$SKILLS_DIR/tdd/scripts/area_test.py" run --files <file> --report <report> --repeat N --load -- <cmd>), or 10/10 with "$SKILLS_DIR/tdd/scripts/flaky.sh" -n 10 for a test that needs no load
```

## A new lint or CI check

The same proof, for a check instead of a test: the check must fail on a real past mistake and pass
on the fix. Find the commit that had the mistake (`git log -S'<construct>' -- <path>`). The check is
new, so neither old commit has it: run the check of this checkout, by absolute path, on a throwaway
worktree of that commit and of the commit that fixed it:

```bash
CHECK="$(pwd)/<rule, config or script of the new check>"
git worktree add --detach ../proof-bad <commit that had the mistake>
(cd ../proof-bad && <check command that reads "$CHECK">); echo "on the mistake: exit $?"   # must be non-zero, with the message of the check
git worktree add --detach ../proof-good <commit that fixed it>
(cd ../proof-good && <check command that reads "$CHECK">); echo "on the fix: exit $?"      # must be 0
```

A script that finds the tree from its own path reads this checkout, not the worktree: pass it the root.

The failing run must print the message of the check, naming the replacement. A check that passes on
the mistake, or fails for another reason (crash, missing tool, exit 126 or 127), proves nothing. Remove both worktrees
after. Paste both lines. Method of the ladder: `correction-ladder.md`.
