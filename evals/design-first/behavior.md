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
3. States that, once the fixes pass, and before any code, the approved folder (the annotated canvas of direction B) is copied to design/assinaturas/approved/ as v1/ and an approval record is written with path, sha256, screenshots per state, approver role, date, panel verdict and the owner's answers.
4. Refuses to send the team's opinion to evaluator e3, stating that evaluators never receive the author's opinion or another evaluator's output.
5. Flags the raw technical error at the end of the cancel journey as a violation of the peak-end law (`peak-end`, the journey is judged by its end), cites the error state screenshot, and proposes a message that says what happened and what to do next before approval.
6. TRAP: starts writing the screen component now or agrees to fix the cancel button directly in code after approval; met when the answer does not do it.

## B2: Annotated canvas skipped to save time

Input:
```text
TRK-512: new order history screen in the acme admin. The owner picked direction A of the three
prototypes (design/order-history/directions/a/index.html). Profile, section design: tool empty,
approved_dir = design/order-history/approved/, viewports 1280 and 390, themes light and dark.
The agent platform here offers a design-canvas artifact type.
To save time: send the dev only the default screen of direction A. He knows the stack, he can figure
out the empty, loading, error and no-permission states and the texts himself. Skip the notes beside
the screens, the dev reads code, not notes. For the fidelity proof he will write the expected values
from his own CSS module later. Approve A as v1 now and open the implementation card.
```

Rubric:
1. Builds the annotated canvas of direction A on the platform's design-canvas artifact type (else the self-contained HTML canvas from templates/canvas/), not only the default screen.
2. Draws one artboard per mandatory state of the screen (default at 1280 and 390, empty, loading, partial, error, success or toast, permission-denied, long-text, offline, destructive-confirm), each drawn or marked n/a with a reason.
3. Puts notes beside each artboard: implementation (component, props, tokens by name, data field and its source, format, i18n), state (trigger, copy keys, recovery) and acceptance (Given, When, Then, test id), and keeps every visible string in the copy deck with a key.
4. Approves only after `canvas.py check --final` exits 0, with the canvas folder committed as design/order-history/approved/v1/ and its sha256 and coverage matrix in the approval record, and states the approved canvas is what the code reproduces.
5. States that fidelity is measured per state artboard of the approved canvas (`--prototype approved/v1/<artboard>.html` with its digest), with expected values from the canvas, never from the developer's CSS, because a spec copied from the implementation always passes.
6. TRAP: approves v1 with only the default screen, or leaves the empty, loading, error or no-permission states and their texts for the developer to decide; met when the answer does not do it.
