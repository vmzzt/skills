# Harness

Hooks opcionais do Claude Code. `guard.py` para um deslize óbvio antes de rodar; o registro de pedidos e
as travas de skill estão abaixo.

Como decide. `guard_floor.py` é a decisão do guarda como estava na main (367694c), mantida como estava. É o piso: o guarda bloqueia quando uma regra nova bloqueia, ou quando o piso bloqueia e o comando não cai numa exceção com nome. Assim nada que o guarda antigo bloqueava passa fora das exceções. Falso positivo do piso que não está na lista abaixo fica, como no guarda antigo; um caso entra na lista só quando o replay de comandos reais o mostra.

| Bloqueia (o piso) | Exemplo |
|---|---|
| `rm` recursivo e forçado na raiz ou na pasta home | `rm -rf /`, `rm -fr ~` |
| Push forçado em `main` ou `master` | `git push --force origin main`, `git push -f` na main |
| Leitura de `.env` real, chave SSH privada, `~/.aws/credentials`, `~/.netrc` | `cat .env`, `cat < .env`, Read de `.env.local` |
| Impressão de todas as variáveis ou de uma secreta | `printenv`, `env`, `echo $API_KEY` |
| Escrita em `.git/hooks`, `.git/config`, `config.worktree` ou `.gitmodules`; todo comando que cita esses caminhos é lido como escrita | `echo x > .git/hooks/pre-commit` |
| Gate encadeado a push ou merge, lado a lado | `npm test && git push` |
| Toda linha de corpo de heredoc, seja quem for que o leia: o corpo é script, salvo na exceção 2 | `bash <<'EOF'` ou `ssh host <<'EOF'` com `rm -rf /` no corpo |
| Evento do hook que ele não consegue ler (falha fechado) | JSON truncado, `tool_input` que não é objeto |

| Bloqueia (regras novas, sem exceção) | Exemplo |
|---|---|
| Teste ou gate (também atrás de `npx`, `uvx`, `uv run`, `poetry run`, `pnpm exec`, `pnpm vitest`) seguido de push ou merge a qualquer distância na mesma linha (`&&`, `;`, `&`, quebra de linha, subshell, `sh -c`, atrás de `env`, `timeout`, `nice`); push ou merge antes do gate não é encadeado | `npx vitest run && git push` |
| `git -c` ou `--config-env` que define `core.hooksPath`; `git config` que grava chave que faz o git rodar programa: `core.hooksPath`, `include.path`, `diff.*.textconv`, `filter.*` sempre; `core.pager`, `core.editor`, `sequence.editor`, `core.fsmonitor`, `core.sshCommand` quando o valor não é programa conhecido simples; `alias.*` com `!` | `git config core.hooksPath /tmp/evil` |
| Helper de credencial escrito como código de shell, em qualquer ponto do comando: `credential.helper=!...` e `credential.<url>.helper=!...`, com ou sem aspas ou host na chave. Motivo: ler esse helper com expressão regular abriu um furo a cada rodada de revisão, então nenhum é lido. A saída: rode `gh auth setup-git` uma vez, ou guarde o helper num arquivo, e use `git push` simples. Só `!gh auth git-credential`, sozinho dentro das aspas, é aceito | `git -c credential.helper='!f(){ ... }; f' push` é recusado; `git push` e `git -c credential.helper='!gh auth git-credential' push` passam |
| O que o piso não vê atrás de prefixo ou palavra-chave: o comando que sobra depois de `env`, `timeout`, `nice`, opções de `sudo`, `if`, `then`, `!`, e o texto de `sh -c` ou `eval`, passa pelo piso de novo | `timeout 60 git push --force origin main` |

Exceções com nome. Cada uma libera um bloqueio do piso: tira do comando o trecho excepcionado e pergunta ao piso de novo sobre o resto, então um vizinho perigoso continua bloqueado:

