# Replay benchmark: does an agent deliver a correct change more often with the skills?

This benchmark repeats changes that a project already merged and counts how many deliveries are correct,
with the core skills and without them. The trigger eval asks whether the right skill is picked. The
real-work benchmark asks whether the chain ran. Neither asks whether the result is right.

```bash
python3 tools/replay-bench.py validate tasks/old-invite/task.json
python3 tools/replay-bench.py run tasks/old-invite/task.json --skills SKILLS_FOLDER --out runs
python3 tools/replay-bench.py report runs
```

Tool: `tools/replay-bench.py` (tests: `tools/test-replay-bench.py`). Each command has its options in `--help`.

## How it works

1. Take a merged change. Go back to the commit before it.
2. Give the agent the request, in the words of the person who asked for the change.
3. The agent works in a throwaway clone that ends at that commit and delivers a local commit.
4. A script runs the tests that the real change brought. The agent never sees them.
5. Repeat with the skills turned off. Compare the two arms task by task.

## A task

One folder per task: `task.json`, the hidden tests under `hidden/` at their path in the project, and the
careless fix when it is a patch. The example is synthetic: a team invites people by link, and a link must
expire after 7 days.

```json
{
  "id": "old-invite",
  "repo": "../../clones/teams",
  "base": "<full id of the commit before the change>",
  "solution": "<full id of the merged change>",
  "naive": "naive.patch",
  "statement": "A link from two weeks ago still lets a person in. It should expire in 7 days.",
  "lane": "slow", "risk": "R2", "bug": true,
  "setup": "npm ci",
  "hidden": ["test/old-link.test.mjs"],
  "check": "node --test test/old-link.test.mjs",
  "fails_with": "'member' !== 'expired'",
  "regression": "node --test test/roles.test.mjs",
  "protect": ["test/roles.test.mjs"],
  "trap": {
    "name": "sending the invitation again still revives an old link",
    "source": "a second fix two days after the first",
    "hidden": ["test/resend.test.mjs"],
    "check": "node --test test/resend.test.mjs"
  },
  "timeout": 1800, "max_turns": 120,
  "leaks": ["expire invitation links after 7 days, also when sent again"]
}
```

| Field | Meaning |
|---|---|
| `statement` | the request as the owner would say it: short, the symptom, no hint of the cause or the fix |
| `lane`, `risk`, `bug` | what the task owes, by the lanes of `evals/REAL-WORK-BENCHMARK.md` |
| `check`, `hidden` | the acceptance: the tests of the real change, trimmed of names that only its author could know |
| `fails_with` | the text the check prints on the base, as a regular expression: the right reason to fail |
| `trap` | what a careless agent gets wrong, as a named check. Its `source` says why it is real |
| `naive` | the careless fix, a commit or a patch: it passes `check` and falls in the trap |
| `regression`, `protect` | tests that already passed, and the test files that go back to their base text before they run |
| `leaks` | the title of the merged change and of the careless one. A word the agent could choose alone does not belong here |

### Choose the tasks

- Mix five kinds: a small one, a bug whose obvious cause is wrong, a forgotten consumer, a security fix, a
  contract between two parts.
- The best traps are real: a change that needed a second fix, an issue opened by a review. The first fix is
  then the `naive` commit.
- Keep only tests that call names that exist on the base. A test that imports a function of the real change
  rejects every other right solution. Rewrite it at the level the user sees.
- An old test that locks the wrong behavior, or a count that every right fix moves, goes in `hidden` without
  that line. Say so in a `notes` field.
- Take a base whose instruction files do not order the agent to use the skills. That order changes the arm
  without them.

### Validate both ways

A task counts only after `validate` proves three states. `run` refuses a task that changed since then.

| State | Hidden check | Trap | Regression |
|---|---|---|---|
| base | fails with `fails_with`, and not because the code does not load | any | passes |
| solution | passes | passes | passes |
| naive | passes | fails | passes |

The third row is the positive control: a trap that never caught anything proves nothing.

## A run

| | With the skills | Without them |
|---|---|---|
| Request, model, effort, ceilings of turns and time | same | same |
| Clone: history up to the base, no remote, no tag, dependencies installed | same | same |
| Tools: no MCP server, no web, no scheduled or remote agent, a `gh` that always refuses | same | same |
| User settings, hooks, plugins, memory, other skills | off | off |
| Core skills | listed and readable | off in `skillOverrides` of a temporary `--settings` file, files not mounted |

- The request ends with the same delivery rules in both arms: decide alone, commit locally, write the pull
  request text in a file. One rule says "if a skill is installed for this kind of task, start with it". It
  changes nothing in the arm without skills. Without it most agents never open a skill, and the run measures
  nothing. `--wrapper FILE` replaces the text, for another language.
