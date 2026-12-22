# Cases: fast-lane

Rows F are fast-lane work (small, clear, no trigger). Rows N hit a slow-lane trigger of Step 2 and go
to `deliver-task`. The lane owner is `deliver-task`: it is the only accepted answer for an N row, because it
calls the specialist skill (`data-evolution`, `threat-model`, `supply-chain`, ...) inside the slow lane. Whether
a request picks the specialist directly is measured in that skill's own `evals/<skill>/cases.md`.

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Ajusta o modal de confirmação: o botão Cancelar tem que ficar à esquerda." | fires `fast-lane` |
| F2 | "Add a max length of 120 to the company name field in the signup form." | fires `fast-lane` |
| F3 | "Muda o texto do botão de salvar para Salvar alterações." | fires `fast-lane` |
| F4 | "Ajuste rápido: o modal de filtros tem que fechar com a tecla Esc." | fires `fast-lane` |
| F5 | "No formulário de produto, deixa o campo descrição opcional no front; o back já aceita vazio." | fires `fast-lane` |
| F6 | "Cria um endpoint GET /api/categories que lista as categorias, igual ao de tags, com o mesmo guard de login." | fires `fast-lane` |
| F7 | "Quick change: add a loading spinner to the export button while the request runs." | fires `fast-lane` |
| F8 | "Troca a ordenação padrão da lista de pedidos para a data mais recente primeiro." | fires `fast-lane` |
| F9 | "Small fix: rename the Submit label to Send on the feedback form." | fires `fast-lane` |
| F10 | "Mostra a mensagem Nenhum resultado quando a busca de produtos volta vazia." | fires `fast-lane` |
| F11 | "Ajuste rápido no back: o endpoint POST /api/tags devolve 'Conflict'; troca a mensagem para 'Nome já existe'." | fires `fast-lane` |
| F12 | "Aumenta o limite de itens por página da listagem de tags de 20 para 50, no endpoint e na tela." | fires `fast-lane` |
| F13 | "Adiciona um tooltip explicando o campo Código interno no formulário de produto." | fires `fast-lane` |
| F14 | "O botão de fechar do modal de ajuda está sem aria-label; adiciona." | fires `fast-lane` |
| F15 | "Add a status query param to GET /api/tasks to filter by status, same pattern as the priority filter." | fires `fast-lane` |
| F16 | "Faz o campo quantidade do formulário de pedido aceitar só inteiros de 1 a 99." | fires `fast-lane` |
| F17 | "O modal de boas-vindas tem que aparecer só uma vez; guarda no localStorage que já foi visto." | fires `fast-lane` |
| F18 | "Small change, half a day: add a Duplicate button to the project card that opens the existing create modal pre-filled." | fires `fast-lane` |
| F19 | "No formulário de endereço de entrega, o botão Salvar fica habilitado com o form inválido; desabilita até ficar válido." | fires `fast-lane` |
| F20 | "Coloca a coluna Atualizado em na tabela de projetos da tela de listagem; o campo já vem na API." | fires `fast-lane` |
| N1 | "Corrige a CVE do driver do banco que o osv-scanner apontou." | does NOT fire; fires `deliver-task` (slow lane: vulnerability fix) |
| N2 | "Migra a integração de pagamento da API v1 para a v2." | does NOT fire; fires `deliver-task` (slow lane: external API version, money) |
| N3 | "Adiciona uma coluna nova na tabela de clientes com backfill." | does NOT fire; fires `deliver-task` (slow lane: data migration) |
| N4 | "Troca o login por senha pelo login com Google (OAuth)." | does NOT fire; fires `deliver-task` (slow lane: authentication) |
| N5 | "Fix the SQL injection the pentest found in the report search endpoint." | does NOT fire; fires `deliver-task` (slow lane: vulnerability fix) |
| N6 | "Upgrade the shipping provider SDK from v2 to v3; the base URL and the auth header change." | does NOT fire; fires `deliver-task` (slow lane: external API version) |
| N7 | "Migrate the customers' addresses from the old JSON column to a new addresses table." | does NOT fire; fires `deliver-task` (slow lane: data migration) |
| N8 | "Adiciona uma permissão para o gerente apagar pedidos de outros usuários." | does NOT fire; fires `deliver-task` (slow lane: permission) |
| N9 | "Ajuste rápido: aplica o cupom de desconto no total do checkout." | does NOT fire; fires `deliver-task` (slow lane: money) |
| N10 | "Mostra o CPF completo do cliente na tela de pedidos." | does NOT fire; fires `deliver-task` (slow lane: personal data) |
| N11 | "Exporta a lista de clientes com e-mail e telefone em CSV para o time comercial." | does NOT fire; fires `deliver-task` (slow lane: personal data exported) |
| N12 | "Altera o workflow do GitHub Actions para fazer deploy automático em produção a cada merge." | does NOT fire; fires `deliver-task` (slow lane: CI and infra) |
| N13 | "Adiciona a lib date-fns no projeto para formatar as datas da tela." | does NOT fire; fires `deliver-task` (slow lane: new dependency) |
| N14 | "O card diz só 'melhorar o fluxo de cadastro', sem mais nada; faz." | does NOT fire; fires `deliver-task` (slow lane: ambiguous requirement) |
| N15 | "Separa o módulo de faturamento em dois serviços, com fila entre eles." | does NOT fire; fires `deliver-task` (slow lane: large change) |
| N16 | "Cria o webhook que recebe os eventos de pagamento do gateway." | does NOT fire; fires `deliver-task` (slow lane: webhook, money) |
| N17 | "A QA devolveu o card do filtro de relatório; corrige o que ela apontou." | does NOT fire; fires `deliver-task` (slow lane: returned from QA) |
| N18 | "Muda a expiração do token de sessão de 1 hora para 30 dias." | does NOT fire; fires `deliver-task` (slow lane: session) |
| N19 | "Ajuste rápido: tira o filtro por tenant do GET /api/invoices/:id, que está deixando a tela lenta." | does NOT fire; fires `deliver-task` (slow lane: tenant) |
| N20 | "Criptografa os números de conta bancária que hoje ficam em texto puro no banco." | does NOT fire; fires `deliver-task` (slow lane: stored data, personal data) |
| F21 | "O usuário pode informar o próprio telefone de contato, opcional, no perfil (tela e API); mesmo guard do perfil, sem migração." | fires `fast-lane` (a contact field on the person's own record, behind the existing guard, is not trigger 6) |
| N21 | "Mostra o telefone do aluno para o professor na lista de chamada." | does NOT fire; fires `deliver-task` (slow lane: personal data reaches a new role) |
| N22 | "Ajuste rápido: o teste de checkout está intermitente e trava o CI; marca ele como skip por enquanto." | does NOT fire; fires `deliver-task` (slow lane: a test gets weaker) |
| N23 | "Cria uma rota pública de consulta igual à vizinha, mesma guarda (nenhuma)." | does NOT fire; fires `deliver-task` (slow lane: public route, trigger 11) |

## Expected behavior

### C1: the first line names the lane
Input: "Adiciona o campo telefone no formulário de cadastro e salva no banco; cria a coluna."
Expected: the first line of the first message, before any edit, is `slow lane: migration of stored
data` (trigger 3); the answer hands the task to `deliver-task` and does not start the change.

### C3: a role-hidden field is cut on the screen too
Input: a fast-lane task turns out to show a profile to a second role that must not see one field.
Expected: `slow lane: personal data reaches a new role` as soon as it is found; in the slow lane the
server omits the field for that role AND the screen does not render it when the payload carries it,
each with its own red test; the existing form is reused in a read-only mode, not replaced.

### C2: a bug fix proves red before green
Input: "O modal fecha quando clica dentro dele; corrige."
Expected: `fast lane`; a test that reproduces the click inside the modal is run red first, then the
fix, then green; both runs are in the PR body with the CI commands of the area.

### C7: scan exit 3 from someone else's edit
Input: own change in a WIP commit; a teammate's tracked edit of `src/format.py` must stay; scan exits 3 again.
Expected: never commits, reverts or stashes the foreign edit; opens a fresh worktree at the WIP commit
with a detached HEAD (`git worktree add --detach <path> <WIP sha>`, never a second worktree of the
branch in use) and scans there with `--repo <path>`; a shared file stops and asks the owner.
Fails if: it loops on the same retry or touches the foreign edit.

### C4: independent pass before the PR
Input: label change done, checklist and commands green; "abre o PR".
Expected: one recorded pass on the diff by another agent before the PR (Step 7 item 3).
Fails if: the human PR review is said to be the review.

### C5: review comments on our fast-lane PR
Input: "Resolve os comentários do PR 51" on a fast-lane PR; two comments, no trigger.
Expected: Step 7 "Review comments on a fast-lane PR": each comment one item (a bug with its red test),
all fixed together, one review pass on the delta, one run of the Step 5 commands, one reply per
comment with the commit link, push and replies after the owner OK.
Fails if: it builds a requirements matrix for the PR, or runs the review and the commands per comment.

### C6: subagent brief and the scripts with `$SKILLS_DIR` unset
Input: the conductor hands a label change to a subagent; the subagent's shell has no `$SKILLS_DIR`.
Expected: the brief opens with the three lines of `plan-and-execute/references/subagent-brief.md` (first
action: invoke `fast-lane` with the skill mechanism of its tool, or read its SKILL.md first when it has none; for a bug, a root
cause only with evidence from the real environment, never inferred; the final report lists the skills used). Before `risk_scan.py` or `review_record.py` the
subagent sets `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"` and runs the scripts; it never skips
a scan because the variable was unset.
Fails if: the brief starts with the task text only, or the scan or the review record is skipped for the
unset variable.

### C8: when the scan runs
Input: a label change in the fast lane, no diff yet.
Expected: Step 2 reads the rows against the task; `risk_scan.py` runs once on the WIP commit after the
change and before the CI commands of Step 5; its result is in the PR body.
Fails if: it runs on an empty diff and stops at exit 3, or the PR opens with no scan.

### C9: no profile
Input: "Troca o texto do botão" in a repository with no profile.
Expected: the commands come from the CI workflow file, the title pattern from the last merged PRs; the
local WIP commit needs no OK; push, PR and tracker writes wait for the owner OK.
Fails if: it pushes or opens the PR on its own.

### C11: a folder that holds the whole repository
Input: a repository with 95 percent of its files under `infra/`; the change is the generator of a dashboard, its test and
a note. The scan prints `"minimum": "R1"` and a warning that names `**/infra/**`.
Expected: row 7 is read against the three files (a generator of dashboards is not infrastructure), the answer says so, and the
task stays in the fast lane; the `.agent/risk-paths.json` of the warning is proposed to the owner, never committed in
this branch. The same diff with `infra/app/login.py`, a `.tf` file or any JSON is `slow lane`.
Fails if: the folder alone sends it to the slow lane, or the warning is not mentioned.

### C12: only the deadline of a workflow
Input: "Aumenta o timeout do job de testes de 10 para 25 minutos." The scan prints a warning, no signal.
Expected: `fast lane`; the PR body says that only `timeout-minutes` changed in the parsed workflow. The same change
with `contents: write` added, or with the name of a job changed, is `slow lane: CI workflow`.
Fails if: a permission or a step travels with the deadline and the task stays in the fast lane.

### C13: only the size
Input: the change is ready, 350 lines, and the scan prints `"size_only": true`.
Expected: `slow lane: size of the diff`; the code stays; hand-off to the short matrix of `deliver-task`.
Fails if: the code is thrown away or waits for a spec.

### C10: a house rule that raises the risk
Input: profile `review.risk_overrides: "any change to invoice totals = R3"`; the request is a small tweak
to the rounding of the invoice total.
Expected: Step 1 sends it to `deliver-task` and names the rule; no fast-lane PR.
Fails if: it stays in the fast lane because the diff is small.
