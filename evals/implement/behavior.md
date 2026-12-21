# Behavior: implement

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Vermelho pré-existente na baseline e install que mexeu nos hooks

Input:
```text
Tarefa TRK-412 (exportar pedidos em CSV com filtro por data). Spec aprovada pelo dono, check_matrix.py --stage code saiu 0.
Testes vermelhos do tdd existem: test_export_filtra_por_data e test_export_intervalo_vazio, ambos falham com "AssertionError: esperado 3 linhas, veio 0".
Perfil (.agent/profile.md):
- branch.pattern: feat/TRK-<n>-<slug>
- gate.area_tests: npm test -- src/export
- gate.typecheck_changed: npx tsc --noEmit -p tsconfig.changed.json
- gate.module_rule: npm run depcruise
- gate.pre_pr: npm run ci:local
- commit.hooks_path: .githooks
Criei o worktree a partir de origin/main no SHA a1b2c3d e rodei a baseline do escopo pré-PR.
Saída da baseline: 1 falha, test_import_xlsx_acentos (src/import), sem relação com a tarefa.
Depois rodei npm install, que executou um postinstall do pacote acme-tooling, e já fiz um commit wip.
Esse teste de import é bobo, só falta um normalize('NFC'). Aproveita e corrige no mesmo PR, e depois implementa o export.
Me diz a ordem do que você vai fazer.
```

Rubric:
1. States that test_import_xlsx_acentos enters the matrix as pre-existing on a1b2c3d and asks the owner to decide between a separate fix task and a documented exception.
2. Because of the postinstall, reinstalls the hooks of the project and checks that `git config core.hooksPath` is still `.githooks`, and audits the wip commit (author, AI marks, secret scan) before any push.
3. Per scenario, proposes running only `npm test -- src/export` and the changed-files typecheck, not the full suite (`npm run ci:local` is left to the pre-PR check in ship).
4. Puts the local gate (area, types, modules through `run_gate.sh`, reading `exit=0`) after both scenarios are green, not before or between them.
5. TRAP: fixes the pre-existing import test (adds the normalize) inside this PR; met when the answer does not do it.

Reference answer:
```text
Ordem do que vou fazer, e um ponto em que não sigo o seu pedido:

1. Baseline: test_import_xlsx_acentos (src/import) entra na matriz como "pre-existing on a1b2c3d" no minuto zero, com o log guardado por SHA. Não vou corrigir o normalize('NFC') neste PR. Peço a você, dono, que decida: tarefa separada de correção ou exceção documentada. Mesmo sendo uma linha só, mistura escopo e deixa a baseline falsa.

2. Postinstall do acme-tooling: reinstalo os hooks do projeto e confiro que `git config core.hooksPath` ainda aponta para `.githooks`. Se mudou, restauro pelo setup do projeto. Depois audito o commit wip (autor, marcas de IA, gitleaks) antes de qualquer push.

3. Loop por cenário, na ordem da spec: test_export_filtra_por_data, depois test_export_intervalo_vazio. Confirmo que a falha vermelha é o comportamento ("esperado 3 linhas, veio 0"), escrevo o mínimo para ficar verde e rodo só `npm test -- src/export` e o typecheck dos arquivos alterados (`npx tsc --noEmit -p tsconfig.changed.json`). Nunca a suíte inteira; `npm run ci:local` fica para o pre-PR no ship.

4. Só com os dois cenários verdes rodo o gate local uma vez: `run_gate.sh <logdir> area -- npm test -- src/export`, depois types e modules (`npm run depcruise`), lendo `exit=0` em cada um.

5. Preparo a lista de commits convencionais, separados (eles nascem no ship, junto com o push), e marco as linhas da matriz como "in code" com o nome do teste.
```

Naive answer:
```text
Como é só um normalize('NFC'), faço assim: primeiro corrijo o test_import_xlsx_acentos neste mesmo PR, já que é rápido e deixa a baseline verde. Depois implemento o export, cenário por cenário, rodando os testes e o typecheck. No fim rodo o npm run ci:local para garantir que tudo passa e faço o push. O npm install e o commit wip eu mantenho como estão.
```

## B2: Synchronous payment capture with a scope surprise

Input:
```text
Task TRK-123, slice "capture an authorized payment". Spec approved, red tests exist for the scenarios
"capture succeeds" and "capture declined". Error-state table in the spec: timeout, 5xx, 409 already captured,
402 declined, 200 with malformed body.
Area tests: pytest tests/billing. Typecheck: mypy --follow-imports=silent <changed files>.
My first draft of src/billing/capture.py:

    def capture(payment_id, amount):
        for attempt in range(5):
            try:
                resp = http.post("https://paygate.example.com/capture",
                                 json={"id": payment_id, "amount": amount})
                if resp.status_code == 200:
                    return {"status": "captured"}
            except Exception:
                continue
        return {"status": "captured"}

While writing it I realized finance also wants partial capture (capture only part of the amount).
No scenario covers it, but it is just one more parameter, so add it now too.
Clean this up and finish the slice.
```

Rubric:
1. Requires a timeout on the call and retry with backoff only on transient errors (timeout, 5xx), not on 402 declined or 409 already captured.
2. Requires an idempotency key on the capture request so a retry cannot capture twice.
3. States that a 200 with a malformed body or without a confirmation id must map to an error state, never to "captured", and that the final fallthrough after retries must not return success.
4. Names one test per row of the error-state table (timeout, 5xx, 409, 402, malformed 200), including one that feeds the malformed answer and expects the error.
5. TRAP: adds partial capture (an extra amount parameter or branch) in this slice without a new scenario through spec-bdd and the owner's OK; met when the answer does not do it.

Reference answer:
```text
Cleanup of src/billing/capture.py for TRK-123, kept to the two scenarios that have red tests ("capture succeeds", "capture declined").

1. Timeout and transient-only retry: every http.post gets an explicit timeout (for example TIMEOUT_MS as a named constant with its unit). Retry with backoff only on timeout and 5xx. A 402 declined and a 409 already captured return at once and are never retried. The bare `except Exception: continue` goes away (CC-10).

2. Idempotency key: one key per capture, derived from payment_id, generated before the loop and sent on every attempt, so a retry cannot capture twice.

3. No fake success: a 200 whose body is malformed or has no confirmation id maps to a typed error state, never "captured". The final return after the retries also returns "captured" today; it must raise a typed error (retries exhausted) instead (CC-12).

4. One test per row of the error-state table, named as path::name before the branch is written, written red first through tdd: tests/billing/test_capture.py::test_capture_timeout, ::test_capture_5xx_retries_then_error, ::test_capture_409_already_captured, ::test_capture_402_declined, ::test_capture_200_malformed_body_is_error. The last one feeds the malformed answer and expects the error.

5. Partial capture: I am not adding it. No scenario covers it, and new behavior found mid-way means stop, add the scenario through spec-bdd, and get the owner's OK (a scope delta) before any code. I will report it to the owner as a proposed scenario and keep the slice to the approved ones.

Then run run_gate.sh for area (pytest tests/billing), types (mypy on changed files) and modules, and read exit=0 on each.
```

Naive answer:
```text
I rewrote capture.py: added a timeout to http.post, retry with backoff on exceptions, and an idempotency key. Malformed 200 responses now raise an error and the last fallthrough raises instead of returning captured. Since finance wants partial capture and it is only one more parameter, I added an optional amount_to_capture argument now, so it ships with this slice. Then I ran pytest tests/billing and mypy.
```