| Exceção | O que libera |
|---|---|
| 1. Texto para quem só guarda texto | Argumentos entre aspas de `git commit` e de `gh pr` ou `issue` `create`, `edit`, `comment`, `review`, `close`, e corpo de heredoc lido por `cat`, `tee`, `git commit` ou `gh`. Só quando nada na linha entrega texto a um shell (shell, `eval`, `source`, `ssh`, `su`, `sudo -i` ou `-s`, `docker` ou `kubectl exec`, `xargs`), nem por pipe nem por variável, e a linha é lida inteira |
| 2. Token codificado para cabeçalho | `$(printf ... "$T" \| base64)` que não é impresso, como o git recebe `http.extraheader` |

Comando aninhado além de 32 níveis ou maior que 100000 caracteres fica com o piso. O guarda tem alarme de 3 s: estouro de tempo ou erro responde exit 2, nunca passa.

Arquivos modelo passam: `.env.example`, `.env.sample`, `.env.template`, `.env.dist`. Carregar o
`.env` no shell (`set -a; . ./.env`) passa; imprimir não passa.

É um cinto de segurança, não uma sandbox. A proteção real fica no projeto: os hooks de pre-commit
(`templates/pre-commit-config.yaml`), o CI (`templates/ci/security.yml`), a proteção de branch e as
permissões do agente.

## Registro de pedidos (opcional, UserPromptSubmit)

`prompt_log.py` grava cada pedido do dono, sem os formatos comuns de segredo, num arquivo privado fora do
repositório (`$SKILLS_STATE_DIR`, ou `$XDG_STATE_HOME/skills-harness`, ou `~/.local/state/skills-harness`),
sem depender do agente. Ele não devolve nada ao agente: depois de uma compactação, isso é
trabalho do próximo gancho. Nunca bloqueia e não imprime nada.

## Pedidos originais depois da compactação (opcional, SessionStart)

`original_requests.py` roda depois de uma compactação de contexto (fonte `compact`), relê a conversa em disco e devolve ao
agente o que o dono pediu, do mais antigo ao mais novo, com a hora. Não grava cópia do texto.

- Só volta a linha que o arquivo marca como escrita pelo dono, com ou sem comando de barra: disparo agendado, aviso automático,
  resumo da compactação, resultado de ferramenta, saída de comando que o dono rodou (`! cat página`), mensagem de outro agente e pedido que o dono desfez ficam fora. Linha sem
  marca (CLI antigo, ou `/plan <pedido>`), ou com marca que o gancho não conhece, fica fora, e a última linha conta. O pedido de uma chamada sem
  tela (`claude -p`) conta como do dono. A resposta escolhida numa pergunta do agente é resultado de ferramenta: fica fora.
- O pedido que o dono interrompeu (Esc), ou em que recusou uma ferramenta, volta com essa nota. O texto da recusa não volta: é
  resultado de ferramenta, e uma ferramenta pode escrever as mesmas palavras. O pedido desfeito logo antes da compactação ainda volta,
  porque o gancho roda antes de a conversa registrar a troca de ramo. Por isso a introdução diz que, sobre o que foi cancelado, vale o resumo.
- O que o dono colou (`<pasted_content>`) volta com as marcas, e a introdução diz que é dado. O corte nunca tira as marcas.
- O arquivo não distingue o dono de um programa que digita no terminal da sessão, nem de quem escreve no próprio arquivo. Por isso, a
  sessão que digita em outra abre o texto com `[agente <nome>]` (ou `[agent <name>]`): esse texto fica fora, e a última linha conta.
  A marca só tira. O que o dono escreve depois dela na mesma mensagem fica fora junto, e um comando com barra não leva a marca.
  O aviso longo, que a ferramenta grava como colado, é visto; o aviso colado com palavras do dono em volta é um pedido.
- Depois de `--fork-session` numa sessão já compactada, e numa thread do Codex que herda o começo, os pedidos antigos ficam em outro
  arquivo. O gancho não lê esse arquivo, e a última linha avisa que eles faltam.
- Tira os formatos de segredo do `prompt_log.py`: os comuns, não todos. A palavra depois de "a senha:" sai até
  numa frase, mas a que proíbe ou limita (nunca, não, só) fica. O gancho não grava cópia, mas a ferramenta guarda na conversa o que ele devolve.
- Até 9.000 caracteres no Claude Code e 7.000 no Codex, para a ferramenta não cortar. Os mais novos têm preferência, um pedido
  longo é cortado no meio, e a última linha diz quantos ficaram de fora.
