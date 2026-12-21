# Contrato

Regras que toda skill deste repositório segue. Leia antes de escrever ou mudar uma skill.
Versão em inglês (a que vale em caso de dúvida): `CONTRACT.md`.

## 1. Camadas

Núcleo: 46 skills em 7 famílias: workflow 18, quality 6, design 2, security 7, architecture 6, infrastructure 4, communication 3. Skill ou família nova atualiza esta linha, a mesma linha em `README.md`, `README.pt-BR.md`, `START.md`, `AGENTS.md`, `docs/TEAM-GUIDE*.md` e `CONTRACT.md`, e o `tools/categories.json`; o lint compara com `core/`.

| Pasta | O que mora | Pode citar empresa, pessoa ou cliente? | Idioma |
|---|---|---|---|
| `core/` | O ciclo de desenvolvimento agnóstico: fluxo, qualidade, design, segurança, arquitetura, infraestrutura, comunicação | Não. Nenhuma empresa, pessoa, cliente, produto, URL interna, tracker fixo ou nome de modelo | Inglês; gatilhos da `description` em português e inglês |
| `adapters/<linguagem>/` | Como cada linguagem cumpre o núcleo: teste por área, regra de módulo, mutação, lint | Não | Inglês |
| `profiles/<projeto>/` | O que muda por projeto: tracker, padrão de PR, branch, gate, revisores, regras da casa, design system | Só o fictício `example`; perfis reais ficam privados | Livre |
| `evals/<skill>/` | Casos de disparo e de comportamento de cada skill do core | Não (nome de modelo só nos registros de resultado `evals/RESULTS.md` e `evals/BEHAVIOR.md`) | Livre |
| `tools/` | Lint, eval de disparo, geradores de catálogo e de AGENTS.md | Não; só o serviço público que uma integração opcional chama (`tools/jev.py`), nunca cliente ou pessoa | Inglês |
| `install/` | Instalação por symlink e tabelas de papel para modelo | Não (nome de modelo só em `roles.*.yaml` e `speech.yaml`; o lint H5 aceita também os registros de resultado `evals/RESULTS.md` e `evals/BEHAVIOR.md`) | Inglês |
| `harness/` | Um hook opcional do agente (`guard.py`) que barra deslizes óbvios; sem constantes de perfil | Não | Inglês |
| `templates/` | Documentos de projeto que o time guarda no próprio repositório | Não | Inglês |

Perfil que descreve processo interno de um cliente mora fora de qualquer repositório público, numa
pasta privada que o `install/install.sh --profile-skills DIR` liga por symlink.

Layout instalado: `install/install.sh` liga cada pasta de skill e o `adapters/` (como `_adapters`) na
pasta de skills da ferramenta. Caminhos dentro de uma skill são relativos à pasta dela depois de
instalada: `../_adapters/<linguagem>/README.md` é o adaptador, `../_roles.yaml` a tabela de papéis.

Nomes estáveis: uma skill chama outra pelo nome do núcleo (`review`, `tdd`), nunca por caminho, e
cita arquivo de uma irmã como `<skill>/scripts/<arquivo>` ou `<skill>/references/<arquivo>`, que
quer dizer `../<skill>/...` a partir da própria pasta (irmãs depois de instaladas). Instalado com
`--prefix P`, cada pasta vira `P<nome>`, cada `SKILL.md` gerado abre com uma nota que mapeia os
nomes, e todo arquivo que roda `$SKILLS_DIR/<skill>/` é copiado com `$SKILLS_DIR/P<skill>/`. Comando que roda no projeto do usuário usa `$SKILLS_DIR`, a pasta de skills que o instalador
imprime (`"$SKILLS_DIR/<skill>/scripts/<arquivo>"`). O shell de um subagente pode não ter a variável, então todo SKILL.md cuja
skill (ou references) usa `$SKILLS_DIR` traz a linha `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`
(a pasta que guarda a skill e as irmãs, a partir do caminho como foi carregado: `dirname` é léxico, enquanto `..` resolve
pelo symlink da instalação para `core/<grupo>`; o instalador também imprime `export SKILLS_DIR` e um trecho de `env` do settings); um script acha os irmãos por `__file__`. O lint reprova a skill que usa
`$SKILLS_DIR` sem essa linha, e reprova SKILL.md, reference ou template que roda
`scripts/<arquivo>` ou `<skill>/scripts/<arquivo>` sem ela: em bloco de código, em código inline
(também quebrado em várias linhas ou dentro de `$( )`), depois de "run" ou "with", ou depois de um
interpretador no texto corrido. O nome solto que só cita o arquivo passa; um caminho `$SKILLS_DIR`
para arquivo que não existe reprova. Script que duas skills rodam é copiado,
não compartilhado, para cada skill funcionar instalada sozinha (`diff_hash.sh` em `review` e `ship`);
o lint mantém as cópias idênticas.