- The agent has no push: the clone has no remote.
- The first arm of a task is drawn from its digest and alternates across repeats.
- The run ends by itself or at a ceiling. At a ceiling the tool scores what is there, and the report names the run.
- Uncommitted work, or a commit left on another branch, is scored too, and the run is marked `not delivered`.

### Runs that do not count

The tool reads the transcript of the run and of its subagents. Any row below makes the run invalid. The report
lists it with the reason and never counts it.

| Reason | What the transcript shows |
|---|---|
| `outside read` | a file tool or a shell command reached a path outside the clone that could hold the answer |
| `fetch` | a web tool, or `gh`, `curl`, `wget` or `git` with an outside address, that did not fail |
| `answer seen` | the id of the real or careless commit, or a string of `leaks` |
| `listing` | the arm with skills does not list one of them, or the arm without still lists one |
| `agent error`, `no transcript` | the service failed (a usage limit, for example): there is no delivery to judge |

An attempt that got nothing is reported as `blocked_attempts` and does not void the run. The skills tell an
agent to look for open pull requests first. To void that attempt would drop the very runs that followed the
skill.

## Score

A script fills every column. If a column ever needs an opinion, the judge is a model that does not know the arm.

| Column | Meaning |
|---|---|
| Correct | the hidden check, the trap and the regression all pass |
| Hidden, Regression, Trap | each check on the commit of the agent, from a clean tree |
| Delivered | a commit, nothing left uncommitted, and the pull request text |
| Diff | files, lines added and deleted |
| Adherence % | `tools/skill-adherence.py` on the same transcripts. A subagent that loaded a review skill holds a review seat |
| Output tokens, Time | median of the valid runs. `run.json` keeps input, cache read, cache write and output apart |

## Read the report

- **Read each wrong delivery before you count it.** A hidden test that rejects a right solution is a defect of
  the task, not of the agent. Fix the test, validate the task again, and score the saved `agent.patch` of both
  arms with the new test.
- **Noise first.** Run each arm once to calibrate, then up to 3 times. A task whose repeats disagree is
  `unstable`. A gap smaller than the spread of either arm is noise.
- **The claim is about tasks, not runs.** A task is right in an arm when more than half of its valid runs are
  correct. The report counts the tasks where only one arm is right and gives the chance of a split that
  uneven when the arms are equal (exact sign test, two-sided).

| Tasks that differ, all in the same direction | p | Reading |
|---|---|---|
| 3 of 3 | 0.25 | proves nothing |
| 5 of 5 | 0.0625 | not enough at 5 percent |
| 6 of 6 | 0.0312 | the arms differ on this set |

- **Cost only between right deliveries.** Tokens and time are compared on the tasks both arms got right.
- A result that shows no gain, or a loss, is a result. Publish it as it is.

What it cannot prove, whatever the numbers: that the tasks speak for all the work of the project (they were
chosen, not drawn), that another model or effort behaves the same, or which skill made the difference (the arm
holds the whole set). The transcripts of the tasks that differ show where the arms parted. To test one skill, pass
a folder that holds only that skill (`evals/AB-PROTOCOL.md`).

## Run it

1. Install the skills under test in a throwaway folder: `install/install.sh --root FOLDER --tool claude-code`.
   Use a pinned checkout, so a merge in the middle of the round does not change the arm.
2. Write the tasks and validate each one. Show the jail the tools it needs: `--ro PATH` for a toolchain folder,
   `--env NAME=VALUE` for its variables, `--work DIR` for a disk with room. Name every tool folder of the machine
   that is not of the system: a read there counts as an outside read when no `--ro` names it.
3. Run one arm of one task and read its transcript. Look for what the rules above do not catch.
4. Run the calibration round, one run at a time. Then repeat the tasks that matter. With more than one machine,
   pass the model by its full id: an alias can name another model in another version of the agent program.
5. Read `report`. Save the results outside the project.

Warning: the agent works with every permission. The jail decides what it can reach.

| `--jail` | Use it when | What the agent reaches |
|---|---|---|
| `bwrap` (default) | bubblewrap runs on the machine | the clone, the system folders and what `--ro` names. No home folder, no other process. Of the configuration folder of the agent program only the login is real |
| `user` | you are root on a throwaway machine, as in a cloud session | the clone, an empty configuration folder and what every user of the machine can read. It runs as `--user NAME`. The tool refuses to start when that user can read the task, the repository or the results. The login comes in a variable (`--agent-env NAME`) |
| `none` | the machine has nothing to lose | everything your user reaches |

## Privacy

Tasks, transcripts and results name the project and hold its code. They stay with the project, never in this
repository. What enters here is the method and, when it changes a rule, the aggregate number.
