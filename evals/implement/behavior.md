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
