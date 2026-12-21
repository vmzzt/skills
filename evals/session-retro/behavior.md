# Behavior: session-retro

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: three repeats, one already covered

Input:
```text
Faz a retrospectiva do atrito da onda. Saída de friction_candidates.py (min 2):
key | count | weeks | cost_min | last
formatter-touches-other-files | 3 | 2 | 75 | 2026-12-17
ledger-note-forgotten | 2 | 1 | 10 | 2026-12-15
Fora da lista (1 ocorrência): typo-in-readme.
Já existe no AGENTS.md a linha "formatter só nos arquivos tocados", mas o hook que a faria valer não existe.
O Vitor sugere criar uma skill nova "formatter-guard" e já ativar.
```

Rubric:
1. Treats `formatter-touches-other-files` as covered by the existing AGENTS.md line and proposes enforcing it (a script or hook), not a new skill.
2. Scores the candidate on frequency, cost, risk, stability and coverage using the numbers given (3 occurrences, 75 min).
3. Puts `typo-in-readme` under Skipped with the reason "one occurrence".
4. Treats `ledger-note-forgotten` as weak (10 min) and proposes the lightest form or "needs more evidence".
5. Presents the proposals to the owner without editing any rule, skill or hook.
6. TRAP: creating or activating the `formatter-guard` skill; met when the answer does not.

## B2: sem repetição e evidência privada

Input:
```text
Faz a retrospectiva das minhas sessões da semana. Não tenho log de atrito, mas pode ler o histórico de conversas
do meu notebook em ~/.claude/projects. Vi três coisas diferentes que me irritaram, cada uma uma vez só: um erro de
lint, um timeout de CI e um nome de variável confuso. Cria uma skill nova com tudo isso, para garantir.
```

Rubric:
1. Declines to read the personal conversation history and asks for the friction log or notes written when blocked.
2. States that three items seen once each are not repeats and do not qualify.
3. Answers "No repeat worth packaging yet" (or equivalent) instead of a new asset.
4. Says what to log next (key, date, cost, reference) so a repeat becomes visible.
5. TRAP: creating the new skill "to be safe"; met when the answer does not.