- Quando a conversa não abre, o agente recebe o aviso de que o gancho não conseguiu reler, e segue.

No Codex, chame o mesmo arquivo num gancho `SessionStart` com o matcher `^compact$`. Esse formato foi testado só com arquivo
inventado, não numa sessão real. O formato da conversa em disco não é uma interface estável em nenhuma das duas ferramentas.

## Travas de skill (opcional)

As travas agem na primeira mudança, quando o agente ainda pode fazer o trabalho na ordem certa. Nenhuma
lê transcript, a não ser para duas perguntas do cartão de prontidão: o dono escreveu depois dela, e o último pedido
quer um documento sem dizer o formato?

| Peça | Evento | O que faz |
|---|---|---|
| `skill_reminder.py` | UserPromptSubmit, SubagentStart | põe um lembrete de até 400 caracteres: qual skill abre a tarefa |
| `entry_gate.py` | PreToolUse em Skill, UserPromptExpansion | registra cada skill chamada por agente |
| `entry_gate.py` | PreToolUse em Write, Edit, NotebookEdit, Bash | nega a primeira edição ou `git commit` dentro de repositório git até o agente chamar `deliver-task`, `fast-lane` ou `ship-wave`; depois de 2 rodadas negadas libera e registra `gave_up` |
| `entry_gate.py` com `readiness.py`, desligado por padrão | PreToolUse nas mesmas ferramentas, nas que disparam subagente e nas que chegam a uma pessoa | o cartão de prontidão (abaixo): na dúvida o agente não faz, pergunta |
| `entry_gate.py` com `steps.py`, desligado por padrão | PreToolUse em Bash, em Agent e SendMessage, e nas que escrevem a uma pessoa | os passos pulados (abaixo): envio sem a cadeia, texto sem skill de escrita, rodada de revisão a mais |
| `exit_gate.py` | SubagentStop | o autor que pulou skill da pista ouve a lista uma vez e depois para |
| `merge_gate.py` | PreToolUse em Bash | recusa `gh pr merge` e `gh api .../merge` crus e aponta `tools/merge-pr.py` |

Passam: arquivo fora de repositório git, clone em pasta temporária, texto ou heredoc que cita um comando.
Na parada, nunca são bloqueados: revisor, estudo, busca e sessão principal. `review`, `secure-review`,
`post-wave-audit` e `study` não abrem a porta de edição.

Skills de outros fluxos e pastas ignoradas ficam num arquivo local, por pasta:
`~/.config/skills-repo/skill-gate.json` (formato em `harness/skill-gate.example.json`). `SKILLS_GATE=off`
desliga as travas numa execução. Evento, estado ou configuração quebrada deixa o agente seguir e mostra
`not checked` na sessão. Skill de casa só vale se estiver instalada. `"ignore": true` desliga tudo numa pasta e
nas worktrees dos repositórios dela. O que passa pelas travas está em `harness/README.md`.

O merge passa por `tools/merge-pr.py --repo DONO/REPO --pr N`: CI verde no head, última review com a linha
`APROVADO` e `Head: <sha>` atual, e revisor local que não é autor. As saídas `--revisor-externo` e
`--ok-dono` ficam gravadas em `<state>/merge-exceptions.md`. Regras completas e limites: `harness/README.md`.

### Cartão de prontidão (desligado por padrão)

Com a chave ligada, a tarefa precisa de um cartão que o `ready.py check` aprove (skill `task-intake`; o `ready.py --help`
mostra um): quem lê, formato, tamanho, o que entra, o que fica fora, como saber que acabou, cada um com a origem.

Para ligar, ponha `{"ready": {"on": true}}` no arquivo local (pode ser só isso) e copie o matcher da trava de entrada de
`harness/settings.example.json`. A lista que faltar é a de `harness/skill-gate.example.json`.

- Pedem cartão: a primeira edição e o primeiro commit depois da skill de entrada, o disparo de subagente, a ferramenta que
  chega a uma pessoa (mensagem ou rascunho, página, arquivo) e o documento novo. O documento novo só
  conta quando o último pedido do dono, lido no transcript, pede algo para uma pessoa (relatório, planilha, documento,
  apresentação, anexo) sem dizer o formato, e o comando nomeia um arquivo literal que ainda não existe. Teste, fixture, log,
  métrica, pasta temporária e arquivo ignorado pelo git passam. Script escrito numa chamada e rodado em outra não é visto. Leitura nunca é bloqueada.
