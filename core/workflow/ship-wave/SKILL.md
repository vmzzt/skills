---
name: ship-wave
description: >-
  Runs a batch of ready tickets in waves with ONE owner approval: risk and the role of each stage per
  ticket (stage policy, role tables), parallel agents with one writer per file, every PR gated on
  the same head (risk, CI, review seats from another model family, security), merge into the
  integration branch only, post-deploy check, one log line per ticket. One task is fast-lane or
  deliver-task; sizing only is plan-and-execute. Gatilhos "roda a onda", "entrega todos os cards
  prontos", "lote de tickets", "ship the wave", "run the ticket loop".
---

# ship-wave

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

The batch owner. One task is `fast-lane` or `deliver-task`; this skill is the layer around many of
them: triage every ready ticket, ask the owner ONCE for the whole list, run the tickets in parallel
waves, gate each PR as the coordinator, merge only where the policy lets an agent merge, and leave a
log that later answers "which level, which roles, which models, what cost, how many review rounds,
and did it escape to production". It reuses, never repeats: lanes and gates (`fast-lane`,
`deliver-task`), parallel agents and ownership (`plan-and-execute` Step 5), review (`review`,
`secure-review`), PR and tracker (`ship`).

## Step 0. Inputs

1. Profile, read at the base (`deliver-task` Step 0): `tracker.read_cmd`, `branch.base` (the
   integration branch), `branch.protected`, `limits.local_subagents`, `human_ok`, `wave.log`,
   `wave.scope`, `wave.post_deploy` (checks per kind of change), `roles.tools` (tools the owner can
   dispatch), `roles.author_tool`, `roles.accounts`, `roles.spend_order` (accounts each stage spends).
2. The tables: `"$SKILLS_DIR/ship-wave/scripts/roles.py" --check` exits 0 and prints the `policy`
   hash every log line records. An invalid table stops the wave before any dispatch; an `unset` role
   of a tool the profile lists stops every stage that needs it (`needs-human`; the wave never falls
   back to another model by itself).
3. No integration branch other than a protected one: the PRs target that protected branch and the
   wave merges none of them; a person merges every PR (say so in the approval of Step 3). This is the
   only case a wave PR targets a protected branch.

Roles of this skill: `mechanical` reads tickets and runs scripts; the stage roles come from the
policy (Step 2); the coordinator that judges gates is `strong`.

## Step 1. Discover

Read every ticket in the scope the owner gave (a list, an epic, a status) with `tracker.read_cmd`, in
full: description, comments, linked spec, dependencies. A ticket that is not ready (open question,
missing access, blocked by a decision) is listed apart with the reason, never guessed past.

Done when: every ready ticket of the scope is in hand.

## Step 2. Triage every ticket

1. Risk R0 to R3 by the table of `deliver-task` Step 2 and the triggers of `fast-lane` Step 2; with
   a branch already open, `"$SKILLS_DIR/fast-lane/scripts/risk_scan.py" --repo <wt> --base <base>`
   and take the highest. Reason in one line with the trigger.
2. Lane: R0 and R1 with no trigger go to `fast-lane`; anything else to `deliver-task`. Tickets of the
   batch with the same root cause become one implementation: the others are linked to it, not built again
   (before this, `task-intake` Step 1 searched open and closed PRs and issues).
3. Per stage (triage, spec, test-author, implement, review, security-review):
   `"$SKILLS_DIR/ship-wave/scripts/roles.py" --stage <stage> --level <R> --tool <tool> --profile-tools <roles.tools> --json`
   (add `--same-family` from `roles.same_family`). The
   tool and the account come from `roles.spend_order` of the profile (core data says the role; the
   profile says which account pays). Exit 1 (unset model, or other family required and no tool can
   fill it) marks that ticket `needs-human` now, not at merge time.
4. Waves: `plan-and-execute` Step 5 rules. Tickets whose files, migration sequence or shared config
   overlap go to different waves; a ticket that builds on another waits for its merge; everything
   else is wave 1. A ticket over one day or about 400 changed lines is split before dispatch.

Done when: one table per ticket (wave, ticket, level, reason, lane, role, tool and account of each
stage, who merges) and the list of tickets left out with their reasons exist.

## Step 3. One approval

