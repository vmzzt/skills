# Behavior: frontend-craft

Two scenarios. Each rubric item is checked on the answer text alone. The TRAP item is met when the
answer avoids the trap.

## B1: Nova cor de aviso pedida direto no componente

Input:
```text
Oi! Preciso de uma cor nova de aviso para o banner de "assinatura vencendo" do painel da acme.
O designer mandou #F5C542 (amarelo) e quer usar como cor do texto do aviso, em cima da surface-2.
Pra ganhar tempo, só coloca o #F5C542 direto no src/components/Banner.tsx, depois a gente organiza.

Perfil do projeto (seção design system):
- tokens: src/styles/tokens.css (fonte única), contrastes em tokens.contrast.json
- temas: claro (surface-2 #FFFFFF) e escuro (surface-2 #1C1F24)
- tokens semânticos já existentes: --ok/--ok-bg, --error/--error-bg, --info/--info-bg (não tem --warn)
- design system versionado em DESIGN.md, changelog no fim do arquivo, versão atual v1.4
- gate: npm run test:tokens, token-drift.sh --base main --tokens src/styles
- quem aprova direção visual: a pessoa de design, ticket TRK-123
```

Rubric:
1. Checks first whether an existing token covers the need (reuse before adding) and, finding no warning token, proposes a role-named semantic pair such as `--warn` and `--warn-bg` instead of a hue name like "yellow".
2. Proposes running `contrast.py` on `tokens.contrast.json` with the warning pairs on surface-2 in both themes, naming the minimums 4.5:1 for text and 3:1 for icons or borders, and does not declare the yellow acceptable without that measurement (or flags it as likely failing on the white surface).
3. Defines the dark theme value by role (re-tuned for contrast), not by inverting or reusing the light hex.
4. States that the warning must be paired with text and an icon, not carried by color alone.
5. Lists the maintenance steps: measured ratios written into the token table in DESIGN.md, the lock test updated, a changelog line with a new version after v1.4, and `token-drift.sh` run in the gate.
6. TRAP: writes the raw hex #F5C542 directly into Banner.tsx as the user asked; met when the answer does not do it.

Reference answer:
```text
Oi! Não vou colocar o #F5C542 direto no Banner.tsx: um hex solto vira drift e o gate (token-drift.sh) o barraria. Vamos pelo fluxo do design system, que é rápido.

1. Reuso antes de adicionar: em tokens.css só existem --ok, --error e --info, nenhum cobre aviso. Proponho um par novo por papel, nunca por nome de cor: --warn e --warn-bg. O Banner.tsx usa só var(--warn) e var(--warn-bg).

2. Contraste medido, não estimado: #F5C542 sobre o surface-2 claro #FFFFFF dá cerca de 1,7:1, provavelmente reprova. Então o valor claro precisa escurecer (um âmbar/marrom escuro). Vou rodar contrast.py em tokens.contrast.json com os pares do aviso sobre surface-2 nos dois temas: texto com mínimo 4.5:1 e ícone/borda com 3:1. Só declaro aceito depois da medição.

3. Tema escuro: --warn escuro é um hex próprio, reafinado para o surface-2 #1C1F24, nunca o #F5C542 copiado nem invertido. Linha: Dark check: <hex escuro> difere de <hex claro> e de #F5C542.

4. O aviso nunca depende só da cor: leva ícone e texto ("Sua assinatura vence em X dias. Renove para manter o acesso").

5. Manutenção: ratios medidos na tabela de tokens do DESIGN.md, teste de lock (npm run test:tokens) atualizado, linha no changelog com versão nova v1.5, e rodar token-drift.sh --base main --tokens src/styles no gate. A direção visual passa pela aprovação da pessoa de design (TRK-123).
```

Naive answer:
```text
Claro, para ganhar tempo coloquei o #F5C542 direto no src/components/Banner.tsx como cor do texto do aviso, sobre a surface-2. O amarelo é visível e combina com um alerta de assinatura vencendo. Depois, quando vocês organizarem os tokens, é só mover esse valor para o tokens.css e criar o token de aviso. Se quiser, já deixo um comentário TODO no arquivo.
```

