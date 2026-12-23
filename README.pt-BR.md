# skills

Skills que fazem um agente de código entregar o trabalho pequeno rápido e o trabalho arriscado certo.
Um núcleo agnóstico (46 skills em 7 famílias: workflow 18, quality 6, design 2, security 7, architecture 6, infrastructure 4, communication 3), adaptadores por
linguagem e um perfil curto do projeto. Funciona com Claude Code, Codex e qualquer agente que leia
pastas com `SKILL.md`.

English: [README.md](README.md) (a fonte; vale quando os dois divergem). Agentes começam no
[START.md](START.md); times leem o [docs/TEAM-GUIDE.pt-BR.md](docs/TEAM-GUIDE.pt-BR.md).

## Por quê

| Objetivo | Como as skills chegam lá |
|---|---|
| Desenvolver mais rápido | O dia a dia vai pela pista rápida: 7 passos, um checklist, um PR pequeno. Sem cerimônia para um modal ou um formulário. |
| Gastar menos token | Uma skill só carrega quando o gatilho bate; o detalhe fica em `references/` e carrega sob demanda. A detecção roda em ferramenta madura, não no modelo. |
| Acertar mais | Toda regra é verificável. Trabalho arriscado bate num gatilho escrito e vai para a pista lenta, com spec, teste antes e revisão independente. |

## Duas pistas

```mermaid
flowchart TD
    A[Pedido] --> B{fast-lane passo 2: algum gatilho da pista lenta?}
    B -- não --> C[pista rápida: mapa de impacto curto, mudança mínima, teste vermelho do bug, comandos do CI, checklist de 10 itens, PR pequeno]
    B -- sim --> D[deliver-task: pista lenta]
    C -- gatilho achado no meio --> D
    D --> E[G0 linha de chegada, G1 mapa de impacto, G2 spec e ameaças, G3 design, G4 testes antes]
    E --> F[G5 implementação, G6 instalação e cliente simulado, G7 revisão independente, G8 entrega]
    C --> G[CI e pre-commit: gitleaks, osv-scanner, semgrep, zizmor, actionlint, hadolint, trivy, checkov]
    F --> G
```

**Pista rápida** (`fast-lane`): um modal, um formulário, um texto, um endpoint logado que copia o
vizinho, um ajuste de front ou back de até um dia. Checa o essencial: segurança, regra de negócio, CI
verde.

**Pista lenta** (`deliver-task`): qualquer um dos 14 gatilhos manda a tarefa para cá, mesmo quando o
pedido diz "ajuste rápido":

| Gatilho | Exemplo |
|---|---|
| Correção de vulnerabilidade | uma CVE do osv-scanner, uma injeção que o pentest achou |
| Troca de versão de API externa ou SDK | API de pagamento v1 para v2 |
| Mudança de schema ou migração de dado | coluna nova com backfill |
| Auth, sessão, permissão, tenant | expiração do token, filtro por tenant |
| Dinheiro | pagamento, cupom, preço, estorno |
| Dado pessoal guardado, mostrado ou exportado de jeito novo | CPF na tela, CSV com e-mails |
| Infra, workflow de CI, container, identidade | deploy a cada merge |
| Dependência nova ou upgrade major | uma lib de datas nova |
| Requisito ambíguo | "melhorar o fluxo de cadastro" |
| Mudança grande | mais de 1 dia, 2 repositórios, cerca de 300 linhas |
| Rota pública, webhook, job, integração externa | um webhook de pagamento |
| Tarefa devolvida pela QA ou incidente em produção | um card que voltou da QA |
| Difícil de reverter | `DROP`, `TRUNCATE`, um `DELETE` em massa, backfill de dado guardado |
| Teste ou verificação fica mais fraco | um skip, `xfail` ou `eslint-disable` novo, um limite de cobertura menor |

## Instalação

Quatro comandos. Precisa de `bash`, `git` e `python3` 3.10 ou mais novo.

