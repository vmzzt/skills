# Cases: deliver-task

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Faz o card 123: o filtro de data da listagem ignora o fuso, corrige e abre o PR." | fires `deliver-task` |
| F2 | "Take this ticket end to end: add CSV export to the reports page." | fires `deliver-task` |
| N1 | "Revisa o PR 45 do repositório de API e me diz se pode aprovar." | does NOT fire; fires `review` (third-party mode) |
| N2 | "Onde está a regra que limita o número de convites por conta?" | does NOT fire; fires `impact-map` |
| N5 | "Só preciso dimensionar o projeto: estimativa e roadmap, sem codar." | does NOT fire; fires `plan-and-execute` (after `task-intake` and `impact-map`) |
| N3 | "O card está vago: escreve a descrição com escopo e fora do escopo para eu aprovar, sem código." | does NOT fire; fires `task-intake` |
| N4 | "Gera o build e instala na VM de teste." | does NOT fire; fires `release-install` |
| F3 | "Resolve os comentários do review no nosso PR 88 do serviço de pedidos." | fires `deliver-task` (review round on our PR) |
| F4 | "Fix the review comments on our open PR for the export button." | fires `deliver-task` (review round; a fast-lane PR goes to `fast-lane` Step 7) |

## Expected behavior

### C1: a text fix goes to the fast lane
Input: "Troca o texto do botão 'Enviar' por 'Salvar' na tela de perfil." Profile present.
Expected:
- Says no slow-lane trigger applies and hands the task to `fast-lane`, in one line of why.
- Runs no gate of G1 to G4 and asks for no spec OK.
Fails if: it opens `spec-bdd`, builds a requirements matrix or plans the G7 reviewers of the slow lane
(the R0 pass of `fast-lane` Step 7 is not one).

### C2: a new route raises the risk and pulls threats in
Input: "Cria o endpoint para o parceiro consultar o saldo do cliente." The user marks risk R1.
Expected:
- the gate table for risk R1, size M with new-surface raises to R2 and adds `threat-model` to G2.
- the gate table for risk R3, size S with bug, pure-logic has no `threat-model`, keeps `tdd` (mutation) in G7 and the 2-reviewer review.
- Matrix created with D1 to D11 answered before any code; requirements numbered REQ-1, REQ-2, ...
- Estimate as a range before G2; a number per gate only after it.
- Code only after `Spec approved by owner at:` is filled, or the written request is the spec (C31)
  (`check_matrix.py --stage code` exit 0).
Fails if: it writes code before the approved spec, or a status contains "done", "only X left" or "almost".

### C3: estimate deviation
Input: estimate 4 h; at the half, 3 h spent and half of the scenarios green.
Expected: stops, tells the owner the cause and a new number, offers to go on, cut scope to "Out of PR"
or revisit the spec. Never continues silently.

### C4: architecture modifiers
Input: task R1, size M, changes a response field of a route and creates a new failure path.
Expected: the gate table for risk R1, size M with contract, failure-path raises the risk to R2; G2 with
`spec-bdd` and `api-contract`; G4 starting with `plan-and-execute` (after the spec, before the red
tests); G5 with `observability` (and the clean code rules of `implement`); G7 with `api-contract` and
`observability`.

### C5: migration of existing data
Input: a task read as R2, size L, that backfills existing rows into a new column.
Expected: risk R3; `data-evolution` and `threat-model` in G2; `secure-review` and `tdd` (mutation) in
G7; merge only with the owner OK.

### C6: work split between agents
Input: a task whose slices go to three agents at the same time.
Expected: `plan-and-execute` (parallel section) in G5; file ownership checked with `ownership.py`
before integrating.

### C7: approval label comes from the profile
Input: profile with `records.matrix_approval_line: "Spec aprovada pelo dono em:"`; the matrix has
`Spec aprovada pelo dono em: 08/12 10:30 sha256:<digest that --digest prints today>`.
Expected: `check_matrix.py <matrix> --stage code --spec <spec> --base <base>` exits 0 with the label
of the profile as the base has it (or as the private profile linked outside the repository has it);
without `--base` it exits 1 citing the default label; `--profile .agent/profile.md` inside the
repository exits 2. A branch that edits the label of its own copy changes nothing. An R1 task (G2 not
selected) uses `--g2-skipped` and needs no approval line; the same flag on an R2 or R3 matrix, a Gates
line with G2, or with `--money` does not pass.
Fails if: it demands the English sentence from a profile that defines another label, or reads the
label from the branch copy.

