# Harness

Hooks opcionais do Claude Code. `guard.py` para um deslize óbvio antes de rodar; o registro de pedidos e
as travas de skill estão abaixo.

| Bloqueia | Exemplo |
|---|---|
| `rm` recursivo e forçado na raiz ou na pasta home | `rm -rf /`, `rm -fr ~` |
| Push forçado em `main` ou `master` | `git push --force origin main`, `git push -f` na main |
| Leitura de `.env` real, chave SSH privada, `~/.aws/credentials`, `~/.netrc` | `cat .env`, Read de `.env.local` |
| Impressão de todas as variáveis ou de uma secreta | `printenv`, `env`, `echo $API_KEY` |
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

## Travas de skill (opcional)

As travas agem na primeira mudança, quando o agente ainda pode fazer o trabalho na ordem certa. Nenhuma
lê transcript.

| Peça | Evento | O que faz |
|---|---|---|
| `skill_reminder.py` | UserPromptSubmit, SubagentStart | põe um lembrete de até 400 caracteres: qual skill abre a tarefa |
| `entry_gate.py` | PreToolUse em Skill, UserPromptExpansion | registra cada skill chamada por agente |
| `entry_gate.py` | PreToolUse em Write, Edit, NotebookEdit, Bash | nega a primeira edição ou `git commit` dentro de repositório git até o agente chamar `deliver-task`, `fast-lane` ou `ship-wave`; depois de 2 rodadas negadas libera e registra `gave_up` |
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

## Instalação

```bash
install/install.sh --tool claude-code --hooks --confirm   # liga todos os hooks em ~/.claude/hooks
```

Depois junte `harness/settings.example.json` ao `~/.claude/settings.json` à mão (o instalador nunca
edita settings). Uma chamada bloqueada sai com código 2 e o Claude Code mostra o motivo ao agente.

## Teste

```bash
python3 -I harness/tests/test_guard.py     # 18 casos que bloqueiam, 9 que passam
```

Fonte: https://code.claude.com/docs/en/hooks (PreToolUse, código de saída 2), conferida em 2026-12-09.
