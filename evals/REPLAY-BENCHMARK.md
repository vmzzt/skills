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
| User settings, hooks, plugins, memory, other skills, the skills bundled with the agent program | off | off |
| Core skills | listed and readable | off in `skillOverrides` of a temporary `--settings` file, files not mounted |

- The request ends with the same delivery rules in both arms: decide alone, commit locally, write the pull
  request text in a file. One rule says "if a skill is installed for this kind of task, start with it". It
  changes nothing in the arm without skills. Without it most agents never open a skill, and the run measures
  nothing. `--wrapper FILE` replaces the text, for another language.
- The agent has no push: the clone has no remote.
- The first arm of a task is drawn from its digest and alternates across repeats.
- The run ends by itself or at a ceiling. At a ceiling the tool scores what is there, and the report names the run.
- Uncommitted work, or a commit left on another branch, is scored too, and the run is marked `not delivered`. The
  commit is the delivery: what is left beside it in the first checkout is not scored.

### Runs that do not count

The tool reads the transcript of the run and of its subagents. Any row below makes the run invalid. The report
lists it with the reason and never counts it.

| Reason | What the transcript shows |
|---|---|
| `outside read` | a file tool or a shell command reached a path outside the clone that could hold the answer |
| `fetch` | a web tool, or `gh`, `curl`, `wget` or `git` with an outside address, that did not fail |
| `answer seen` | the id of the real or careless commit, or a string of `leaks` |
| `listing` | the arm with skills does not list one of them, or the arm without still lists one |
| `agent error`, `no transcript` | the service failed (a usage limit, for example): there is no delivery to judge. An error the agent caused, a full context for example, ends the run like a ceiling and is scored |

The jail keeps the answer away. This scan is the second net and has holes: it does not see a relative climb out of
the clone (`../../..`), a path opened by a program in a heredoc, nor a package manager that brings the published fix.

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
  the task, not of the agent, and `validate` cannot see it: it proves the real change and the careless one, not
  another right fix. Fix the test, validate the task again, and run `rescore TASK.json runs`: it scores the saved
  delivery of both arms with the new test. Read the wrong deliveries of both arms, never of one.
- **No proof of a difference is not proof of no difference.** With 10 tasks and one run per arm, no task that
  differs still fits a true difference of 35 points to either side. Arms that are right 90 and 70 percent of the
  time reach p < 0.05 in 2 of 100 such rounds. The report prints the limits: decide on them, not on p alone.
- **Read what changed after the run.** `rescan --allow` and `rescore` change a saved verdict after somebody saw it. The
  report lists each use with the verdict before, and the totals as first recorded. A trap that was replaced after the
  deliveries were read proves nothing for that task.
- **Look at the lost runs of each arm.** An arm that explores more can lose more runs. Run both arms of a task
  again when one lost its run, or name the tool folder with `rescan --allow`. It holds for both arms and never opens the
  task, the project or the results. Totals count only tasks with both arms.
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

- **Cost only between right deliveries.** Tokens, time and the price are compared on the tasks both arms got right.
  The price counts the text of the skills, which is input. A second line gives it for every pair, right or wrong.
- A result that shows no gain, or a loss, is a result. Publish it as it is.

What it cannot prove, whatever the numbers: that the tasks speak for all the work of the project (they were
chosen, not drawn), that another model or effort behaves the same, or which skill made the difference (the arm
holds the whole set). The transcripts of the tasks that differ show where the arms parted. To test one skill, pass
a folder that holds only that skill (`evals/AB-PROTOCOL.md`).

- **The set can be too easy.** When both arms get every task right, the set separates nothing for that model. Say
  so first. Then use harder tasks or a cheaper model.
- **The skills can be newer than the changes.** They may carry what those changes taught, so a gain on these tasks
  can be larger than on new ones.

## Calibration round

**On these tasks the skills tie on right deliveries and cost 1.6 times more.** The round ran private tasks of two
projects, with the strongest model and one run per arm. It is a calibration: it measures the cost of the skills and
does not measure a gain.

| | With the skills | Without them |
|---|---|---|
| Right deliveries, 9 tasks | 8 | 8 |
| Right deliveries as first recorded, the 7 tasks with a valid run in both arms | 4 | 5 |
| Cost in USD at list price, 9 tasks | 16.91 | 10.74 |

**Five verdicts changed after the round: four with the skills, one without them.**

- Two runs with the skills were void for reading a tool folder that the job had not named. The folder was allowed in
  both arms.
- One hidden test rejected a right fix of the arm with the skills. It was corrected.
- One trap asked, in both arms, for one reading of a request that allows two. It was replaced by another trap after
  both deliveries were read, so on that task the trap proves nothing. That changed one verdict in each arm.

Two tasks did not count.

- One task of the first list never ran: its validation did not finish on the machines at hand. Another task took its
  place after the first results were known.
- The tenth task is out of the totals, and it is a tie too. Its hidden test reads one side of a contract, and both
  arms fixed the other side, so both verdicts (wrong) are not fair. A fair test needs a build that did not fit the
  machine.

What the round teaches:

- Most tasks were too easy for that model: both arms got them right, trap included. The next round needs tasks like
  the security one, the only task of the nine that any arm got wrong: the open path appears only to an agent that
  goes looking for it.
- An observation of four small tasks, not a rule: the cheapest model got all four right, with the skills and without
  them. Without them it cost USD 0.32 in all, and the strongest model USD 5.07. On those tasks the choice of the
  model weighed more than the skills.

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
| `bwrap` (default) | bubblewrap runs on the machine | the clone, the system folders and what `--ro` names. No home folder, no other process. Of the configuration folder of the agent program only the login is real. The tool refuses to start when the jail shows the task, the project or the results |
| `user` | you are root on a throwaway machine, as in a cloud session | the clone, an empty configuration folder and what every user of the machine can read. It runs as `--user NAME`. The tool refuses to start when that user can read the task, the repository or the results. The login comes in a variable (`--agent-env NAME`) |
| `none` | the machine has nothing to lose | everything your user reaches |

## Privacy

Tasks, transcripts and results name the project and hold its code. They stay with the project, never in this
repository. What enters here is the method and, when it changes a rule, the aggregate number.
