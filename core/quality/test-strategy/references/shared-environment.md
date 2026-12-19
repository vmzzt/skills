# Environment checklist: tests in a shared box

Read on demand from `test-strategy` step 5 and `finish-line` step 2, by any agent that runs tests,
builds or capped jobs on a machine other agents use. Each item is a failure that already cost a
wrong "compile error" or a lost hour.

1. **Never work in a clone other agents read.** The main clone is what every agent loads skills and
   code from. Do the work in your own worktree, from the base fetched now:
   `git fetch -q && git worktree add ../<repo>-<topic> -b <branch> origin/<base>`. Do not change the
   branch, the index or the files of the main clone; one writer per worktree. Remove the worktree after
   the merge.
2. **A user-level systemd needs its runtime dir.** `systemd-run --user` (the memory and time caps of
   a test process) fails or talks to the wrong bus without it. Before the first capped run:
   `export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"`. If `systemd-run --user --wait true`
   still fails, say `not covered: cap, <reason>` and run the test with `timeout`, never uncapped.
3. **One build directory per worktree when builds run in parallel.** A shared `target/` (Cargo), `build/`,
   `.next/` or `dist/` gives false compile errors and stale artifacts that look like your change:
   `export CARGO_TARGET_DIR="$PWD/.target"` inside each worktree (the same for the build dir of other
   tools). Add the folder to the ignore file. A compile error that vanishes when the directory is
   clean is the environment, not the code: report it as such, with the command that proved it.
4. **Name what was shared.** The test report says the worktree path, the build directory and whether
   another job ran at the same time. A result from a shared directory is `not covered`, never green.
