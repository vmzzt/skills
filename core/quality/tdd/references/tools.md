# Tools: tdd

Proving that a test catches the bug needs no special script: run the test without the fix and see it
fail, then with the fix and see it pass. Mutation testing, when the profile asks for it, uses the
mature tool of each language.

| Job | Tool |
|---|---|
| Red without the fix, green with it | git and the test command of the adapter |
| Mutation testing | Stryker (JavaScript, TypeScript, C#), mutmut (Python), cargo-mutants (Rust) |

## Fast lane (bug fix, local)

Keep the fix in production files and the test in test files, both uncommitted:

```bash
git status --short                                    # inventory: modified, staged and new (??) fix files
git add -N <new fix files>                            # a new file enters the diff (intent to add)
P="$(git rev-parse --git-path fix.patch)"                          # one per worktree; a fixed /tmp name is shared by every agent
git diff HEAD -- src/ > "$P"                # only the production change, staged or not
git apply --stat "$P"                       # must list every fix file; missing one: stop
if git apply -R "$P"; then <test command>; echo "without fix: exit $?"; else echo "REVERT FAILED: no red run"; fi   # must be non-zero
if git apply "$P"; then <test command>; echo "with fix: exit $?"; else echo "RE-APPLY FAILED"; fi   # must be 0
```

`git diff` alone misses a staged change and an untracked file: the patch comes out short or empty
and the red run never happens.

Paste both lines in the PR. A test that passes without the fix does not prove the fix.

## Slow lane (mutation testing on the changed module)

```bash
npx stryker run --mutate "src/billing/**/*.ts"
mutmut run            # paths to mutate in [tool.mutmut] of pyproject.toml
cargo mutants --file src/billing.rs
```

## Reading the result

- Red run: the test fails for the reason of the bug (the assertion of the expected value), not for an
  import error or a missing fixture.
- Mutation: each surviving mutant is a line no test checks; add a test or explain why it is equivalent.

## Only a human decides

- Whether an equivalent mutant is really equivalent.
- The mutation score target of the project, stated against the raw score (`references/mutation.md` section 5).

## Sources (checked 2026-12-09)

- https://git-scm.com/docs/git-apply
- https://stryker-mutator.io/docs/
- https://mutmut.readthedocs.io/
- https://mutants.rs/
