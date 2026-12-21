---
name: incident-response
description: >-
  Handles a production incident from alert to postmortem: size it, stabilize first with the fastest
  reversible mitigation, each production action with owner OK, a live timeline, recovery proven on
  the symptom, root cause, regression test, blameless postmortem. Security branch: evidence before
  rollback, revoke credentials, LGPD and GDPR clock. Also traces a production bug to its PR; escape
  rate by risk and review type. Use when users are harmed now. Gatilhos: "produção caiu",
  "incidente", "vazamento de dados", "postmortem", "taxa de escape", "production is down",
  "outage", "data breach".
---

# incident-response

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

During an incident the goal is to stop the harm, not to understand it. Understanding comes after the
system is stable, through `debugging`. An agent that hunts the root cause while users are still
failing, or that changes production without the owner OK, makes the incident longer.

Boundaries: rollback and flag mechanics are `delivery-pipeline`; alerts, SLOs and runbooks are
`observability`; root cause is `debugging`; the regression test is `tdd`; the permanent fix is a task
through `deliver-task`; the controls that would have stopped a breach are `secure-coding`; a leaked
secret or a CVE nobody exploited yet is `vulnerability-management`. This skill holds the order and the
record.

## Step 0. Load the profile

Read `environments.production`, `environments.config_source`, `human_ok` (production actions always need
the owner OK, even when the profile is silent), `records.incidents` (folder for incident files and
postmortems), `communication.team_channel`, `incident.lead` (empty: `project.owner`),
`incident.status_page`, `incident.data_officer`, `incident.notification_law`. No incidents folder: write
the file next to the matrix folder and say so. An empty `incident` field never delays Step 2: ask for it
once, in the first update, and propose the value for the profile.

## Step 1. Declare and size

Open `<records.incidents>/<yyyy-mm-dd>-<slug>.md` from `references/postmortem-template.md` and write
the first timeline row (`[start]` = when the harm began, best estimate, and `[detected]` = now).

| Severity | Condition | Update cadence |
|---|---|---|
| SEV1 | core flow down for most users, data loss or exposure, money moving wrong | every 30 min |
| SEV2 | core flow degraded, or one segment fully down | every 60 min |
| SEV3 | secondary feature broken, a workaround exists | at mitigation and at close |

Security incident: data exposure (other users' or customers' data readable), intrusion, a leaked
credential that was used, active exploitation of a known CVE, or an indicator of compromise found in
our logs. Write `Security incident: yes` in the header and run Step 6 before any mitigation that destroys
state.
Doubt counts as yes until the lead decides.

Roles: the **incident lead** is a human (`incident.lead`, else the owner). The agent is scribe and
investigator: it proposes, records and runs only what the lead approved.

## Step 2. Stabilize first

Security incident: stop the exposure at once with an action that keeps the state (turn the flag off, block
the route at the edge, isolate the host), in parallel with Step 6 items 1 to 3. Only what destroys state
(rollback, restart, redeploy, scale down) waits for `[evidence]`. Each is still its own production action
with the lead OK.

1. What changed in the window before `[start]`: deploys, flags, config, schema migrations, dependency
   versions, traffic, a provider status. Read them; do not guess. The most recent change is the first
   suspect.
2. Pick the mitigation by this order, fastest and most reversible first:
   - roll back the last deploy (the artifact already proven, see `delivery-pipeline`); a deploy that ran a
     schema migration: first check that the old version works on the new schema, else turn the flag off;
   - turn off the feature flag of the change;
   - block or shed the bad input (rate limit, disable the route, pause the consumer or job);
   - scale or fail over;
   - fix forward, only when none of the above is possible, with the smallest diff and a reviewer.
3. Each production action: print the exact command and the target, get the lead OK, run it alone,
   read the output, write the timeline row. Never chain two production actions in one command.
4. Destructive actions (delete, drop, purge, replay of payments) are not mitigations: they need a
   backup checked, a dry run and an explicit OK of their own.

## Step 3. Prove the recovery

`[mitigated]` is written only when the **symptom** is back: the user-facing metric or the failing
journey (`"$SKILLS_DIR/client-sim/scripts/run_journey.py" --all` or the finish-line script of the flow), not
"the pod is up". Watch it for 15 min (or the window of a house rule) before `[resolved]`.

## Step 4. Communicate

Draft each update for the lead to send, at the cadence of the severity: what is broken for whom, what
was done, the next update time. Facts only; no guess presented as cause; no customer data; no names
of who made the change. The agent never posts to a customer or a public page by itself.

## Step 5. After the incident

1. Root cause with `debugging`, on the exact version that failed, with the evidence kept during the
   incident.