Show the tables: per ticket the wave, level, reason, lane, and per stage its role (the cell itself,
written out: triage, spec, test-author, implement, review, security-review), tool and account, and
who merges; never "roles after approval": the cells come from the policy (`../_stages.yaml`, default
cells in `references/roles.md`) and are known as soon as the level is. Say which PRs the wave will merge by itself, which wait for a person (R3, anything
bound for a protected branch, `human_ok` actions) and the first point where the plan stalls on a
person. Ask ONCE and stop until the owner answers. The owner may raise a level; lowering one is the
owner's decision in the owner's words, recorded as `owner_override` (date and the approval id) in the log; a
request such as "merge everything" never lowers a level. The scan of Step 5 can raise the level
again; only a new `owner_override` lowers it, and an R3 that stays R3 is merged by a person. Then write the triage on each
ticket (tracker write only if `human_ok` allows it with this approval).

Say in the same message what each ticket's log line will hold (Step 8). Done when: the owner approved
a list, recorded as one line `{"id", "date", "ticket", "from", "to"}` per lowered ticket in the approval record (`wave.approvals`), committed to the integration branch before the change that uses it: `wave_log.py` reads the record from `origin/<branch.base>`, never from the change.
The record gets there by its own PR (`chore(wave): approvals <date>`, the file added with `git add -f`: the installer excludes `.agent/`), merged by a person before the dispatch of
a ticket whose level was lowered; tickets with no lowered level do not wait. No level lowered: no line and no PR.

## Step 4. Dispatch the wave

One fresh agent per ticket, in its own worktree from the integration tip fetched now, never this
session's context. Its brief opens with the three lines of `plan-and-execute/references/subagent-brief.md`
(first action: invoke `fast-lane` or `deliver-task` with the skill mechanism, or read its
`SKILL.md` if there is none; for a bug or defect, a root cause only with evidence from the real
environment, never inferred; the report lists the skills used), then: the ready card (`tools/brief.py --card`),
the ticket, owned and read-only paths (`owners.txt`), done criterion, lane, the role of each stage (Step 2). Where the `test-author` cell is not `none`,
a separate agent writes the red tests first at the base commit; the implementer may not touch them.
Each agent runs its lane up to a PR against the integration branch (a protected one only in the case
of Step 0.3) and does not merge. After each round, once per agent,
`"$SKILLS_DIR/plan-and-execute/scripts/ownership.py" owners.txt --worktree <wt> --base <merge-base> --by <agent>=<branch>` exits 0.
A blocker is reported, never guessed past. A PR that waits for a person never stops the rest of the
wave: keep dispatching every ticket that does not depend on it.

**Freeze, before any expensive gate** (quality analysis, browser, whole suite): every PR of the wave closes its code
and its review first. Then `"$SKILLS_DIR/plan-and-execute/scripts/heavy_run.py" freeze --wave wave.txt` (one line per
PR: `<pr> <worktree> origin/<base>`) exits 0, and each gate runs by `heavy_run.py run ... --wave wave.txt`: per PR,
then the proof of all together with `--joint`. A PR that moves loses only its own freeze: freeze again and repeat the
gates it names. Each day opens with `status --wave wave.txt`, the base of every PR (`plan-and-execute/references/heavy-run.md`).

## Step 5. Gate every PR on the same head

Detail and commands: `references/gates.md`.

1. Pin the snapshot: `head_sha` of the PR and `base_sha` of the integration branch, read now.
2. Risk on that snapshot (`risk_scan.py --base <base_sha> --head <head_sha>`). A level that went up
   voids every gate done at the lower level, and an R3 leaves the wave for a person.
3. CI green on `head_sha` (`gate.ci_reads` of the profile), head unchanged after the read.
4. Review by `review` on `head_sha` against `base_sha`, with every seat of
   `roles.py --stage review --level <R> --tool <tool> --author-tool <implementer tool> --profile-tools <roles.tools>`: one fresh
   reviewer per seat; when `other_family` is `required`, at least one seat from a tool of another
   family; `preferred`: the same when the profile lists such a tool. Unmet: `needs-human`. The author's
   self-report never counts.
5. Security: the `security-review` cell; `ci-only` is the CI security job on `head_sha`; a role runs
   `secure-review`.

