# Bisect between tags

Method loaded on demand by `debugging` (step 2) when the change that broke something is unknown.
Script: `scripts/bisect-tags.sh` (it lives in `debugging/scripts/`).

## Finding a regression

### 1. Write the reproduction command

One command that exits 0 when the behavior is right and non-zero when the bug shows. Prefer the new
regression test from `tdd` (written red first). The bisect runs in a fresh worktree of each old commit:
the new test does not exist there and no dependency is installed. So keep the wrapper and a copy of the
test OUTSIDE the repository and pass the wrapper by absolute path (`--test "bash /abs/path/repro.sh"`).
Exit `125` when the commit cannot be tested (install or build fails), so bisect skips it instead of
blaming it. The script resets the worktree after each run.

```bash
# /abs/path/repro.sh
<install from the lockfile> >/dev/null 2>&1 || exit 125
<build command> >/dev/null 2>&1 || exit 125
mkdir -p <folder of the new test> && cp /abs/path/<new test file> <folder of the new test>/ || exit 125
timeout 300 <run the single test>   # a hang is exit 124: bad, never a stuck bisect
```

The script prints the last lines of the run at `--bad`. They must show the reported symptom, not a
missing file, module or command; if not, fix the wrapper before trusting the table.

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
- Bug present at every tag tried: read the test output log first. A test file or module missing at the
  old commits is the usual cause (step 1). Only then the bug is older than the window: widen
  `--max-tags` or give `--good` explicitly.
- Many skips: the history has broken builds; narrow the range by hand or fix the build wrapper.
- Bug depends on environment or data, not code: bisect points to nothing useful. Compare environments
  instead (versions, config, data created by the old release).

### 4. Close

Every regression found this way follows `tdd` step 5: test red without the fix, fix, regression proof,
new patch tag after the proof on the target.