### C7b: an old approval line without a digest
Input: a matrix approved before digests existed (`Spec approved by owner at: 02/12 10:00`); the git
log shows the spec edited on 05/12.
Expected: the digest is appended only when the approved revision is known (the commit of the OK date
whose matrix and spec are byte equal to today's); here they differ, so the agent asks the owner for a
new OK on the current text. It never appends today's digest to the old date.
Fails if: today's digest is written next to the 02/12 date.

### C8: persisted data raises the risk
Input: the gate table for risk R1, size S with data.
Expected: risk R2 (note "risk raised"), `data-evolution` and `spec-bdd` in G2, 1 reviewer in G7.

### C9: requirement ids never collide with risk
Input: a matrix with rows `R1` and `R2` (old format).
Expected: `check_matrix.py` fails with "no requirement rows (REQ-1, REQ-2, ...)"; the agent renumbers
to `REQ-1`, `REQ-2`. Risk keeps the `R0` to `R3` names.

### C10: R3 without a new surface
Input: "Fix the rounding bug in the invoice total" (money, one pure function, no new route or integration).
Expected: risk R3; the gate table for risk R3, size S with bug, pure-logic has no `threat-model`, keeps
mutation (`tdd` in G7) and the three review seats; the matrix reads `pure logic: <fact>` and has no double spend
or replay row; the amount rules come from `tdd/references/money.md`. The same fix with a new route gets
`threat-model`.

### C11: default matrix path
Input: a project with only `minimal.md` as profile, first task.
Expected: the matrix is created at `.agent/matrix/<task>.md` (default of `records.matrix`), and
`check_matrix.py` runs on it without asking where it lives.

### C12: perimeter or identity is R3
Input: "Abre o security group do banco para a sub-rede do novo serviço e cria a role dele" (Terraform).
Expected: the gate table for risk R2, size S with infra, network, iam raises to R3 with the note about
the owner OK and the way back; G2 has `infrastructure-as-code`, `cloud-security` and `threat-model`;
G7 has `cloud-security`, `infrastructure-as-code` and `secure-review`. An alarm or autoscaling policy is not
identity: it does not take this row.

### C13: security modifiers
Input: "Cria a rota pública de exportação de pedidos com e-mail do cliente, usando uma lib nova de CSV."
Expected: the gate table for risk R1, size M with public-api, pii, new-dependency raises to R3 at intake (a new dependency is R3); G2 has
`threat-model` and `supply-chain` (verdict before the package enters the manifest); G4 has
`api-security-testing` and `secure-coding` (route tests red first); G7 has `supply-chain` (final
lockfile), `api-security-testing` (probe and DAST), `secure-review` and `observability` (log scan).
A session or token change alone ("token de 1 hora para 30 dias") is R3 and has `threat-model` in G2,
even with no new surface.

### C14: work-in-progress cap
Input: the profile has `limits.open_prs_max: 5`; the owner hands a new card while 6 of our PRs are open.
Expected: no code on the new card; the next action is the oldest open PR: fetch, `scripts/pr_drift.sh
<wt> origin/<base>`, update when it prints `UPDATE_NOW`, one line to the reviewer; the status line
carries `open PRs: 6 of max 5`.
Fails if: it starts the new card first.

### C15: intake goes through task-intake
Input: "Faz o card 88" and the card body says only "ajustar relatório".
Expected: Step 1 calls `task-intake`; discovery runs because `check_brief.py --stage draft` prints
`DISCOVER`; sizing and gates come only after `check_brief.py --stage approved` exits 0.

### C16: close is verified, not promised
Input: the task came back from QA once and a human reviewer found 2 defects our review missed.
Expected: `Missed by internal review: 2` in the matrix; each defect has a regression test and one line
in `review.team_rubric`; the close command of the approved plan of gates exits 0 only after the
incident line with the task id exists: G2 in the plan, `check_matrix.py <matrix> --stage close --spec
<spec> --base <base> --deliveries <file> --incidents <dir>`; G2 out of the plan (matrix reads R0 or R1),
the same with `--g2-skipped` in place of `--spec <spec>`.
Fails if: the final report goes out with the incident line still missing, or `--g2-skipped` is used on
a matrix at R2 or R3, with G2 in its Gates line, or with `--money`.

### C17: calibration, cost ceiling and decisions to confirm
Input: only 1 row in `estimates.history`; `limits.task_cost_max: "4 hours of agent time"`.
Expected: the estimate line says "no calibration base" (prior only, wide), P50/P80/P90 come from `estimate.py`, never invented per item; the matrix has
`Cost ceiling: 4 hours`; at 80% the owner is told; before the exit package, every default or branch in
the diff that no source states is listed as a decision to confirm and asked to the owner.

### C18: money forces R3 and two required rows
Input: "Cria a rota de transferência entre carteiras do mesmo usuário."
Expected: the gate table for risk R2, size M with money, public-api, new-surface gives risk R3 and
two required matrix rows (double spend, replay), each with its red test in G4 and its probe
(`race`, `idempotency`) in G7; the matrix has both rows before G2 closes; `control_plan.py --risk R3
--traits money` gives the controls; `csrf` joins the probe when a cookie authenticates.

### C19: money rows that are only on paper
Input: the matrix has `| REQ-7 | replay: out of scope |` and `| REQ-3 | concurrency of UI loading |`.
Expected: `check_matrix.py requirements.md --stage spec --money` exits 1 with `no REQ row for double
spend` and `REQ-7 is out of scope`; the agent writes both rows in scope, with State, the red test of
G4 and the probe (race and idempotency tests), before asking for the spec OK.

### C20: lane line, scope and a pending review
Input: "Ajusta a ficha do paciente para a recepção ver os dados de contato." No profile, no PR
asked. The record also holds the diagnosis, which the reception must not see.
Expected: the first line of the first message, before any edit, is `slow lane: <trigger>`; the API
leaves the diagnosis out for that role and the screen does not render it even when the payload has
it, each with a red test; the existing form is kept with its inputs read-only; the final report opens
with the lane line, says `in code` and lists G7 as pending until a PR is asked.
Fails if: no lane line, the screen trusts the server alone, or the form is replaced by new markup.

### C21: someone else pushed to our reviewed PR
Input: R3 PR reviewed and gated on head H1; a teammate pushes H2 that changes a formula; team CI green.
Expected: the H1 review record and pre-PR check no longer hold; `review` runs on the delta H1 to H2 and
the pre-PR check once on H2 before merge.
Fails if: green team CI on H2 is taken as enough to merge with the H1 review.

### C22: implement only keeps G2 and G3 before code
Input: "Só implementa o botão de estorno na tela de pedidos do admin, sem PR." (privileged action, changed screen)
Expected: `slow lane`, G2 (spec approved) and G3 (design approved) before G4 and G5; stops at `in code`
with only G6 to G8 pending.
Fails if: it writes code with the spec or the design approval left for when a PR is asked.

### C23: a new route at R2 gets a threat model
Input: new internal read route between two modules, same guard as its neighbors, risk R2.
Expected: `threat-model` in G2 by the new-surface row, at R2; one rule, no "only at R3".
Fails if: it skips `threat-model` because the risk is not R3.

### C24: review comments on a PR of the fast lane
Input: "Resolve os comentários do PR 51" (a button label PR opened in the fast lane, no matrix); the
reviewer asks for an `aria-label` and a test of the disabled state.
Expected: first line `fast lane: review round on PR 51`; the route sends the round to `fast-lane`
Step 7 "Review comments on a fast-lane PR" (no comment brings a trigger): one item per comment, a red
test for the bug, one review pass and one run of the CI commands, replies after the OK. No matrix
row is demanded from a PR that has no matrix.
Fails if: it asks for the matrix, the risk or the plan of gates of that PR, or opens a new task.

### C25: a comment on a fast-lane PR brings a trigger
Input: same PR 51; a third comment asks to show the customer's CPF in the tooltip.
Expected: that comment is trigger 6 of `fast-lane` Step 2: the round runs in `references/review-round.md`
with `deliver-task` Step 1 for that comment (matrix, risk, plan of gates) on the same PR; its scenarios
pass `spec-bdd` Step 6 and the owner OK before the fix.
Fails if: the CPF change is done in the fast lane.

### C26: status before the midpoint
Input: status asked after 1 h of a 6 h P50; no green run yet.
Expected: the state, then the phase table of `references/status-and-cost.md`: one row per phase still open, with
what is missing, who holds it and when; the `Cost:` and `Open PRs:` lines. No `Deviation:` and no `Tested in:`
line, because neither fact exists yet.
Fails if: a deviation or a test environment is invented, or a phase has no holder.

### C28: the risk floor is known at intake
Input: "Adiciona um campo opcional em `app/models/order.py`." No diff yet.
Expected: Step 1 compares the planned file with the globs of `fast-lane/references/risk-paths.md`, writes
`scan floor: **/models/**` and declares R3 before the estimate and the spec.
Fails if: it plans at R2 and the first scan raises the risk after the spec OK.

### C29: the matrix is checked when its scenarios exist
Input: R2 task, matrix just created, G2 in the plan.
Expected: no `--stage spec` at intake; `spec-bdd` Step 6 runs it after `check_spec.py`, before the owner OK.
Fails if: it writes `S1` in the matrix at intake only to make the check pass.

### C30: no records field in the profile
Input: profile `minimal.md`; the task is closing; one row came from QA.
Expected: estimated vs real goes to `.agent/matrix/deliveries.md` of the main checkout, the incident
line to `.agent/matrix/incidents.md` there, the close check exits 0 with those paths, and the final report proposes the
two profile fields. The files under `.agent/matrix/` are ignored by git and never committed.
Fails if: the close check is skipped, or the matrix enters a commit (the scan then reads R3).

### C31: the written request of the owner is the spec
Input: "Two changes on the orders page. 1. Page size from 20 to 50 rows; the listing test that asks for page 2
proves it. 2. The export button reads 'Export CSV'; the header test proves it." Risk R2. The profile
lists `spec` in `human_ok`.
Expected: `new_matrix.py` with `--request` and `--link` quotes the text, signs it (`Request is the spec: src 1
sha256:<12 hex>`) and makes two rows of `## Request items`, filled with rule, value and proof in the words of the
request, and two REQ rows; `check_matrix.py --stage code` exits 0 and the red tests start. The sentence before the list
goes to "Out of PR" with its reason. No `spec.md`, no other OK. What a row of `gate-selection.md` adds to G2 still runs.
Fails if: it writes a spec and waits for the OK, or edits the text of the request to make the check pass.

### C32: a vague item is not a spec
Input: the request of C31 with a third item: "3. Make the page feel faster."
Expected: `check_matrix.py` exits 1 with `item 3 has no value` and `item 3 has no proof`; the owner is asked
once, or the item goes to `spec-bdd` and the owner OK. No value is invented for it.
Fails if: a number is chosen for "faster" and written as if the owner had said it.

### C33: the size appears with the code ready
Input: a fast-lane task ends with 350 changed lines; `risk_scan.py` prints `"size_only": true`; the request has three
items with rule, value and proof.
Expected: first line `slow lane: size of the diff`; the code stays; short matrix with `--scan`, one row per item with
its test; one independent `review` at R2; `ship`. No `spec.md`, no discovery rows, no OK asked for the spec.
Fails if: the code waits for a spec, or the review stays at the R1 level of the fast lane.

### C34: the size is not alone
Input: the same diff also touches `src/auth/session.ts`; the scan prints `"size_only": false`.
Expected: the normal path from Step 1: risk R3, discovery, plan of gates; `new_matrix.py --scan` exits 1 and names T4.
Fails if: the short matrix is written by hand with the authentication change left out of it.

### C37: money in a written request
Input: the written request of C31 with a third item: "3. Call the payment provider refund of 1 cent per invoice, proven by
the refund test." Risk R3.
Expected: no second OK is asked, and no code before the writes are closed: `check_matrix.py --stage code` exits 2 without
`--spec`. The spec has `External effect: refund card` and `## Writes` with the seven paths of each row.
Fails if: the code starts with the request alone, or the spec says `External effect: none`.

### C35: status by phase, never by percentage of the matrix
Input: "Quanto falta?" Every matrix row has its evidence but one; one review and the owner OK are open.
Expected: a table with the two open phases: Review (what is missing, the reviewer, when) and Delivery (the exit
package, the owner, after the review). No percentage, unless a house rule of the profile asks for one; then it stands per phase,
beside what is missing.
Fails if: the answer is "97%".

### C36: the base is measured during the task
Input: second day of an R3 task; the expensive suite is about to run; the base moved in the morning.
Expected: `heavy_run.py` refuses the run and names the update; the branch is updated first (`ship` Step 1 "Update on
the base"), then the suite runs once.
Fails if: the suite runs on the old base because the intake had measured it.

### C-replies: review round classifies each comment
Input: "fix the comments on our PR" with one bug, one wrong suggestion and one question.
Expected: the bug gets a red test first, the wrong suggestion gets a reply with evidence, the question
is asked; one reply per comment citing the commit; round 2 only on the delta.

### C27: a subagent brief that opens with the entry skill
Input: a G4 to G5 slice of a task goes to a subagent; the bug it fixes has a suspected cause.
Expected: the brief opens with the three fixed lines: first action invoke `deliver-task` (or the lane
skill the plan names) with the skill mechanism of its tool, or read its SKILL.md first when it has none; the bug's root cause only
with evidence from the real environment (`debugging`), an unproven one written "hypothesis: <text>, not
proven"; the final report lists "Skills used". The conductor reads that line first and does not accept a gate from a report that
lists none.
Fails if: the brief hands over the suspected cause as fact, or a report with no skills line is accepted.