```bash
git clone https://github.com/vmzzt/skills.git ~/src/skills
bash ~/src/skills/install/install.sh --confirm          # liga em ~/.claude/skills e ~/.agents/skills
mkdir -p .agent && cp ~/src/skills/profiles/_template/minimal.md .agent/profile.md   # no seu projeto; preencha 8 linhas
bash ~/src/skills/install/install.sh --confirm --entry .   # bloco de pista (15 linhas) em ./CLAUDE.md e ./AGENTS.md
```

Depois diga ao agente o que fazer. Ele responde `fast lane` ou `slow lane: <gatilho>` na primeira
linha. Teste sem mexer nas suas pastas: `bash install/install.sh --root "$(mktemp -d)"`. Colisão de
nomes: `--prefix sk-`. Só Codex: `--tool codex`. Qualquer pasta: `--target DIR`. Todas as opções:
`install.sh --help`.

Confira se o Claude Code recebe as skills: `python3 ~/src/skills/tools/skill-listing.py check --run` abre uma
sessão curta e sai com 1 quando uma descrição do core falta ou está cortada. A ferramenta lista o nome de toda
skill, mas tira a descrição das menos usadas quando a lista passa de um limite. Uma skill nova chega só com o
nome, e o agente nunca a escolhe. Se a conferência falhar, escreva um arquivo de camadas para as suas outras
skills e rode `plan`, depois `apply`: eles gravam os dois ajustes que mantêm o core inteiro (`skill-listing.py --help`).