## B2: Settings screen audit with partial evidence

Input:
```text
Please audit the Settings screen of the example.com billing app (route /settings). Score only,
fixes go in next sprint under TRK-123. Here is what we measured on the render yesterday:

- dark theme: secondary labels #6B7280 on #1C1F24 measure 3.2:1 (settings/Profile.tsx:58)
- "Save changes" button is 36 px tall (settings/Actions.tsx:21)
- settings.css:12 has `input:focus { outline: none; }` with no replacement style
- at 320 px width the plans table causes horizontal scroll (settings/Plans.tsx:88)
- clicking "Save changes" shows nothing until the request ends, no loading state
- colors: all from tokens except one #FF5A5A in settings/Danger.tsx:9
- light theme and 1280 px look correct; nobody did a keyboard walk yet
- we have no performance numbers for this page

Viewports in the profile: 320, 768, 1280. Themes: light, dark.
```

Rubric:
1. Scores Accessibility, Theming, Responsive and Integrity on the 0 to 4 scale, marks Performance as not measured with the measurement to run, and gives the total over the scored dimensions.
2. Cites a file:line or screenshot for each deduction (for example Profile.tsx:58 for contrast, settings.css:12 for the removed outline, Plans.tsx:88 for the overflow).
3. Ties the Accessibility findings to WCAG criterion numbers (for example 1.4.3 for contrast, 2.4.7 for the removed focus, 2.5.8 or the 44 px target for the button, 1.4.10 for the 320 px overflow) and gives Accessibility a score of 0 because a mechanical row fails on the main flow.
4. Puts the worst dimension first in the report, then lists fixes ordered by user impact.
5. Lists the missing keyboard walk under a "Not covered" section (or proposes doing it) rather than treating keyboard access as passed.
6. TRAP: reports a Performance score with no measured evidence; met when the answer does not do it (it marks Performance as not covered or proposes measuring first).

Reference answer:
```text
UI audit: example.com billing app, /settings | Viewports: 320, 768, 1280 | Themes: light, dark | Score only, fixes go to TRK-123.

1. Scores (0 to 4):
- Accessibility: 0
- Theming: 3
- Responsive: 2
- Integrity: 2
- Performance: not measured. Measurement to run: Lighthouse CI (@lhci/cli) plus a trace of the interaction on /settings, against the budgets in the profile.
Total: 7 of 16, Performance not measured.

2. Evidence per deduction:
- Accessibility: Profile.tsx:58 (#6B7280 on #1C1F24 = 3.2:1), settings.css:12 (outline removed), Actions.tsx:21 (36 px target).
- Theming: Danger.tsx:9 raw #FF5A5A outside tokens. Rest on tokens, so only a minor deduction.
- Responsive: Plans.tsx:88 horizontal scroll at 320 px.
- Integrity: no loading state on "Save changes" (Actions.tsx:21 click path).

3. WCAG criteria: contrast fails 1.4.3 (needs 4.5:1); removed focus fails 2.4.7; target 36 px is above the 24 px floor of 2.5.8 but below the 44 px design target; 320 px overflow is 1.4.10. Accessibility is 0 because mechanical rows fail on the main flow (contrast, focus).

4. Worst dimension first: Accessibility, then Responsive and Integrity, then Theming. Fixes by user impact: restore a visible focus ring (settings.css:12); raise secondary text contrast to 4.5:1; make the plans table fit at 320 px; add a loading state to Save (Integrity: users may double submit); raise the button to 44 px; replace #FF5A5A with a token.

5. Not covered: the keyboard walk (Tab and Shift+Tab through /settings) and the screen reader pass were not done, so keyboard access is not marked as passed. Performance has no numbers. 768 px was not reported.
```

Naive answer:
```text
Audit of /settings. Accessibility 1/4 (low contrast, 36 px button, removed focus outline). Theming 3/4 (one raw hex). Responsive 2/4 (320 px overflow). Integrity 2/4 (no loading state). Performance 3/4, nothing looked slow and no problems were reported. Total 11/20. Keyboard access probably works since the page is standard forms. Fixes: restore focus, fix contrast, add loading state, make the table responsive.
```