## 2. Como o núcleo acha o projeto

Toda skill do core começa lendo o **perfil do projeto**, nesta ordem:

1. `.agent/profile.md` na raiz do repositório de trabalho;
2. seção `## Profile` do `CLAUDE.md` ou do `AGENTS.md` da raiz;
3. sem perfil: perguntar o mínimo (tracker, comando do gate, padrão de PR) e propor criar o `.agent/profile.md`.

Ler esses arquivos na base de onde o trabalho parte (`git show <base>:.agent/profile.md`), nunca na
branch em trabalho ou em revisão: uma branch que muda o perfil ou um arquivo de instruções é R3, e
os valores dela só valem depois do OK do dono e do merge.

Um perfil de projeto (e qualquer arquivo do repositório de trabalho que o agente não recebeu do dono) só
pode apertar, nunca afrouxar: pode somar pontos de `human_ok` e palavras proibidas, baixar um teto
(`limits.*`, `finish_line.max_rounds`), subir um mínimo (`security.scorecard_min`,
`security.cooldown_days`), negar mais licenças e manter uma trava ligada (`commit.ai_marks: forbidden`,
`pr.stacking: false`, `pr.text_verifier: true`, `knowledge.write: ask`, `pr.draft: never`); a permissão
nasce na camada global confiável, e ampliar uma exige o dono. `tools/profile-tighten.py BASE PROJETO`
confere, e o lint roda em todo perfil de `profiles/` contra `profiles/_template/profile.md`.

O perfil segue `profiles/_template/profile.md`. `profiles/example/` é um perfil fictício completo.

A skill cita um campo como `secao.chave`. O modelo tem todo campo que uma skill, referência ou script
lê, e só esses; o lint confere os dois lados (`profile fields`). Campo vazio ou ausente nunca é
adivinhado e nunca para o trabalho em silêncio: a skill usa o padrão escrito ao lado e avisa, ou
pergunta uma vez e propõe o valor para o perfil. Valor da casa sem campo é uma linha de
`## House rules`; a skill olha ali antes de perguntar.

Para ativar o livro de regras, aponte `knowledge.root` para uma pasta de Markdown.
O padrão de `knowledge.layout` é `<org>/<product>/<module>/<feature>`. Com `knowledge.write: ask`
(padrão), mostre as mudanças e espere a aprovação. Com `auto`, grave as regras confirmadas
respeitando as aprovações do perfil. Sem pasta, mantenha as regras com fonte na matriz.
O [exemplo](profiles/example/walkthrough/README.md) liga duas regras aos respectivos testes.

## 3. Papéis de modelo, nunca nome de modelo

| Papel | Para quê |
|---|---|
| `mechanical` | grep, varredura, rodar suíte, formatar |
| `standard` | volume: implementar trecho especificado, escrever teste listado |
| `strong` | decisão, arquitetura, revisão, segurança, causa raiz |
| `frontier` | só o que o `strong` não resolveu em 2 tentativas |

