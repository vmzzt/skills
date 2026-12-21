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
5. **A resource with one slot takes an exclusive lock.** A heavy build, a GPU, an emulator or a device
   that fits one job at a time is guarded by `flock` on a lock file outside the repository, so a second
   agent waits instead of running two builds at once and failing both:
   `flock --timeout 1800 "${XDG_RUNTIME_DIR:-/tmp}/<resource>.lock" <command>`. A preflight of one
   second (is the resource free, is the tool there) comes first; when it fails, fall back to running the
   command directly and say so in the report. The lock is released by the process ending, never by hand.
6. **A subagent log lives outside the repository, with secrets removed.** Write the full log of a
   subagent or a long run under the temporary or state folder of the user (never in the worktree, where
   `git add -A` would commit it), delete token-like strings before saving (`sed -E` over the names the
   profile lists), and put only a short summary and the log path in the report.
