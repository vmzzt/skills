---
name: session-retro
description: Looks back over a friction log of recent work, finds the same pain that happened twice or more, scores it, and proposes the smallest fix (a rule, a skill, a command, a doc, or nothing). Use after a wave, a week or a loop, never for one-off debugging. Gatilhos "o que repete no nosso trabalho", "aprende com as sessões recentes", "retrospectiva do atrito", "vale virar skill?", "learn from recent sessions", "what keeps repeating", "should this become a skill".
---

# session-retro

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

A rule born from one bad day is noise. A rule born from the same friction three times is data. This
skill turns a log of friction into candidates, scores them, and picks the smallest form that stops the
repeat. "Create nothing" is a valid, often correct, result.

Boundaries: a postmortem of one incident is `incident-response`; improving one existing skill after a
failed run is a change to the skills repository, by its `AGENTS.md` (skill, eval cases, gate); the wave log with cost and rounds is `ship-wave`. This skill reads
friction that already happened; it never reads private conversation history.

## Step 0. Load the profile

Read `records.friction` (default `.agent/friction.jsonl`) and the places where rules live (the profile,
`AGENTS.md`, the installed skills folder). No log: say so and never rebuild one from memory. Write a
temporary one only from the written sources of Step 1 that exist (wave log lines with `rounds` above 1 or a
result other than `merged`, failed rounds of a loop ledger, review response tables), one line per incident with
its `ref`. None exists: give the line format of Step 1 as what to record from now on, and stop.

## Step 1. Evidence: the friction log

One JSON object per line: `{"date": "2026-12-14", "key": "formatter-touches-other-files", "area": "gate", "cost_min": 25, "ref": "<url or path>"}`.
`key` is a short stable name the author picks when the friction happens; `cost_min` and `ref` are optional.
`ship` Step 8 writes the lines of each task. Other sources that may feed it: the loop ledger (`finish-line`), the wave log (`ship-wave`), review comments
that repeat, and notes the agent writes when it is blocked. Never personal chat or session history of a
person.

## Step 2. Find repeats

Run `"$SKILLS_DIR/session-retro/scripts/friction_candidates.py" <log> [--since YYYY-MM-DD] [--min 2] [--json]`.
It groups by `key`, counts, sums the cost and prints the candidates with at least `--min` occurrences,
worst first. Keys that look alike (`fmt-wide`, `formatter-wide`) are merged on a copy, never in
the log (it is the evidence), and the report lists each merge. Exit 2 on a bad file or option.

## Step 3. Inventory before proposing

For each candidate, search what already covers it: the profile, `AGENTS.md`, the core skills and their
references (`impact-map` for "who uses this"). A hit means the proposal is "extend or enforce that
asset", never a near-duplicate.

## Step 4. Score

| Axis | Question |
|---|---|
| Frequency | how many times, in how many distinct weeks |
| Cost | minutes or rounds lost, from the log |
| Risk | does the repeat cause a bug, a wrong merge or a leaked secret |
| Stability | are the inputs and the right output predictable |
| Coverage | is an existing asset already meant to stop it |

A candidate with low stability or high coverage does not get a new asset.

## Step 5. Smallest form

First ask whether the repeat can be made impossible. A friction that is a repeated mistake of the
agents goes up the correction ladder before any prose form: architecture, types, a lint or CI check
whose message names the fix, a test, and docs last (`tdd/references/correction-ladder.md`). A prose
rule is chosen only when no check can see the case, and its row in the rule and what enforces it table
says `nothing`.

For every other friction pick the lightest form that works, in this order: nothing; a line in an
existing rule; a script or hook (when the check is mechanical); a reference in a skill; a command; a new
skill (only when no skill owns the trigger: `CONTRACT.md` section 4). Anything that changes a rule, a
skill or a permission is a proposal for the owner, not an edit.

## Step 6. Report

At most one screen: `candidate | count | cost | existing coverage | proposed form | why this form`,
then a `Skipped` list with the reason (one occurrence, unstable, already covered) and `Needs more
evidence` with what to log next. If nothing qualifies, say "No repeat worth packaging yet."

## Step 7. Prose audit (on request)

A different question from repeats: which sentences of the agent instruction files earn their tokens.
Run it when the owner asks, or when a file passes its size target. Method, table and the experiment
that decides each kept sentence: `references/prose-audit.md`. Each rule gets an enforcer or is marked
`advisory`; the result is a proposal, never an edit.

## Never

- Read personal conversations, other people's sessions or private notes as evidence.
- Create an asset to justify the retro, or two assets for one friction.
- Change a rule, a skill or a permission without the owner OK.
- Count one incident twice because it appears in two logs: same `ref`, one occurrence.

## Go

Every proposal cites at least two log lines (date and `ref`; no `ref`: date and line number), the existing coverage it checked, and the
form it chose over the lighter ones. The report may well be "nothing".