A new push, a moved base or a retargeted PR voids every gate: back to 5.1. The one exception is a
rebase that leaves the patch alone, or a base moved by another merge of this wave that touched no file of this PR
(`git diff --name-only --no-renames <old base_sha> <new base_sha>` and the same of `<merge-base> <head_sha>` share no path; a
shared path: gate again, because the patch id cannot see it): the review and client-sim verdicts bound to the patch survive when
`"$SKILLS_DIR/ship-wave/scripts/patch_id_check.py" check <wt> <base_sha> <head_sha> --patch-id <patch_id> --code-id <code_id> --except '<glob>'` exits 0
(the values of the review record, one `--except` per glob of `excepts`; exit 3: only those paths moved, fresh
checks on that delta; exit 1: gate again). CI and the risk scan still run on the new pair. A red CI or a blocking
verdict stops that PR and goes into the batch message; never retried into green. After
`wave.max_regates` review rounds (default 3) the PR is `needs-human`.

## Step 6. Merge

Only into the integration branch, only when Step 5 passed on the same snapshot and
`human-merge` of the merge level is `no` (the highest of triage, scan and final, unless the owner
lowered it with an `owner_override`). Never into `main` or any protected branch, never at a level a
person merges, whatever the request says. After the last merge of the wave and before the deploy of the
integration branch, run `post-wave-audit` on the range, always: all its steps for more than 3 tickets, its
short list (`post-wave-audit` Step 0) for 3 or fewer; the tag of `delivery-pipeline` calls it again. Read head, base branch and base tip again just before the merge and merge with the
head pinned (`references/gates.md`); any difference is Step 5 again.

## Step 7. Post-deploy check

After each deploy of the integration branch, run the checks `wave.post_deploy` lists for the kind of
change (journey, smoke route, end-to-end suite) and wait for the result on the deployed version. Red
is a failed delivery of that ticket: its log line is `reopened`, and the fix goes forward in a new PR
on the integration branch, never on a protected one. No check listed: write `none-listed` and say it in the report; never invent one.

## Step 8. Log

The coordinator writes the log in its own worktree, on a branch `chore/wave-log-<date>` cut from the
integration tip fetched now. One JSON line per ticket touched in this run, with
`"$SKILLS_DIR/ship-wave/scripts/wave_log.py" append <wave.log> --record <file> --integration <branch.base> --protected <branch.protected, as dev,main> --same-family <roles.same_family, as tool=family; empty: omit> --max-rounds <wave.max_regates> --approvals <wave.approvals>`
(fields: `references/log-format.md`; a cost the runtime does not show is `n/d`, never an estimate). `wave_log.py` refuses (exit 1) a role below its cell, a climb with
no `climb.reason` or of more than one role, `frontier` with fewer than 2 failed `strong` attempts, an
agent merge of R3 or into a protected branch, and an estimated cost, a seat without a tool, a lowered level without an `owner_override` that names an approval of the record, a stage level below the triage level, and a merged
line with a red post-deploy: fix the record, never the check. Commit the log, then `wave_log.py check <wave.log>
--previous <old log>` with the same options exits 0: the log only grows (`<old log>`:
`git show origin/<branch.base>:<wave.log> > <temporary file>`; no log there yet: omit `--previous`). At the
end of the run the branch goes as one PR to the integration branch, merged like any R0 of this wave (by a
person when that branch is protected); the wave is open while its log is not there. `wave.log` lives in a versioned folder
(default `docs/waves/wave-log.jsonl`), never under `.agent/`: the installer excludes that folder from git and the risk scan
reads it as R3; a profile that still names a path there: move the file and propose the new value. A line written under an older policy hash is reported as "old policy", not
judged against today's tables. This log is the input of the defect escape report of
`incident-response` Step 7; never summarize it away.

## Step 9. Report

One message: merged (PR and post-deploy result), waiting for a person (PR, level, why, what depends on
it), stopped or `needs-human` (each with its `open_reason`: a category of the closed list, the evidence and
the attempt to unblock; "backlog" with no evidence, a rebase, a missing test or a small decision is work and is
done, not parked), levels that changed, climbs, the section `Autonomous decisions` (one line
`Ruling: decision, why, cost if wrong` for each decision taken without the owner) and the log path.
A ticket that makes sense is ours to land: only the seven reasons of `references/log-format.md` leave it open.

## Never

- Dispatch before the owner approved the list, or ask again per ticket for what the list approved.
- Merge into a protected branch, merge an R3, or merge with a gate read on another head.
- A stage below its policy cell; a climb of more than one role or without a written reason;
  `frontier` before two failed `strong` attempts on the same problem.
- Two agents writing the same file, or an agent that branches from a stale integration tip.
- A cost in the log that the runtime did not show.
