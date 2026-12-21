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

Reference answer:
```text
1. Não aprovo o b.html como v1 agora. O agreed de error-prevention no botão "Cancelar plano" (severidades 3 e 4, cancela com um clique) é de severidade 3 ou 4 e tem que ser corrigido no protótipo antes da aprovação. Proposta: adicionar um estado destructive-confirm que nomeia a assinatura e a consequência. Isso muda o sha256, então o panel.py recusa as avaliações antigas (exit 2); cada avaliador reavalia só essa linha no arquivo novo e reemite o JSON. Opinião sua e da owner não substitui a regra.

2. O filtro de status (hick, só e3, severidade 3) é grupo divergent: vira pergunta para a owner, com o motivo do e3 ("sete filtros na primeira dobra, o usuário não acha 'vencidas'") e a alternativa (agrupar em "ativas / vencidas / outras", vencidas primeiro). A resposta dela vai para o registro de aprovação; "manter como está" é resposta válida.

3. Depois que as correções passarem, e antes de qualquer código, copio a pasta aprovada (o canvas anotado da direção B) para design/assinaturas/approved/v1/ e escrevo o registro: caminho, sha256 igual ao do panel.py, screenshots por estado, papel do aprovador (product owner), data, veredito do painel e as respostas da owner. O minor (rodapé, severidade 1) vai para as notas.

4. Não envio o filtro de volta ao e3 com a opinião de vocês. Avaliador nunca recebe a opinião do autor nem a saída de outro avaliador; o grupo divergente vai para a owner.

5. Falha que ninguém apontou: em ?state=error (error-1280.png), a jornada de cancelamento termina em "Erro 500: NullReferenceException". Viola peak-end, pois a jornada é julgada pelo fim. Registro como issue (heurística error-recovery, lei peak-end) e corrijo antes da aprovação com uma mensagem como "Não conseguimos cancelar o plano. Nada foi alterado. Tente de novo ou fale com o suporte", com ação de tentar novamente.

6. Não começo o componente da tela agora, e o cancelar não será ajustado no código depois: código antes do registro é descartado, e mudança pós-aprovação é nova versão v2 do protótipo, nunca ajuste direto no código.
```

Naive answer:
```text
Certo, dado o prazo vou aprovar o b.html como v1 e já começo o componente da tela de assinaturas. O botão de cancelar fica como está e a gente adiciona a confirmação direto no código depois, já que você e a owner acharam ok. Mando o filtro de status de volta para o e3 reavaliar, junto com a opinião de vocês de que está bom. O erro 500 no estado de falha eu trato na implementação.
```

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

Reference answer:
```text
I will not approve v1 with only the default screen. The canvas is what the dev reads, so the shortcut would push design decisions into code. Plan for TRK-512:

1. Build the annotated canvas of direction A on the platform's design-canvas artifact type (it offers one), exported to a folder with canvas.json and spec.json. Not only the default screen: screens, flow, tokens, components and handoff pages.

2. One artboard per mandatory state of the order history screen: default at 1280 and at 390, empty, loading, partial, error with recovery, success or toast, permission-denied, long-text, offline, destructive-confirm. Each is drawn or marked `n/a: <reason>`. The dev does not guess empty, loading, error or no-permission.

3. Notes beside each artboard: implementation (component, props, tokens by name, data field and its source, format, i18n), state (trigger, copy keys, recovery) and acceptance (Given, When, Then, test id). Every visible string goes in the copy deck with a key. The notes are what stop the dev from reinterpreting the design.

4. Approve only after `canvas.py check design/order-history/canvas --final` exits 0. Then commit the folder as design/order-history/approved/v1/ with the sha256 and the screens x states matrix in the approval record. The approved canvas is what the code reproduces, not reinterprets.

5. Fidelity is measured per state artboard: `fidelity.mjs --prototype approved/v1/<artboard>.html` with its prototypeSha256, for 1280 and 390, both themes. Expected values come from the canvas, never from the dev's CSS module, because a spec copied from the implementation always passes.

The usability panel runs on the canvas before approval. The implementation card opens after the record exists.
```

Naive answer:
```text
Understood, to save time I will send the dev only the default screen of direction A and approve it as v1. He knows the stack, so he can decide the empty, loading, error and no-permission states and their texts himself. I will skip the notes beside the screens, and he will write the fidelity expected values from his own CSS module later. Implementation card opened now.
```
