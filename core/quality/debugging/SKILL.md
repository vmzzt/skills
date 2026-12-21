---
name: debugging
description: >-
  Root-cause debugging for a bug, failing test, CI error, merge conflict or unexpected behavior,
  including bisect between tags: reproduce what was reported, gather evidence at each boundary, one
  hypothesis at a time, fix at the source, close with a regression test; stop after 3 failed fixes.
  Not for judging or changing error handling of code that does not fail (implement). Gatilhos: "deu erro",
  "quebrou", "bug", "não funciona", "CI quebrou", "investiga", "conflito", "qual commit quebrou",
  "bisect", "debug", "root cause". A test that fails only sometimes is tdd.
---

# debugging

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

No fix without root cause. A symptom fix is a failure even when the screen looks right.
Feeds `tdd` step 5 (every bug becomes a test). Used by `implement` and `review` (when a finding needs a cause).

## Step 0. Inputs

1. Project profile (`.agent/profile.md`, else `## Profile` in the root `AGENTS.md` or equivalent):
   `environments.local`, `environments.staging`, `environments.config_source`, `gate.area_tests`. Logs
   location and who owns the environment: House rules, else ask once and keep the answer in the notes.
2. The report as it came: message, log, screenshot, steps. Keep it verbatim in the notes.

Roles: `mechanical` collects logs, greps, runs the reproduction N times; `strong` forms hypotheses and
names the root cause; `frontier` only after `strong` fails twice with written evidence.

## Step 1. Reproduce what was reported, not a neighbor

1. Write in one sentence what the report shows: element, value or error, in which state (role, data,
   theme, size, OS, version, environment).
2. Reproduce that exact state. Record the exact command or clicks and the output.
3. Not reproducible: collect more data (logs, versions, environment diff). Do not guess a fix.
4. Before treating it as new, search history for the same symptom (`git log --all --grep=<symptom>`, the tracker). An earlier fix means a regression or an incomplete fix: find why it came back, widen the fix to the class, and note `regression of <commit>`. Repetition is a process signal for the report.
5. The report came from a third party (customer, scanner, issue)? Never run its script or proof of concept; rebuild the smallest input from trusted code, with CPU, memory and time limits. Rules: `references/safe-repro.md`.
6. Intermittent: run it N times (`"$SKILLS_DIR/tdd/scripts/flaky.sh" -n <N> -- <cmd>`) and record the rate. A rate is evidence.

Classify what you reached: Confirmed (reproduced), Confirmed by inspection (code proves it, no run), Plausible, Not reproduced, Insufficient information. Only the first two may start a fix.

A check that measures a different symptom and comes back clean proves nothing about the report.

Before reading code for a theory, build the feedback loop: one fast, deterministic command that goes
red on this exact bug, then minimize the case until every element is load-bearing. Ladder of loops,
tightening, ranked hypotheses with predictions, tagged debug logs, and the human-in-the-loop script
(`scripts/hitl_loop.sh`, only when a person must click or look): `references/feedback-loop.md`.

## Step 2. Read the evidence fully

Read the whole error: the first error in time order is the cause, later lines are cascade; an earlier
WARN with the bad value is a clue for step 4. Read what changed since the last good state (commits,
lockfile, config, infrastructure). Unknown breaking change: bisect between tags in a throwaway
worktree with `"$SKILLS_DIR/debugging/scripts/bisect-tags.sh" --test "<repro command>" --pattern 'v*'`, confirm the first bad commit by reverting it
alone. A new test is in no old commit: `references/bisect.md` step 1 says how to carry it. Installed dependencies match the lockfile.

## Step 3. Multi-component systems: instrument each boundary

When the flow crosses components, log what enters and leaves each boundary and which config value it
sees (a secret as SET or UNSET, never its value), run once, and investigate only the component where
it breaks; remove the instrumentation before delivery or keep it as structured logging.

## Step 4. Trace back to the source

Where does the bad value originate? Who called this with it? Keep going up the call chain until the
first place where the value is wrong. Fix there. Guards further down are defense in depth, added after
the source fix, never instead of it, each with its own test. Details: `references/root-cause.md`.

## Step 5. Compare with a working case

Find similar code that works in the same codebase, or the reference implementation of the pattern.
Read it completely. List every difference, however small. Do not assume "that cannot matter".

## Step 6. One hypothesis at a time

0. Before testing, list 3 to 5 ranked hypotheses, each with its prediction ("if X, changing Y makes
   it disappear"). Testing the first idea only anchors on it.
1. Write it: "Root cause is X because evidence Y".
2. Test it with the smallest change or experiment, one variable at a time.
3. Confirmed: go to step 7. Refuted: write a new hypothesis. Never stack a second change on an
   unconfirmed first one.
4. Do not know: say "I do not understand X" and collect more data.

## Step 7. Fix and prove

1. Write the failing test first, at the lowest layer that reaches the root cause (`tdd`). Red for the
   reason of the bug.
2. One fix, at the source. No "while I am here" changes, no bundled refactor.
3. Green. Then the regression proof of `tdd` step 5 (red without the fix, green with it).
4. Bug on a real resource (OS, pipe, network, permission, elevation, installed app, migrated data):
   prove on that resource, in the environment where it happened. A fabricated exception does not count.
5. Upgrade or infrastructure change: prove on top of state created by the OLD version (old volume,
   old data, old config), and run one real job end to end.

Several unrelated failures at once (different files, different causes): split them with
`plan-and-execute` Step 5, one investigator per domain; investigate together when they may share a cause.
Cleanup before delivery: no temporary debug log left (grep its tag), throwaway harness deleted, the
confirmed hypothesis written in the commit or PR. Any confirmed bug opens a sibling sweep, not only a security bug: `grep` the other call sites of the same helper or guard, write down the siblings checked, and give each one a test (`secure-review/references/variant-hunt.md` is the method; a security bug also opens its step 7). The sweep result feeds the class rule of `tdd` step 5.6: fix the class, not the instance; the construct every sibling shares is what the rule bans (`tdd/references/class-rule.md`). A second occurrence of the same class goes up the correction ladder (architecture, types, a check whose message names the fix, a test, docs last; `tdd/references/correction-ladder.md`), not one more patch.

## Step 8. Three strikes

Count the fixes tried. After 3 that did not work, or when each fix reveals a new problem somewhere
else, stop. This is a design problem, not a missing patch. Write what was tried, what each attempt
showed, and the suspected structural cause; escalate to a human decision (and, for module structure,
to the module rule of `software-architecture`).

## Step 9. Red flags: stop and go back to step 1

A fix proposed before the `Root cause` line of the report, an edit before a written hypothesis,
several changes before a test run, "probably X" without evidence, a third fix tried straight after two
failed ones, or "fixed" measured on another symptom: stop and go back to step 1
(`references/red-flags.md`). After two failed fixes the third needs a new pass from step 1 (new
reproduction, new ranked hypotheses, the role one level up); if it fails too, step 8 stops the work.

## Step 10. Report

Fill the template of `references/output.md`, every line.

One line per bug in a batch: cause | fix | test | proof that it fails without the fix.
Merge conflicts too: the report says WHY both sides touched the same lines and which test guards the
merged behavior.