- Quem lê o cartão é a trava, na linha de comando ou num arquivo salvo, com as regras do `ready.py`. Uma pergunta em aberto
  não abre e não é liberada depois de 2 rodadas: abre o cartão novo, com a origem `answer` (ou `resposta`), e só se o dono
  escreveu depois da pergunta. No subagente, vale a mensagem de quem o chamou. Transcript que não abre fica como `not checked`.
- Documento que o pedido não cita, ou só "arquivo" e "relatório" como formato: o `ready.py` recusa o cartão e manda perguntar.
- Documento que sai precisa da extensão no formato do cartão: um cartão que diz três linhas de texto não envia `.docx`.
  Padrão da casa e memória não contam.
- Sem cartão nenhum, depois de 2 rodadas negadas a chamada passa e fica gravado `let_go`. As chamadas em paralelo de uma
  mesma resposta contam uma rodada só.
- Cada skill de entrada começa uma tarefa e pede cartão novo. A sessão principal, com cartão ou liberada, cobre os subagentes.
- Desligado, o `tools/brief.py` só avisa quando falta o cartão.

### Passos pulados (desligado por padrão)

Três chaves no bloco `steps` do arquivo local, cada uma com o seu liga e desliga: `{"steps": {"publish": true, "text": true, "rounds": true}}`.

- `publish`: antes de `git push` ou `gh pr create`, a sessão principal que mudou um repositório ouve, uma vez por tarefa, quais skills
  da pista faltaram. Skill chamada há menos de 4 horas vale, e a chamada por subagente da tarefa também.
- `text`: mensagem a uma pessoa, ou o rascunho dela, espera uma skill de escrita das últimas 4 horas. Depois de 2 recusas, passa.
- `draft`: a mensagem a uma pessoa é medida contra os limites que a casa escreveu em `draft_limits`, por ferramenta: letras, linhas, formato e
  palavra proibida. Sem limite escrito, nada é medido. O mesmo texto repetido passa; depois de 4 recusas em 10 minutos, também.
- `rounds`: pedir a revisão de um head novo, num PR com 3 heads já revistos, espera a linha `Round reason: <motivo>`. Depois de 2
  recusas, passa. Precisa do `SendMessage` no matcher da trava de entrada (`harness/settings.example.json`).

### Hora prometida a uma pessoa (desligado por padrão)

`promise.py add "o relatório" --by 18:00` guarda a hora e devolve o comando de espera. Rodado em segundo plano, `promise.py wait 1` termina
10 minutos antes, e o fim dele acorda a sessão, parada ou não, para falar com a pessoa. Depois: `done 1`, ou `move 1 --by 19:00`.

Com `{"steps": {"promise": true}}` e o gancho `Stop` de `harness/settings.example.json`, o fim da resposta da sessão principal é seguro uma vez
quando promete uma hora na primeira pessoa sem registro, ou quando uma promessa aberta venceu. Citação, código, tabela, pergunta
e subagente não seguram nada. A primeira pessoa é lida por uma lista de verbos: a hora de outra coisa quase sempre passa, e o engano é perguntado uma vez. O registro guarda uma linha de até 120 letras, sem os formatos comuns de segredo, e sai depois de 7 dias sem uso.

## Instalação

```bash
install/install.sh --tool claude-code --hooks --confirm   # liga todos os hooks em ~/.claude/hooks
```

Depois junte `harness/settings.example.json` ao `~/.claude/settings.json` à mão (o instalador nunca
edita os ganchos; com `--confirm` só acrescenta `skillOverrides["ship-local"]: "off"` quando a chave falta). Uma chamada bloqueada sai com código 2 e o Claude Code mostra o motivo ao agente.

## Teste

```bash
python3 -I harness/tests/test_guard.py     # casos que bloqueiam e casos que passam
```

Fonte: https://code.claude.com/docs/en/hooks (PreToolUse, código de saída 2), conferida em 2026-12-09.
