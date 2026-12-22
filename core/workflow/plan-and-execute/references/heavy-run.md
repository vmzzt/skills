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
| 2 | bad input, or the drift could not be measured | fix the line |
| 3 `refused` | the result would be thrown away | run the command the line prints, then the same line again |
| 124 | deadline | `debugging`; a longer `--deadline` needs the measured time of a green run |

- Name: one per command (`suite`, `e2e`, `quality`). The name is the gate: another command under a
  name that is green is answered as green.
- Base: `origin/<base>`, compared with `git ls-remote`. A fetch made one minute ago proves nothing.
- Drift: `--max-behind` is `limits.base_drift_commits` of the profile (default 20).
- Output that stops growing for `--stall-min` minutes (default 15) is reported and the command goes on.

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
the proof run again. Without it, a proof of the whole wave would stay green after a change in another
PR. A PR that moves after the freeze stops every gate of the wave until `freeze` runs again; the line
`falls: ...` names the gates to repeat, the others stay green. Take the line of a PR out of the file
once it is merged.

## Queue

One queue per user of the machine, one slot by default. `--slots 2` only when the machine holds two
heavy commands; then normal gates never take the last slot, so the critical one starts at once. Every
caller passes the same number: the smallest one in play wins. A runner that dies frees its slot and
its command dies with it.

`runs.jsonl` in the state folder has queued, start, end and exit of each run: the cost of each gate and
of the wait. It never has the command.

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