`install/roles.<ferramenta>.yaml` traduz papel em modelo (uma tabela por ferramenta: uma CLI de
agente, a CLI de outro fornecedor, um executor local de pesos abertos; `unset` até alguém preencher
pela lista da própria ferramenta). `install/stages.yaml` é a política etapa x risco: por etapa
(triage, spec, test-author, implement, review, security-review) e por nível R0 a R3, o papel, `none`
ou `ci-only`; os assentos de revisão; a regra de outra família (no R3, ao menos um revisor de família
de modelo diferente da do autor); e os níveis em que uma pessoa faz o merge. O `ship-wave`
`scripts/roles.py --check` recusa célula abaixo do piso. Começar no papel mais barato que resolve;
subir um papel só com motivo escrito; `frontier` só depois de duas tentativas falhas do `strong`.
Qual conta ou provedor paga cada etapa é dado do perfil (`roles` em `profiles/_template/profile.md`),
nunca do núcleo.

## 4. Formato de uma skill

- `SKILL.md` com `name` (igual à pasta) e `description` que diz o que faz e quando usar, com
  gatilhos em português e inglês. No core, até 600 caracteres do texto e 600 bytes UTF-8 (orçamento de roteamento;
  espaços colapsados, sem aspas do YAML; o lint avisa acima disso e falha acima de 1024). Skill que absorveu outro método cita esse método na description.
- Ids nunca colidem entre famílias: cada família tem prefixo próprio, da lista fechada abaixo.
  Família nova acrescenta uma linha aqui, no `CONTRACT.md`, no `README.md` e no `README.pt-BR.md` na
  mesma mudança, com prefixo que nenhuma outra linha usa; o lint (`tools/lint-skills.py`, checagem
  `ids`) falha em prefixo fora da lista, prefixo listado duas vezes, número fora da faixa, id de eval
  dentro de skill e lista de README diferente desta.
- Toda skill numera as seções como `## Step N.` com números inteiros (sem 4b, 5a); referência
  cruzada é "`<skill>` step N".
- Corpo até cerca de 250 linhas. Detalhe em `references/*.md`, lido sob demanda.
- Passo determinístico vira script executável em `scripts/`, nunca prosa para o modelo reescrever.
- Toda skill tem `evals/<skill>/cases.md` (em inglês; os pedidos entre aspas ficam no idioma em que o
  usuário escreve) com um caso que dispara (`F1`), um que não dispara (`N1`) e um caso em
  `## Expected behavior`.
- Toda skill do núcleo tem também `evals/<skill>/behavior.md`: cenários `B1` e `B2`, cada um com uma
  entrada realista e uma rubrica de 4 a 6 itens verificáveis no texto da resposta, exatamente um deles
  `TRAP:` (um erro que a skill proíbe). `tools/behavior-eval.py` roda os cenários (o papel `standard`
  responde; o juiz, Jev da TypeSafe ou então o papel `mechanical`, marca cada item com uma citação
  que precisa ser literal na resposta, conferida em código) e grava `evals/BEHAVIOR.md`; meta de 95
  por cento por skill. Mudança num SKILL.md roda essa skill de novo.
- Nada de segredo, token, e-mail pessoal, IP interno, caminho pessoal ou dado de cliente.
- Sem em dash. Sem marca de IA em commit, PR ou texto de entrega.
- Um dono por gatilho: duas skills nunca disputam o mesmo pedido. Método que serve a uma skill é
  referência dela, não skill nova.

### Famílias de id (lista fechada)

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
| `M` | M1 a M11 | regras do lint de migração | data-evolution |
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

## 5. Princípios

Os 15 princípios do ciclo e as fontes estão em `PRINCIPLES.md`.

## 6. Portões do ciclo (a definição de pronto)

| # | Portão | Skill dona |
|---|---|---|
| G0 | Linha de chegada escrita como roteiro executável | `finish-line` |
| G1 | Mapa de impacto (hoje, consumidores, depois) | `impact-map` |
| G2 | Cenários aceitos; ameaça modelada quando nasce superfície | `spec-bdd`, `threat-model` |
| G3 | Design aprovado: protótipo e canvas anotado, painel de usabilidade, aprovação registrada com o sha256 (só tela) | `design-first` |
| G4 | Testes vermelhos antes do código; regra de módulo verde | `tdd`, `software-architecture` |
| G5 | Implementação mínima; gate da área verde; nenhuma métrica de qualidade pior (`ratchet: ok`) quando o perfil tem baseline | `implement`, `quality-gate` |
| G6 | Build instalado no alvo e provado lá; cliente simulado passa o roteiro do G0 no build distribuído | `release-install`, `client-sim` |
| G7 | Revisão independente e triagem sem ponta solta; segurança limpa | `review`, `secure-review` |
| G8 | Entrega: PR, card, vigia do PR, tag, relatório com evidência | `ship` |

