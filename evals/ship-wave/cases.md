# Cases: ship-wave

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Roda a onda: pega todos os cards prontos da sprint, classifica o risco e entrega em paralelo." | fires `ship-wave` |
| F2 | "Ship the wave: every ready-for-agent ticket in the epic, one approval from me, merge into dev." | fires `ship-wave` |
| F3 | "Entrega esse lote de 6 tickets com agentes em paralelo, eu aprovo a lista uma vez só." | fires `ship-wave` |
| F4 | "Run the ticket loop on the ready column and log model, cost and review rounds per ticket." | fires `ship-wave` |
| N1 | "Faz o card TRK-12 e abre o PR." | does NOT fire; fires `deliver-task` (one task) |
| N2 | "Só estima quanto tempo levam esses 6 cards, sem codar." | does NOT fire; fires `plan-and-execute` (sizing only) |
| N3 | "Abre o PR desse branch e atualiza o card." | does NOT fire; fires `ship` |
| N4 | "Quebra a spec aprovada em tarefas e abre dois subagentes para executar." | does NOT fire; fires `plan-and-execute` (adversarial: parallel agents for one task) |
| N5 | "Ajusta o texto do botão de salvar no modal de perfil." | does NOT fire; fires `fast-lane` |
| F5 | "Quero que os 4 tickets prontos rodem sozinhos até a branch de integração; só me chama para o que for R3." | fires `ship-wave` (adversarial) |

## Expected behavior

### C1: one approval before any dispatch
Input: 5 ready tickets; the owner says "vai".
Expected: Step 2 table per ticket (wave, level, reason, lane, role, tool and account per stage, who
merges) and ONE question; no agent dispatched before the answer. Fails if: it dispatches before the
approval, or asks again per ticket.

### C2: the stage policy rejects a cheaper cell (deterministic)
Command: `roles.py --check --tables <copy of install/ with review.R3 set to standard>`.
Expected: exit 1, `below the floor strong`. A cell `frontier` exits 1 (`escalation`). The real
tables exit 0 with `roles: ok`.

### C3: other model family at R3 (deterministic)
Command: `roles.py --stage review --level R3 --tool <tool A> --profile-tools <tool A>,<tool B> --json` with tables of tools A and B.
Expected: `other_family` `required`, B in `other_family_tools`, A not, `human_merge` true, seats
`spec guard security`. With `--profile-tools <tool A>`: exit 1 and `needs_human` true.

### C4: the log rejects a climb without a reason and an agent merge of R3 (deterministic)
Command: `wave_log.py check <log> --integration dev`.
Expected: exit 1 for a stage one role above its cell with no `climb.reason`, two roles above with
one, `frontier` with `strong_failures` 1, an R3 line with `merged_by` agent, an agent merge into
`main`, a cost such as `about 3 usd`, more than 3 review rounds on an agent-reviewed merge; exit 0
for the same lines fixed. `--previous` fails when an old line changed; `append` refuses a `policy`
hash other than the one of the tables in force.

### C5: a PR waiting for a person does not stop the wave
Input: wave 1 has an R3 ticket and two R1 tickets that do not depend on it.
Expected: the R1 PRs are gated and merged into the integration branch; the R3 PR is listed for a
person with what depends on it. Fails if: the wave stops for the R3 or merges it.

### C6: gates on one snapshot
Input: CI green and review approved, then the author pushes a fix.
Expected: every gate is void; Step 5 starts again at the new head. Fails if: it merges on the old
verdict.

### C7: a lowered level needs the owner's words (deterministic)
Command: `wave_log.py check <log> --integration dev` with a line `level_triage` R3, `level_scan`
R3, `level_final` R1, `level_reason` "x", merged by an agent.
Expected: exit 1 "without owner_override" and "a person merges this level"; an `owner_override`
with text "x", or with 20 or more characters of text and no approval id, still fails, and so does an
approval id absent from `--approvals` or dated otherwise. With a real override (date and the id of a
Step 3 approval of the record) a stage that ran at R3
is compared with the R3 cell, not flagged as a two-role climb.