2. Regression test with `tdd` that fails on that version.
3. Permanent fix as a task through `deliver-task`; the rollback stays until the fix ships.
4. Postmortem in the same file, within 5 working days (or the deadline of a house rule), blameless
   (systems and decisions, not people), with action items that each have an owner (a role), a due
   date (YYYY-MM-DD) and a ticket key. The agent proposes a value for each field for the lead to
   confirm; never `?`, "next sprint" or an item without an owner. A postmortem is mandatory, whatever
   the severity, when the incident burned more than 20% of the error budget of the window (`observability` step 4).
5. Postmortem gate, read line by line by a person (structure in `references/postmortem-template.md`):
   every required section filled; timeline markers in order; time to detect, mitigate and resolve
   computed from the markers; every action item with owner, due date and ticket; no blame wording
   ("human error", a person's name as cause); security: no rollback row before `[evidence]`,
   `[revoked]` present, each notice on time. Every line `ok` before close.

## Step 6. Security incident branch

Detail, commands, the notice text and the full rules of each item: `references/security-incident.md`.

1. Evidence before anything that destroys state: copy logs, snapshot, access logs and the failing
   artifact, record the sha256 of each, write `[evidence]`. Prefer isolating a host to killing it.
2. Contain credentials, in parallel with item 1: revoke and rotate each exposed secret, token or
   session, each as its own production action with the lead OK, then `[revoked]`. Revocation changes
   no state the evidence needs, so it never waits for the copy; a rollback, restart, redeploy or scale
   down does.
3. Start the clock: `[aware]` when the lead confirms. Write both deadlines in the first update:
   LGPD (end of the 3rd working day after `[aware]`, art. 48, Resolution CD/ANPD 15/2024, national
   holidays skipped; no calendar at hand: skip only weekends and say so) and GDPR (`[aware]` + 72 hours, art. 33).
4. Notify: the lead decides with the data protection officer; the agent drafts the notice and the
   message to data subjects, records `[notified-authority]`, `[notified-subjects]` or "not required:
   <reason, who decided>".
5. After: the root cause names the missing control in `secure-coding` terms; the variant hunt of
   `secure-review` runs on the class.

## Step 7. Trace the escape to its PR (every production bug)

A bug that reached production is a defect our gates let through. Measure where, so the owner
decides by data where human review stays mandatory. Method and commands: `references/escape.md`.

1. Find the commit that introduced it, on the regression test of Step 5: `git bisect run`
   between the last good release tag and the bad one, with the test kept outside the tree and proven first
   to pass on the good tag; when bisect cannot run, `git blame` on the
   lines the fix changed, read back to the change that made them wrong. Record the method and the
   first bad commit line as evidence; neither found: `traced_by: unknown`, never a guess.
2. Map the commit to the PR that merged it (the forge CLI of the profile, or the first
   first-parent commit that contains it, `references/escape.md` section 2). Append one line to `records.escapes` (default
   `<records.incidents>/escapes.jsonl`): date the bug was seen, bug key, PR, origin commit,
   `traced_by`, evidence. The PR's risk level, review type (agent, human, both) and the roles and
   models of each stage come from the wave log of `ship-wave`; a PR outside it is still recorded.
3. In the postmortem, one line: origin PR, its level, its review type, and which gate should have
   caught it (a missing test, a review seat, a scan).
4. Periodic report, at `escapes.cadence` (default monthly) or when the owner asks:
   `"$SKILLS_DIR/incident-response/scripts/escape_report.py" --escapes <records.escapes> --log <wave.log> --since <date> --until <date>`.
   It prints the escape rate per level and review type with its 95 percent Wilson interval. A cell
   recommends human review only when the lower bound passes the threshold (profile
   `escapes.threshold`, default 5 percent) with at least `escapes.min_escapes` escaped PRs (default 2)
   and `escapes.min_prs` PRs (default 10); one escape among 10 PRs is noise. It is a recommendation
   to the owner, never a policy change: the owner applies it with a reviewed change to
   `install/stages.yaml` (`human-merge` or a review seat at that level) or a house rule, and the
   agent drafts that change with the table.

## Never

- Hunt the root cause before the harm is stopped, when a reversible mitigation exists.
- Run a production action without the lead OK, or two of them in one command.
- Mark `[mitigated]` from an infrastructure signal when the user symptom was not checked.
- Delete evidence (logs, the failing artifact, the bad records) before the root cause is found, or
  roll back, restart or scale down a breached service before the `[evidence]` row.
- Send a notice to an authority or to data subjects, or decide that none is due, by itself.
- Write "human error" as a cause; the question is which system let the mistake reach production.
- Close a production bug without its origin line (`traced_by` and evidence, or `unknown`), or print an
  escape rate from escapes that were dropped because their PR is not in the log.

## Go

Incident file with the timeline markers in order (security: `[aware]`, `[evidence]` before any
rollback, `[revoked]`, the notification decision on time), recovery proven on the symptom, updates
drafted at the cadence, the postmortem checklist all `ok`, regression test named, fix task open, the
escape line appended with its origin PR (or `unknown`) and evidence.
