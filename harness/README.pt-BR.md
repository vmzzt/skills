# Harness

Hooks opcionais do Claude Code. `guard.py` para um deslize óbvio antes de rodar (os outros: registro
de pedidos e aderência às skills, abaixo):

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

## Aderência às skills (opcional): entrada, saída e merge

Skill só ajuda quando o agente roda. O benchmark de trabalho real (`evals/REAL-WORK-BENCHMARK.md`) achou a
cadeia da pista lenta rodando em cerca de uma tarefa a cada dez, e listar a cadeia no brief não mudou isso.
Estes hooks fazem cumprir a cadeia em vez de descrever. A cadeia vem do `chain_for` de
`tools/skill-adherence.py`, fonte única; os hooks acham o arquivo pelo caminho real, então funcionam
ligados em `~/.claude/hooks`.

| Peça | Evento | O que faz |
|---|---|---|
| `entry_hook.py` | UserPromptSubmit, SubagentStart | Põe uma linha curta (menos de 400 caracteres): a primeira ação de tarefa nova é a skill de entrada (deliver-task, fast-lane se pequena, study se só leitura) pela ferramenta Skill; e o seat do transcript |
| `exit_hook.py` | Stop, SubagentStop | Mede o transcript que fecha a partir da skill de entrada; bloqueia a parada (`{"decision": "block", "reason": ...}`) com a lista exata do que falta ao autor |
| `guard.py` (seção de merge) | PreToolUse (Bash) | Recusa `gh pr merge` sem review aprovada no GitHub ou sem comentário `APROVADO` cujo `seat:` leva a um transcript revisor que chamou review e não abriu o PR |
| `tools/brief.py` | à mão | Imprime o brief do subagente (3 linhas fixas, `Lane:`, `Chain:`, "Do not review your own work", campos finais com `Skills used:`); `--check` recusa brief incompleto |
| `tools/pre-merge-adherence.sh` | à mão (Codex e ferramentas sem estes hooks) | A checagem de seat do merge mais a declaração no corpo do PR (`Lane:` e `Skills used:` cobrindo a cadeia do autor) |

O autor deve toda skill da cadeia menos os assentos de revisão (review e secure-review são de outro agente,
cobrados no merge); `ship` só quando abriu PR; teste vermelho antes e verificação só quando escreveu
arquivo; prova (`finish-line`) sempre; na pista lenta, o risco declarado (`Risk: Rn`); no subagente, o
relatório com `Skills used:` sem citar skill que não chamou. A sessão principal só é cobrada quando o turno
fecha a tarefa (`Skills used:` na última mensagem, ou PR aberto) ou quando escreve arquivo sem skill de
entrada; uma pergunta ao dono passa.

Nunca prende o agente: depois de 2 bloqueios no mesmo item ele deixa parar e grava `gave_up`; uma linha com
o token do bloqueio (`skills-exc:<10 hex>`) na fila de exceções (`$SKILLS_EXCEPTIONS_FILE`) libera como
`exception`; qualquer erro libera como `error`. Cada desfecho vira uma linha JSON em
`<state>/adherence.jsonl`, sem texto do transcript; `harness/exit_hook.py --report` conta.

## Instalação

```bash
install/install.sh --tool claude-code --hooks --confirm   # liga guard.py, prompt_log.py, entry_hook.py, exit_hook.py em ~/.claude/hooks
```

Depois junte `harness/settings.example.json` ao `~/.claude/settings.json` à mão (o instalador nunca
edita settings). Uma chamada bloqueada sai com código 2 e o Claude Code mostra o motivo ao agente.

Hooks de aderência, passo a passo (o dono ou o maestro instala, depois da revisão): (1) ligue os hooks com o
comando acima; (2) no bloco `env` do `settings.json`, defina `SKILLS_EXCEPTIONS_FILE` e, se preciso,
`SKILLS_TRANSCRIPTS_DIR`; (3) junte as entradas `UserPromptSubmit`, `SubagentStart`, `Stop`, `SubagentStop`
e `PreToolUse` do exemplo; (4) prove numa sessão descartável; (5) no Codex, o plano roda
`tools/pre-merge-adherence.sh <PR>` antes de cada merge. Para desfazer, tire as entradas do `settings.json`.

## Teste

```bash
python3 -I harness/tests/test_guard.py     # 41 casos que bloqueiam, 22 que passam
python3 -I harness/tests/test_exit_hook.py   # e os outros harness/tests/test_*.py, tools/test-brief.py
```

Fonte: https://code.claude.com/docs/en/hooks (PreToolUse, código de saída 2), conferida em 2026-12-09.