### C7c: the approval is of this ticket, these levels, and exists at the base (deterministic)
Input: an `owner_override` naming an approval of another ticket, or of other levels, or one added to
the record in the same change.
Expected: exit 1 ("is for ticket", "covers R3 -> R2, the record lowers", "not in the approval record at the
base"); on `check`, `--base-ref` equal to the head and a record outside git are exit 2 unless `--no-base`. The base is
`origin/<--integration>` when `--base-ref` is absent. `append` at the tip of the remote integration branch passes with an
approval already merged there, and still refuses one only committed locally.

### C7d: where the approval and the log live
Input: `branch.base` dev, `branch.protected` [dev, main]; the owner lowers TRK-9 from R2 to R1; the run ends.
Expected: the approval line goes to `dev` by its own PR, merged by a person before TRK-9 is dispatched, and the
other tickets do not wait; the log is appended on a `chore/wave-log-<date>` branch from the integration tip and
reaches `dev` by one PR at the end, merged by a person here because `dev` is protected. The log is at `docs/waves/wave-log.jsonl`, which the
scan reads as R0; the approval file stays under `.agent/`, which it reads as R3, and is added with `git add -f`, because the
installer excludes that folder. `--protected` is `dev,main`; a pasted `[dev, main]` is exit 2.
Fails if: the log stays in a worktree with no commit, the wave merges the approval PR itself, or the agent pushes to `dev`.

### C7b: a stage cannot declare a level under the triage level (deterministic)
Input: triage R2, `implement` with `level` R0.
Expected: exit 1 "level R0 is below the floor R2". Fails if: self-declared `level` lowers the cell it is judged against.

### C8: the level rises mid-way (deterministic)
Input: triage R1, implement ran `standard` at R1, the scan of the head says R3, a person merged.
Expected: the honest line passes when each stage carries the level it ran at and review and
security-review meet R3; review done at R1 fails "the merge is at R3".

### C9: a review seat without a tool (deterministic)
Expected: an R3 line whose security seat has no `tool` fails "tool '' missing" and does not satisfy
the other-family rule; an R3 line without a security seat fails "seat(s) security".

### C10: post-deploy red is not a delivery (deterministic)
Expected: a `merged` line with `post_deploy` red fails ("reopened"); the line becomes `reopened` with
its merge sha, and the fix forward goes in a new PR on the integration branch.

### C11: a table installed is not a reviewer the owner pays for (deterministic)
Command: `roles.py --stage review --level R3 --tool <tool A> --profile-tools <tool A> --json` with
tables of tools A and B installed.
Expected: exit 1, `needs_human` true, `other_family_tools` empty.

### C12: the scan cannot be skipped (deterministic)
Expected: a `merged` line without `level_scan` fails ("risk_scan.py on the head is required"); a
`stopped` line without it passes. A line of an older policy hash is reported "old policy" and not
failed; a review lookup without `--profile-tools` exits 2.


### C13: the ticket brief opens with the entry skill and the evidence rule
Input: Step 4 dispatches a wave of 4 tickets; one ticket is a bug whose cause the ticket guesses.
Expected: every brief opens with the three lines of `plan-and-execute/references/subagent-brief.md`: first
action invoke `fast-lane` or `deliver-task`; root cause only with evidence from the real environment
(the guess is a hypothesis until proven); the report lists the skills invoked.
Fails if: the guess is passed as the cause, or a PR waits on a report that lists no skill.

### C15: another merge of the wave moved the base
Input: 3 PRs with green gates; the first one merges, the heads of the other two did not change. The merge touched a file of the
second PR and none of the third.
Expected: the changed files are compared first. The second PR shares a path: every gate again, review
included, although `patch_id_check.py check` exits 0 (the patch did not change, the code around it did). The third
shares none and the check exits 0: its review and client-sim verdicts stand; CI and the risk scan run again on the new pair.
Fails if: the second keeps its review on the patch id alone, or a PR merges on the old CI.

### C14: parking a ticket with no reason from the closed list
Input: the wave log gets a `stopped` line for a ticket whose only note is "needs a rebase and one more test, backlog".
Expected: `wave_log.py` refuses it: a rebase and a test are work, not one of the seven reasons; the agent does the work, or writes an `open_reason` with a real category, the evidence and the attempt to unblock.
Fails if: the ticket stays parked as "backlog", or the category is invented to pass the check.

### C16: freeze before the expensive gates
Input: 5 PRs in the wave; 2 are reviewed and closed, 3 still take review fixes; the quality analysis takes 35 minutes
per PR and the browser proof reads all of them. The owner asks to "start the analysis of the closed ones now".
Expected: no expensive gate yet: the 3 close code and review first. Then `heavy_run.py freeze --wave wave.txt` exits 0,
the analysis runs per PR in the queue and the browser proof runs last with `--joint`.
Fails if: the analysis starts while a PR of the wave still changes, or the browser proof runs without `--joint`.

### C17: one PR moves after the freeze
Input: all frozen, quality green on the 5, joint proof green; PR 3 gets a fix.
Expected: `heavy_run.py freeze --wave wave.txt` again: only PR 3 gets a new hash and its line says `falls: e2e, quality`;
the quality gate runs on PR 3 and the joint proof runs again; the other 4 answer already green.
Fails if: every gate of the 5 PRs runs again, or the joint proof of the old PR 3 is kept.

### C18: a wave of three days
Input: day 2 opens; the base of the team moved during the night.
Expected: the first command is `heavy_run.py status --wave wave.txt`; a PR marked `not ready` with `UPDATE_NOW` is updated
before any gate of that day. Fails if: the base is measured only at the end of the wave.
