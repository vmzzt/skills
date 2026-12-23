# Heavy commands: one door

Read from `plan-and-execute` Step 5.6 and `ship-wave` Step 4. `heavy_run.py --help` has every option.

A heavy gate is lost time when the code or the base moves under it, when it runs twice for the same
code, or when the gate that holds the delivery waits behind one that does not. The script checks the
first two before it starts and orders the third. No text asks the agent to remember them.

## What stops it, and what to do

| Exit | Meaning | Next step |
|---|---|---|
| the code of the command | it ran | read the output; red goes to `debugging` |
| 0 with `already green at hh:mm` | same name, content and base, last result green | use that result; `--again "<reason>"` only for a cause outside the code (new rules on the server, a flaky run) |
| 1 with `the code changed during the run` | a file or HEAD moved under the command | close the code, then the same line again; what the tool generates goes in `.gitignore` |
| 2 | bad input, a call from another worktree, or a place where it cannot work (below) | fix the line |
| 3 `refused` | the result would be thrown away | do what the line says, then the same line again |
| 124 | deadline | `debugging`; a longer `--deadline` needs the measured time of a green run |

- No remote, or no `flock` (Windows): exit 2, and there is no gate here to go through. Then
  run the command directly, one at a time, and write its command, sha and exit code in the ledger.
- Name: one per command (`suite`, `e2e`, `quality`). In the same worktree the name with another command is refused;
  `--again "<reason>"` when the command of the gate really changed. Keep a date or a counter out of the command.
- Uncommitted code: commit only the files of the task. In the worktree of another agent, its owner decides.
- Base: `origin/<base>`, compared with `git ls-remote`. A fetch made one minute ago proves nothing.
  A base that moves while the gate waits is fetched, and the gate keeps its place unless the drift says update.
- Drift: `--max-behind` is `limits.base_drift_commits` of the profile (default 20).
- Output that stops growing is reported and the command goes on: `--stall-min` is `limits.stall_min` (default 15).

## A wave

```bash
hr="$SKILLS_DIR/plan-and-execute/scripts/heavy_run.py"
cat wave.txt
#   api#12  ../api-12  origin/dev
#   web#34  ../web-34  origin/dev
"$hr" status --wave wave.txt     # each day, first thing: the base and the state of every PR
"$hr" freeze --wave wave.txt     # code and review closed in all of them
"$hr" run --name quality --repo ../api-12 --base origin/dev --wave wave.txt -- <command>
"$hr" run --name e2e --repo ../web-34 --base origin/dev --wave wave.txt --joint --priority critical -- <command>
```

Keep `wave.txt` outside the worktrees: inside one it is an uncommitted file, and every gate there is refused.

`--joint` says the command reads every PR: all of them are checked, and a change in any of them makes
the proof run again. Forgetting `--wave` in a frozen worktree prints
a warning. Without `--joint`, a proof of the whole wave would stay green after a change in another
PR. A PR that moves after the freeze stops every gate of the wave until `freeze` runs again; the line
`falls: ...` names the gates to repeat, the others stay green. Take the line of a PR out of the file
once it is merged.

## Queue

One queue per user of the machine, one slot by default. `--slots 2` only when the machine holds two
heavy commands; then normal gates never take the last slot, so the critical one starts at once. Every
caller passes the same number: the smallest one in play wins. At the deadline and at a
signal the command ends with all its descendants, also those of a `timeout` inside it. A runner that is killed
keeps its slot until none of them is alive. Work sent to another machine is out of reach: end it there.

After a green full run, `rerun_scope.py --repo <wt> --base origin/<base> --gate <name> -- <gate.pre_pr>` says if a later change needs it
again (`ship` Step 1, "Pre-PR check"). It reads the green commit from the register: a gate that ran bare has none, and one that ran in a subfolder does not count.

`runs.jsonl` in the state folder has commit, folder, queued, start, end and exit of each run: the cost of each gate and
of the wait. Of the command it has only the sha256.

## A house that already has its queue

Put `heavy_run.py` in front and leave the rest of the line as it is:

```bash
house-queue -- npm run test:all                                                       # before
"$hr" run --name suite --repo "$wt" --base origin/dev -- house-queue -- npm run test:all   # after
```

- Always this order, never the reverse: a command that holds the house lock and calls `heavy_run.py`
  waits for a slot whose owner waits for the lock.
- The house queue decides who goes first: pass its number of slots plus one in `--slots`, or keep the
  default and let this queue decide.
- The deadline counts from the start of the command, so it includes the wait inside the house queue.
