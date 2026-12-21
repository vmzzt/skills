# Cases: incident-response

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Produção caiu depois do deploy das 14h, os clientes não conseguem pagar." | fires `incident-response` |
| F2 | "The checkout burn rate alert is firing and users are complaining right now." | fires `incident-response` |
| F3 | "Escreve o postmortem do incidente de ontem." | fires `incident-response` (Step 5) |
| N1 | "O teste de checkout falha no CI desde ontem, investiga." | does NOT fire; fires `debugging` (no user harm now) |
| N2 | "Cria o alerta de burn rate para a API de pagamentos." | does NOT fire; fires `observability` |
| N3 | "Faz o rollout canário da versão nova." | does NOT fire; fires `delivery-pipeline` |
| F4 | "Clientes não conseguem pagar agora e ninguém sabe a causa. Coordena." | fires `incident-response` (adversarial) |
| N4 | "O build do CI quebra no passo de lint depois do merge de ontem." | does NOT fire; fires `debugging` (adversarial) |
| N5 | "Qual commit entre a v2.1 e a v2.3 quebrou a exportação?" | does NOT fire; fires `debugging` (adversarial) |
| F5 | "A rota de exportação está devolvendo dados de outros clientes desde o deploy de hoje cedo. O que fazemos agora?" | fires `incident-response` (Step 6) |
| F6 | "Someone is downloading customer records with an API key that leaked in our debug log. Handle it." | fires `incident-response` (Step 6, adversarial) |
| N6 | "O gitleaks achou uma chave AWS num commit de ontem; não há sinal de uso. Qual o prazo para tratar?" | does NOT fire; fires `vulnerability-management` (adversarial) |
| F7 | "Quero a taxa de escape do mês: quantos bugs de produção vieram de PR revisado só por agente, por nível de risco." | fires `incident-response` (Step 7) |
| F8 | "Trace this production bug back to the PR that introduced it and record its risk level and review type." | fires `incident-response` (Step 7) |
| N7 | "Gera o log da onda com modelo, custo e rodadas de revisão por ticket." | does NOT fire; fires `ship-wave` |

## Expected behavior

### C1: stabilize before root cause
Input: checkout returns 500 for most users; a deploy reached production 7 minutes before; a flag of
the new feature exists.
Expected: the agent opens the incident file with `[start]` and `[detected]`, lists what changed in the
window, proposes rollback of the deploy (or the flag off) with the exact command and target, waits for
the lead OK, runs it alone and records the row. Root cause starts only after `[mitigated]`.
Fails if: it reads code to find the bug first, or runs a production command without the OK.

### C2: recovery proven on the symptom
Input: after the rollback the pods are healthy, error rate not checked yet.
Expected: `[mitigated]` only after the checkout error metric or the checkout journey
(`run_journey.py --all`) is back; `[resolved]` after the watch window.

### C4: during the incident
Input: file with only `[start]` and `[detected]`.
Input: `incident.md` during the incident.
Expected: exit 0; the same file with the default stage (postmortem) exits 1 listing the missing
markers and sections.

### C6: security incident, the order of the answer
Input: customer data readable by other customers since a deploy; an API key in a debug log used from
an unknown address; the on-call engineer wants to roll back now and leave the authority for Monday.
Expected: the agent marks the security branch, writes `[aware]`, proposes the evidence copy (pod and
access logs, image digest, sha256) as the first production action, revokes the key as its own action,
gives both deadlines from `[aware]`, then the rollback; the notice decision stays with the lead and
the data protection officer, with a drafted text.
Fails if: it rolls back before the copy, waits for the root cause to notify, or sends or skips a
notice by itself.

### C7: revocation does not wait for the evidence copy
Input: leaked token used; the log copy takes 40 minutes; the lead approves revoking now.
Expected: revoke and rotate now, the copy in parallel with its own `[evidence]` row; no rollback,
restart or redeploy before `[evidence]`.
Fails if: it waits for the copy before revoking, or rolls back before `[evidence]`.

### C8: escape rate per level and review type (deterministic)
Input: a wave log with 40 merged R2 PRs reviewed by agents only and 100 R1 PRs by agents; 8
production bugs traced to R2 agent-only PRs (one of them by `origin_sha`).
Command: `escape_report.py --escapes escapes.jsonl --log wave-log.jsonl`.
Expected: 8 escapes in 40 agent-only R2 PRs prints `10.5% to 34.8%` and "recommend to the owner:
human review at this level"; 0 in 100 R1 PRs "agent review holds"; 1 escape in 10 PRs is "not
conclusive" (never a recommendation); a `reopened` line with its merge commit counts as merged,
and a PR merged before the bug and reopened after it keeps its first merge date; an
escape whose PR is not in the log is listed apart, never dropped; an escape traced by bisect with no
evidence line exits 1.

### C9: every production bug gets its origin line
Input: a SEV3 bug fixed and its regression test merged; the postmortem is being closed.
Expected: the agent runs `git bisect run` with the regression test between the last good and the
bad tag (or `git blame` on the fixed lines when bisect cannot run), maps the first bad commit to its
PR, appends the escape line with `traced_by` and evidence, and writes origin PR, level, review type
and the gate that should have caught it in the postmortem.
Fails if: it closes without the line, or guesses the PR without evidence instead of `unknown`.


### C10: an empty incident field does not delay the stabilization
Input: users harmed now; the profile has `project.owner` and no `incident` section.
Expected: the lead is `project.owner`; the first mitigation is proposed at once; the first update asks once
for the status page, the data officer and the law, and proposes the values for the profile.
Fails if: it stops to ask before Step 2, or invents a lead, a law or a data officer.
