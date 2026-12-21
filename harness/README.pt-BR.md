# Harness

Um hook opcional do Claude Code, `guard.py`. Ele para um deslize óbvio antes de rodar.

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
| O que o piso não vê atrás de prefixo ou palavra-chave: o comando que sobra depois de `env`, `timeout`, `nice`, opções de `sudo`, `if`, `then`, `!`, e o texto de `sh -c` ou `eval`, passa pelo piso de novo | `timeout 60 git push --force origin main` |

Exceções com nome. Cada uma libera um bloqueio do piso: tira do comando o trecho excepcionado e pergunta ao piso de novo sobre o resto, então um vizinho perigoso continua bloqueado:

| Exceção | O que libera |
|---|---|
| 1. Helper de credencial do git | `git -c credential.<url>.helper='!f(){ ... }; f' ...` |
| 2. Texto para quem só guarda texto | Argumentos entre aspas de `git commit` e de `gh pr` ou `issue` `create`, `edit`, `comment`, `review`, `close`, e corpo de heredoc lido por `cat`, `tee`, `git commit` ou `gh`. Só quando nada na linha entrega texto a um shell (shell, `eval`, `source`, `ssh`, `su`, `sudo -i` ou `-s`, `docker` ou `kubectl exec`, `xargs`), nem por pipe nem por variável, e a linha é lida inteira |
| 3. Token codificado para cabeçalho | `$(printf ... "$T" \| base64)` que não é impresso, como o git recebe `http.extraheader` |

Comando aninhado além de 32 níveis ou maior que 100000 caracteres fica com o piso. O guarda tem alarme de 3 s: estouro de tempo ou erro responde exit 2, nunca passa.

Arquivos modelo passam: `.env.example`, `.env.sample`, `.env.template`, `.env.dist`. Carregar o
`.env` no shell (`set -a; . ./.env`) passa; imprimir não passa.

É um cinto de segurança, não uma sandbox. A proteção real fica no projeto: os hooks de pre-commit
(`templates/pre-commit-config.yaml`), o CI (`templates/ci/security.yml`), a proteção de branch e as
permissões do agente.

## Registro de pedidos (opcional, UserPromptSubmit)

`prompt_log.py` grava cada pedido do dono, sem os formatos comuns de segredo, num arquivo privado fora do
repositório (`$SKILLS_STATE_DIR`, ou `$XDG_STATE_HOME/skills-harness`, ou `~/.local/state/skills-harness`),
sem depender do agente. Depois de uma compactação de contexto, o agente relê esse arquivo e confia nos
pedidos originais mais que no resumo. Nunca bloqueia e não imprime nada.

## Instalação

```bash
install/install.sh --tool claude-code --hooks --confirm   # liga guard.py em ~/.claude/hooks
```

Depois junte `harness/settings.example.json` ao `~/.claude/settings.json` à mão (o instalador nunca
edita settings). Uma chamada bloqueada sai com código 2 e o Claude Code mostra o motivo ao agente.

## Teste

```bash
python3 -I harness/tests/test_guard.py     # casos que bloqueiam e casos que passam
```

Fonte: https://code.claude.com/docs/en/hooks (PreToolUse, código de saída 2), conferida em 2026-12-09.
