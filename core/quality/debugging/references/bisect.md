# Bisect between tags

Method loaded on demand by `debugging` (step 2) when the change that broke something is unknown.
Script: `scripts/bisect-tags.sh` (it lives in `debugging/scripts/`).

## Finding a regression

### 1. Write the reproduction command

One command that exits 0 when the behavior is right and non-zero when the bug shows. Prefer the new
regression test from `tdd` (written red first). Exit `125` when the commit cannot be tested (does not
build), so bisect skips it instead of blaming it.

```bash
# example wrapper: build failures are skips, test failures are bad
make build >/dev/null 2>&1 || exit 125
<run the single test>
```

### 2. Run the bisect

```bash
"$SKILLS_DIR/debugging/scripts/bisect-tags.sh" --test "<command>" --pattern 'v*'            # finds the newest good tag itself
"$SKILLS_DIR/debugging/scripts/bisect-tags.sh" --test "<command>" --good v1.4.0 --bad v1.4.2  # when the range is known
```

The script works in a temporary detached worktree (current checkout untouched), confirms the bug at
`--bad`, tries tags from newest to oldest until one passes, runs `git bisect run`, and prints the
first bad commit, the tags that contain it, the bisect log and the command to remove the worktree.
Remove the worktree in a separate command after reading the path.

### 3. Read the result

- First bad commit found: open its diff. The cause is in that diff or in how it meets older code.
  Continue in `debugging` step 4 (trace to the source) with this evidence.
- Bug present at every tag tried: the reproduction command may be wrong, or the bug is older than the
  window. Widen `--max-tags` or give `--good` explicitly.
- Many skips: the history has broken builds; narrow the range by hand or fix the build wrapper.
- Bug depends on environment or data, not code: bisect points to nothing useful. Compare environments
  instead (versions, config, data created by the old release).

### 4. Close

Every regression found this way follows `tdd` step 5: test red without the fix, fix, regression proof,
new patch tag after the proof on the target.


## Read the evidence fully

- Read the whole error and stack trace: file, line, code, the first error (not the last cascade). Say
  which line is the first error and name the later lines (retries, timeouts, backlog) as cascade.
  The first error is the earliest exception or ERROR line in time order; an earlier WARN or INFO line
  that shows the bad value is a clue for the trace back of step 4, not the first error.
- What changed: `git log` since the last known good state, dependency and lockfile changes, config and
  environment differences, infrastructure upgrades. Something worked before and the breaking
  change is unknown: bisect between tags in a throwaway worktree with `"$SKILLS_DIR/debugging/scripts/bisect-tags.sh" --test
  "<repro command>" --pattern 'v*'` (exit 0 good, 1 bad, 125 skip for build failures). Read the first
  bad commit, confirm it by reverting it alone, remove the worktree. Method: `references/bisect.md`.
- Installed dependencies match the lockfile? A stale install invalidates every run.