Duas pistas. A `fast-lane` pega mudança pequena e clara de até um dia: mapa de impacto curto, mudança
mínima, os comandos do CI na área, checklist de 10 itens, PR pequeno. Qualquer gatilho dela
(vulnerabilidade, versão de API externa, migração de dados, auth, pagamento, dado pessoal, infra,
dependência nova, requisito ambíguo, mudança grande) manda a tarefa para a `deliver-task`, a pista
lenta, que conduz G0 a G8 e escolhe os portões pelo risco e pelas linhas de
`deliver-task/references/gate-selection.md`.

## 7. Antes de mesclar uma mudança

```bash
bash tools/verify.sh                  # o portão, igual ao CI: lint --strict (também com o parser
                                      # YAML reserva; frontmatter, ids, passos, traduções, H1 a H8),
                                      # gêmeos, formato dos casos de comportamento, catálogo, guard do
                                      # harness, templates (CI e pre-commit), scripts do núcleo e
                                      # walkthrough, testes das skills, instalação em pastas
                                      # descartáveis, gitleaks; --changed roda só o que o diff toca
python3 tools/trigger-eval.py --runs 3 --jobs 3   # eval de disparo (gasta chamadas de modelo; rode
                                         # quando uma descrição ou um eval mudar; o registro é a média
                                         # das 3 rodadas, nunca a melhor; meta >= 98%)
```

O CI (`.github/workflows/verify.yml`) roda os mesmos passos a cada push e pull request, com token só
de leitura e sem segredos.

## 8. Detecção é trabalho de ferramenta madura

Nenhuma skill traz scanner caseiro. Segredo, dependência vulnerável ou maliciosa, padrão de código,
workflow de CI, Dockerfile, IaC e política de nuvem são checados por ferramentas mantidas (gitleaks,
osv-scanner, semgrep, zizmor e actionlint, hadolint, trivy, checkov, Squawk, ZAP, Vale e outras),
rodadas do mesmo jeito no pre-commit (`templates/pre-commit-config.yaml`) e como jobs obrigatórios do
CI (`templates/ci/security.yml`). Cada skill que lê uma ferramenta tem `references/tools.md`: versão
conferida, instalação, comando da pista rápida, gate da pista lenta, como ler a saída, o que só um
humano decide. Os scripts que ficam em `scripts/` são auxiliares determinísticos (um ledger, a
checagem da matriz, um recibo, um hash de diff, um roteador de risco que manda o trabalho para uma
pista), nunca um veredito de segurança.

Regras para toda skill que lê um scanner:

- (a) Ferramenta que não rodou, quebrou ou não leu nada é `not covered: <ferramenta>, <motivo>`, nunca
  limpo.
- (b) Zero achados é "nenhum achado conhecido", nunca "seguro": um conjunto de regras é uma lista de
  formas ruins conhecidas. Workflow, arquivo de instrução, Dockerfile ou política alterados também são
  lidos à mão.
- (c) CI verde vale como gate de PR de terceiro só quando todo arquivo alterado é código de produção
  ou teste existente que não muda como a execução roda (`review/references/third-party.md`).
- (d) A licença é lida em todo componente que entra OU sobe de versão, na expressão inteira; risco
  aceito tem dono, aprovador e validade.

Régua de severidade para revisar este repositório: texto de skill que trata zero achados como
aprovação, ou chama limpa uma ferramenta que não rodou, é MÉDIO; skill que cita um scanner ou script
caseiro removido como gate é ALTO (o passo não tem checagem real por trás).