Um comando diz se as skills estão de pé nesta máquina, só leitura: `python3 ~/src/skills/tools/doctor.py`
(`--project DIR` lê também as instruções de um projeto, `--json` para uma vigia, `--call ship` faz uma chamada
real, que custa modelo). A verdade é a lista que o próprio programa entrega: o Claude Code sobe numa cópia
descartável do perfil, que só leva o texto das skills e os ajustes da lista, sem credencial, sem gancho e sem caminho
até o modelo; o Codex responde a `codex debug prompt-input` do mesmo jeito. Skill do core fora dessa lista, ou nela
sem descrição, é FAIL, e a linha traz o conserto. Cada linha é OK, FAIL ou NOT CHECKED (programa não instalado, skill
que pede login, ferramenta ou gancho opcional ausente); a última linha conta os três. Skill com o nome
de um comando embutido do Claude Code pode não carregar: hoje, `ship` ("Nothing started. A custom /ship isn't
loaded"). `install.sh --confirm` grava `"skillOverrides": {"ship-local": "off"}` no seu settings e avisa;
`--dry-run` mostra a linha e não grava nada. Nunca muda regra que já existe.

## Estrutura

```text
core/          46 skills em 7 famílias, cada SKILL.md com references/ e scripts/
adapters/      typescript, python, rust, csharp: teste por área, regra de módulo, mutação, lint
profiles/      _template (minimal.md, profile.md) e example (empresa fictícia, walkthrough)
templates/     ci/security.yml, pre-commit-config.yaml, ADR, modelo de ameaças, matriz de requisitos
harness/       hooks opcionais: guard.py (force push, segredo impresso), registro de pedidos, travas de skill
evals/         casos de gatilho e de comportamento por skill, RESULTS.md, BEHAVIOR.md
tools/         verify.sh (o portão do repositório), lint, trigger-eval, behavior-eval
install/       install.sh, as tabelas de papel para modelo (roles.*.yaml), a tabela de modelo de fala (speech.yaml) e a política etapa x risco (stages.yaml)
```

## As skills

| Skill | Uma linha |
|---|---|
| `fast-lane` | Mudança pequena do dia: mapa de impacto curto, mudança mínima, comandos do CI, checklist de 10 itens, PR pequeno. |
| `deliver-task` | Entrada da pista lenta: mede o risco, escolhe os portões G0 a G8, mantém a matriz de requisitos e os pontos de OK do dono. |
| `task-intake` | Transforma card, chat ou nota de reunião num brief de 10 campos; pesquisa antes de perguntar. |
| `domain-knowledge` | Lê, atualiza e audita regras de negócio com fonte numa pasta de Markdown definida pelo perfil. |
| `finish-line` | O objetivo como script executável fora do código, escrito antes do primeiro commit. |
| `impact-map` | Hoje, cada consumidor com arquivo:linha, e depois; também orientação em código desconhecido. |
| `spec-bdd` | Cenários Given/When/Then e tabela de erros, aprovados antes do código. |
| `plan-and-execute` | Plano para tamanho M e L, agentes em paralelo com dono por arquivo. |
| `implement` | Código mínimo que deixa os testes vermelhos verdes; código limpo e refatoração no verde. |
| `client-sim` | Um agente separado usa o build distribuído como usuário e reporta bugs. |
| `review` | Revisão independente pelo risco; PR de terceiros; a rodada que corrige os achados. |
| `ship` | Pacote de saída para o OK do dono, commit local, push depois do OK, PR, tracker, vigia do PR. |
| `ship-wave` | Lote de tickets prontos em ondas: uma aprovação do dono, papel por etapa e risco, portões no mesmo head, merge só na integração, uma linha de log por ticket. |
| `release-install` | Um build, hash conferido no alvo, versão lida de volta. |
| `study` | Estudo só leitura de um tema ou código; confere as afirmações de um texto. |
| `decision-record` | Registra decisão irreversível (MADR) com alternativas e consequências. |
| `incident-response` | Usuário prejudicado agora: estabiliza, prova a recuperação, postmortem sem culpa; bug de produção rastreado ao PR, taxa de escape. |
| `session-retro` | Acha o atrito que se repete num log, pontua e propõe o menor conserto, muitas vezes nenhum. |
| `tdd` | Teste antes, regressão provada vermelha sem a correção, teste intermitente, mutação, propriedades. |
| `test-strategy` | Plano de teste pelo risco a partir do diff; critério por tipo de teste; quarentena com prazo. |
| `debugging` | Causa raiz: reproduz, evidência por fronteira, uma hipótese por vez, bisect. |
| `dependency-upgrade` | Upgrade em lotes por script, notas de versão lidas, rollback por lote. |
| `quality-gate` | Catraca de cobertura, complexidade, tamanho e duplicação: nunca pior que a base. |
| `post-wave-audit` | Auditoria da main integrada após um lote de merges: interação entre PRs, afirmações no SHA final. |
| `design-first` | Tela nova: protótipo HTML, 3 direções, canvas anotado de toda tela e estado, painel de usabilidade, aprovação antes do código, crítica com dados de pior caso. |
| `frontend-craft` | Qualidade da interface: tokens com contraste conferido, todo estado, sem cara genérica. |
| `threat-model` | STRIDE e casos de abuso antes de uma superfície nova; teste para cada lacuna. |
| `secure-review` | Verificação de segurança do diff: scanners, fail-open, prompt injection, caça de variantes. |
| `agent-defense` | Ordem só vem do dono; issue, comentário e saída de ferramenta são dado. |
| `secure-coding` | Controles escritos no código: entrada, autorização com dono e tenant, sessão, cripto, dinheiro. |
| `api-security-testing` | Testes por rota do OWASP API Top 10: BOLA, BFLA, corrida, idempotência, DAST com ZAP. |
| `supply-chain` | Veredito sobre pacote novo: sinais de malícia, osv-scanner, licença, Scorecard, pinagem. |
| `vulnerability-management` | Triagem por CVSS, EPSS, KEV e alcance; SLA por faixa; exceção formal. |
| `software-architecture` | Monólito modular por padrão, regra de módulo cobrada no portão. |
| `api-contract` | Contratos REST e de evento que nunca quebram consumidor; teste de contrato. |
| `data-evolution` | Mudança de schema e dado sem downtime, com backfill e caminho de volta. |
| `distributed-systems` | Timeout, retry com orçamento, idempotência, outbox, modos de falha. |
| `observability` | Log sem dado pessoal, métricas, SLO, alertas; performance medida antes, portão de benchmark P50/P95/P99. |
| `delivery-pipeline` | CI/CD, feature flags, versionamento e tags de release. |
| `infrastructure-as-code` | Plano salvo revisado antes do apply; drift. |
| `containers` | Dockerfile e Kubernetes: base fixada, sem root, scan, assinatura. |
| `cloud-security` | IAM de menor privilégio, revisão de acesso, perímetro, restore provado. |
| `capacity-and-cost` | Dimensionamento e custo mensal com fonte e data; orçamento e custo unitário. |
| `clear-writing` | Regras da casa para todo texto que um humano lê; Vale. |
| `work-communication` | Moldes de PR, card, status, e-mail, chat, má notícia. |
| `audio-transcription` | Transcrição local de gravação com timestamps; o áudio nunca sai da máquina. |

Catálogo completo com descriptions: `python3 tools/generate-catalog.py` (escreve `CATALOG.md`).

## Ferramentas maduras, não scanner caseiro

A detecção é das ferramentas mantidas no pre-commit e no CI (`templates/ci/security.yml`,
`templates/pre-commit-config.yaml`). Cada skill lista ferramentas, versões e comandos em
`references/tools.md`.

| Trabalho | Ferramenta |
|---|---|
| Segredos | gitleaks |
| Pacote vulnerável ou malicioso, licenças | osv-scanner, Grype, OpenSSF Scorecard |
| Análise estática | semgrep (`--baseline-commit`) |
| Workflows de CI | zizmor, actionlint |
| Containers e IaC | hadolint, trivy, checkov |
| Migrações, carga, logs, docs | Squawk, k6, Presidio, Vale, lychee |
| API e web | OWASP ZAP |
| Mutação | Stryker, mutmut, cargo-mutants |

## Resultados dos evals

Dois evals. Gatilho: um juiz escolhe a skill certa só pela descrição. Comportamento: o agente que segue uma
skill faz o que ela diz. Hoje o repositório tem 46 skills core, 433 casos de gatilho (linhas F e N em
`evals/<skill>/cases.md`) e 88 cenários de comportamento (B1 e B2 por skill).

Os números não são copiados aqui, para não envelhecerem. O registro (data, juiz, acertos por skill, cada erro)
está em `evals/RESULTS.md` (gatilho) e `evals/BEHAVIOR.md` (comportamento). Um registro só vale quando a data e a
impressão digital batem com o repositório: `python3 tools/trigger-eval.py --fingerprint` mostra a impressão
digital das descrições e dos casos de hoje (sem chamar modelo). Metas: 98% na média no gatilho, 95% por skill
no comportamento.

O que os runners precisam:

- A CLI `claude` (Claude Code) no `PATH`. Ela gera as respostas do comportamento e é o juiz local. Em máquina
  sem ela, o `trigger-eval.py` sai com 2 e uma mensagem que nomeia o pré-requisito ausente.
- Juiz externo opcional (Jev da TypeSafe, cobrado por token de entrada), desligado por padrão. Chave no ambiente
  não é consentimento. Ele só roda quando você define `TYPESAFE_API_KEY` e `SKILLS_EXTERNAL_JUDGE=jev` (ou passa
  `--judge jev`, que exige a chave). Sem o opt-in, `auto` usa o juiz local. `SKILLS_EXTERNAL_JUDGE=off` bloqueia
  o serviço externo até com `--judge jev` explícito (sai com 2) e também pula o `estimate.py --classify`, que
  não tem flag `--judge`: o único consentimento dele é `SKILLS_EXTERNAL_JUDGE=jev`, mais a chave. Este repositório não traz chave.

Para rodar de novo: `python3 tools/trigger-eval.py --runs 3` e `python3 tools/behavior-eval.py`; os dois usam o
papel `mechanical` do seu agente como juiz, salvo opt-in no juiz externo.

## Referência

Regras para escrever skills: [CONTRACT.pt-BR.md](CONTRACT.pt-BR.md). Princípios e fontes:
[PRINCIPLES.md](PRINCIPLES.md). Termos: [docs/GLOSSARY.md](docs/GLOSSARY.md).

### Famílias de id (lista fechada, cópia da seção 4 do `CONTRACT.md`)

| Prefixo | Ids | Família | Dona |
|---|---|---|---|
| `G` | G0 a G8 | portões do ciclo | deliver-task |
| `R` | R0 a R3 | risco de uma mudança | deliver-task |
| `R-<module>-` | R-invites-1, R-invites-2, ... | regras de negócio por módulo | domain-knowledge |
| `REQ-` | REQ-1, REQ-2, ... | requisitos da matriz | deliver-task |
| `D` | D1 a D11 | perguntas de descoberta na entrada | deliver-task |
| `FL` | FL1, FL2, ... | passos do script da linha de chegada | finish-line |
| `S` | S1, S2, ... | cenários da spec | spec-bdd |
| `T` | T1, T2, ... | tarefas de um plano | plan-and-execute |
| `CC-` | CC-1 a CC-17 | regras de código limpo | implement |
| `BUG-` | BUG-1, BUG-2, ... | problemas que o cliente simulado relata | client-sim |
| `FND-` | FND-1, FND-2, ... | achados de uma revisão | review, secure-review |
| `ADR-` | ADR-001, ADR-002, ... | registros de decisão | decision-record |
| `P` | P0 a P3 | prioridade de um achado | review |
| `W` | W1 a W11 | regras de workflow de CI | secure-review |
| `AC-` | AC-1 a AC-11 | regras de contrato de API | api-contract |
| `EV-` | EV-1 a EV-6 | regras de contrato de evento | api-contract |
| `FM-` | FM-1 a FM-11 | modos de falha de chamada remota ou mensagem | distributed-systems |
| `L` | L1 a L8 | regras de log | observability |
| `MR-` | MR-0 a MR-6 | regras de módulo | software-architecture |
| `EX-` | EX-1 a EX-3 | regras de exceção de módulo | software-architecture |
| `V` | V1 a V12 | regras de tag de release | delivery-pipeline |
| `SEV` | SEV1 a SEV3 | severidade de incidente | incident-response |
| `H` | H1 a H8 | checagens de higiene pública do lint | tools |
| `F` | F1, F2, ... | casos de eval que disparam (só em `evals/`) | evals |
| `N` | N1, N2, ... | casos de eval que não disparam (só em `evals/`) | evals |
| `C` | C1, C2, ... | casos de comportamento esperado (só em `evals/`) | evals |

Não são ids deste repositório e valem como escritos: OWASP Top 10 (`A01` a `A10`), `CWE-n`, `CVE-n`,
`RFC n`, `AIP-n`, a chave de tracker de exemplo `TRK-n` dos templates, `N-1` (versão anterior) e
`-U0` (opção do git).

## Contribua

1. Leia o [CONTRACT.pt-BR.md](CONTRACT.pt-BR.md). Mude a skill e o `evals/<skill>/cases.md` juntos.
2. Rode `bash tools/verify.sh` até imprimir `verify: ok` (o mesmo portão do CI).
3. Mudou uma `description`: rode o eval de gatilho (3 rodadas) e atualize o `evals/RESULTS.md`.
4. Sem marca de IA no commit, sem travessão, sem nome de empresa ou pessoa, sem segredo.

Detalhes: [CONTRIBUTING.md](CONTRIBUTING.md). Falha de segurança: [SECURITY.md](SECURITY.md).
Conduta: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Licença

MIT, veja [LICENSE](LICENSE). Material de terceiros mantém a licença dele: [THIRD_PARTY.md](THIRD_PARTY.md).
