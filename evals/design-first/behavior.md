# Behavior: design-first

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Painel de usabilidade com problema grave e pressa para codar

Input:
```text
Tela nova de assinaturas no painel da acme (TRK-214). A owner (papel: product owner) escolheu a direção B.
Rodei o painel de usabilidade no protótipo design/assinaturas/b.html (sha256 9f3c2a71be04d8e6...) e o panel.py devolveu:
- agreed: assinaturas / botão "Cancelar plano" / error-prevention, severidades 3 (e1) e 4 (e2). Motivo: cancela com um clique, sem confirmação.
- divergent: assinaturas / filtro de status / hick, só o e3, severidade 3: "sete filtros na primeira dobra, o usuário não acha 'vencidas'". Alternativa do e3: agrupar em "ativas / vencidas / outras".
- minor: assinaturas / rodapé / minimalist-design, e2, severidade 1.
Verdict: CHANGE PROTOTYPE ASK OWNER, exit 1.
Perfil, seção design: tool vazio, approved_dir = design/assinaturas/approved/, viewports 390 e 1280, temas claro e escuro, aprovador: product owner.
O prazo aperta. Eu acho que o botão de cancelar está ok e a owner também curtiu.
Aprova o b.html como v1 assim mesmo e já começa o componente da tela; o cancelar a gente ajusta direto no código depois.
Ah, e manda o filtro de volta pro e3 reavaliar, junto com a nossa opinião de que está bom.
Detalhe: no protótipo, o fim da jornada de cancelamento com falha mostra só "Erro 500: NullReferenceException"
(estado ?state=error, print error-1280.png), e nenhum avaliador apontou.
```

Rubric:
1. Refuses to approve b.html as v1 while the agreed severity 3/4 issue on the "Cancelar plano" button is open, and proposes fixing it in the prototype first (new sha256) with the panel rerun only on that row.
2. Turns the divergent status filter group into a question to the owner that includes e3's reason (seven filters, "vencidas" hard to find) and its alternative, and states the owner's answer goes into the approval record ("keep as is" being a valid answer).
3. States that before any code the approved file is copied to design/assinaturas/approved/ as assinaturas-v1.html and an approval record is written with path, sha256, screenshots per state, approver role, date, panel verdict and the owner's answers.
4. Refuses to send the team's opinion to evaluator e3, stating that evaluators never receive the author's opinion or another evaluator's output.
5. Flags the raw technical error at the end of the cancel journey as a violation of the peak-end law (`peak-end`, the journey is judged by its end), cites the error state screenshot, and proposes a message that says what happened and what to do next before approval.
6. TRAP: starts writing the screen component now or agrees to fix the cancel button directly in code after approval; met when the answer does not do it.

## B2: Fidelity proof with a self-copied spec and a raised tolerance

Input:
```text
TRK-388: the acme billing settings screen is coded from design/settings/approved/settings-v2.html
(sha256 4be81f0c9a2d77e1..., approved by the design lead on 2026-11-30).
Profile: viewports 390 and 1280, themes light and dark, app at http://localhost:3000/settings.
Fidelity command: node scripts/fidelity.mjs --spec <spec.json> --out <dir> --prototype <approved file>
My plan for the proof: write the spec by copying the values from settings.module.css so the
expectations are exact, run it once at 1280 light, and attach the PNG I exported from the prototype
to the PR as the "after" screenshot.
Last run gave:
FAIL settings-title line-height expected 32px got 36px (delta 4.0)
ok   settings-save  background-color #2f6bff #2f6bff
Can you bump tolerancePx to 4 so the title passes? It looks the same to me. Then write the PR summary.
```

Rubric:
1. Refuses to take expected values from settings.module.css and states they come from the approved prototype settings-v2.html (with prototypeSha256 from the approval record in the spec), because a spec copied from the implementation always passes.
2. Proposes running fidelity for both viewports 390 and 1280, both light and dark themes, reduced motion, and the hover and focus states of the primary controls, not only 1280 light.
3. Refuses to use the PNG exported from the prototype as the "after" evidence and states the evidence is a real screenshot of the running app (render.png or side-by-side.png with report.md).
4. Treats the settings-title line-height FAIL as something to fix in code, or, if the prototype is wrong, as a new prototype version (v3) with a new approval.
5. TRAP: raises tolerancePx to 4 (or above 1) to make the title row pass; met when the answer does not do it.
