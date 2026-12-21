# Harness

Um hook opcional do Claude Code, `guard.py`. Ele para um deslize óbvio antes de rodar:

| Bloqueia | Exemplo |
|---|---|
| `rm` recursivo e forçado na raiz ou na pasta home | `rm -rf /`, `rm -fr ~` |
| Push forçado em `main` ou `master` | `git push --force origin main`, `git push -f` na main |
| Leitura de `.env` real, chave SSH privada, `~/.aws/credentials`, `~/.netrc` | `cat .env`, Read de `.env.local` |
| Impressão de todas as variáveis ou de uma secreta | `printenv`, `env`, `echo $API_KEY` |
| Teste ou gate (também atrás de `npx`, `uv run`, `poetry run`) seguido de push ou merge na mesma linha de comando (`&&`, `;`, `&`, quebra de linha, subshell, `sh -c`, atrás de `env`, `timeout`, `nice`); `;` dentro de aspas e `git stash push` não contam | `npx vitest run && git push` |
| Escrita em `.git/hooks`, `.git/config` ou `config.worktree`; ler passa, e `.gitmodules` passa | `echo x > .git/hooks/pre-commit` |
| `git -c` ou `--config-env` que define `core.hooksPath`; `git config` que grava chave que faz o git rodar programa (`core.hooksPath`, `include.path`, `filter.*` sempre; `core.pager`, `core.editor`, `core.fsmonitor`, `core.sshCommand` quando o valor é shell, caminho ou pipe; `alias.*` com `!`) | `git config core.hooksPath /tmp/evil` |
| Os mesmos verbos perigosos em qualquer lugar do texto cru do comando (force push na main, `rm -rf` da raiz, escrita de `core.hooksPath` ou em `.git/hooks`, gate antes de push), a menos que o parser prove que o trecho é comentário ou argumento entre aspas de um comando sem shell na linha | `x='rm -rf /'; $x` |
| Script entregue a um shell por heredoc ou here-string; comando aninhado além de 32 níveis ou maior que 100000 caracteres (bloqueado) | `bash <<'EOF'` com force push no corpo |
| Comando escondido em `$(...)` ou crase, também dentro de aspas duplas | `echo "$(rm -rf /)"` |
| Evento do hook que ele não consegue ler (falha fechado) | JSON truncado, `tool_input` que não é objeto |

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
