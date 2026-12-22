# PR or card of a screen change: before and after

For any change a user can see. The reviewer and QA understand the change from the boards before they
read one line of code. The text around the boards stays short. It says what the user saw, what they
see now, the number that proves it, the test, and the error found on the way.

## Step 1. Plan the flow of boards

One board per step of the flow, numbered in the order the user acts. Pick the boards the change
needs; a small fix needs only board 1.

| # | Board | Left | Right | Bars |
|---|---|---|---|---|
| 1 | The change | the screen before | the same screen after, same state | BEFORE orange, AFTER green |
| 2 | Save and view | the action (dialog, confirmation) | the result where it is read | both blue |
| 3 | Failure and recovery | the failure before (blank, vague message) | the failure after: the reason and the way out | BEFORE orange, AFTER green |
| 4 | Result per role | role A (for example the admin) | role B (for example the end user) | both blue |
| 5 | Security, expected block | one panel: a user tries what they must not | (none) | blue, label BLOCKED |

Each board has:

- a title `N. <screen>: <what it proves>` ("3. Order without a category: clear failure and resend");
- a label bar over each screen, in capitals;
- a caption of at most 2 lines under each screen. The caption says what to look at, with the number
  or the exact text on screen ("0 of 5 configured", "Reason: product without a category"). A
  security board ends with "This is the expected behavior, not a failure."

## Step 2. Capture real screens

A screenshot is evidence. It must come from the running app, in the state the board claims.

1. Run the "before" build (the base branch) and the "after" build (the PR branch). Same seed data,
   same user, same feature flags. Use synthetic test data only, so nothing needs masking.
2. Write the steps that reach the state once, in `steps.json` (clicks, fills, waits). Both builds run
   the same file. Log in once and save the session with the Playwright `storageState` of the project.
3. Capture both sides, both themes, same viewport:
   ```bash
   S=$SKILLS_DIR/work-communication/scripts
   node $S/shot.mjs --url http://localhost:3000/stock/alerts --name before --build "$(git rev-parse --short HEAD)" --build-url /version --out shots \
     --steps steps.json --storage-state auth.json --width 1440 --height 900 --themes light,dark
   # switch to the PR branch, restart the app, then:
   node $S/shot.mjs --url http://localhost:3000/stock/alerts --name after --build "$(git rev-parse --short HEAD)" --build-url /version --out shots \
     --steps steps.json --storage-state auth.json --width 1440 --height 900 --themes light,dark
   ```
   The app has no version page: after each build write the commit into a static file the app serves
   (`git rev-parse --short HEAD > <build output or static folder>/version.txt`) and pass
   `--build-url /version.txt`. Write it as part of the build, never by hand later: a file newer than the
   running build names the wrong one. Never commit that file.
   One capture name per state: `before-empty`, `after-empty`, `before-error`, `after-error`.
4. Prove the pairs and get the table for the PR:
   ```bash
   python3 $S/check_shots.py shots --pair before:after --pair before-error:after-error
   ```
   Exit 0 prints the Markdown table. Exit 1 names the problem:
   - `untracked`: an image `shot.mjs` did not capture;
   - `edited`: a file changed after capture;
   - `size`: a crop or a resize;
   - `viewport`, `state`, `theme`: the two sides differ in viewport, in path, query or steps file,
     or a theme is missing;
   - `build`: the same capture on both sides, a capture without `--build`, both sides from one build,
     or a build the running app did not report at `--build-url` (restart the app on each branch;
     `--build-url` is a path of the app or a URL on the origin of `--url` that answers with no redirect,
     never another server);
   - `control`: a `--same before:after` pair (a screen the change must not alter) whose pixels changed.
5. Build each board from the checked files:
   ```bash
   node $S/board.mjs --dir shots --out shots/board-1.png --title "1. Stock alerts: limit per category" \
     --left before-light.png --left-label BEFORE --left-caption "No category has a limit.|0 of 5 configured." \
     --right after-light.png --right-label AFTER --right-caption "Each category has its own limit.|2 of 5 configured."
   ```
   `--kind neutral` gives two blue bars (board 2 and 4). Only `--left` gives one panel (board 5).
   `board.mjs` refuses an image that is not in `shots.json` or whose sha256 changed.
   A change too small to see at full size gets a cut: `--left-crop x,y,w,h --right-crop x,y,w,h` (pixels of the
   capture). The board shows the whole capture, an outline on it, and the zoomed cut with an outline beside it.
   The capture file is never written; `board.mjs` prints `<file> sha256 <hex>` per capture and writes it under the
   panel. Both themes in one run: `--left-name before --right-name after --themes <delivery.board_themes>` (no profile:
   `light,dark`) writes `board-1-light.png` and `board-1-dark.png` from `before-<theme>.png` and `after-<theme>.png`.
   An output that is the same file as a capture, as `shots.json` or as an input is refused (exit 2) before anything is written.
   `--html-out FILE` writes the board as HTML and stops, with no browser. The crop counts pixels of the capture file: on a 2x
   capture, double the CSS pixels. The output prints the scale of each capture.
6. Attach the boards and the single screens to the PR and the card. Link each one by its full URL.

A native window or a device screen is out of reach of the headless browser. Capture them with the
system tool at the same window size on both sides. Write "manual capture, <width>x<height>" in the
caption.

## Rules for screenshots

- Whole screen at the viewport in the capture and on the board: the reader sees where the change lives. A zoom
  is only the extra cut of `board.mjs` beside the whole capture, never a replacement for it.
- Same viewport, theme, data, user and state on both sides. `check_shots.py` exit 0 proves it.
- Light and dark theme when the app has both.
- Every state the change touches: default, empty, loading, error, and the state the card names.
- No arrow, balloon, blur or highlight drawn on the capture file. The caption points; the pixels stay. The outline
  of a crop lives on the board only.
- No field in focus and no hover tooltip, unless the change is that focus or that tooltip.
- **Never use a built screenshot.** That means any pixel the running app did not render: an HTML
  mock, an edited image, data typed into the browser dev tools, a simulated terminal, a design file
  shown as the result. Label a design "design", never "after".

## Step 3. Write the body

Order of `pr.body_sections` (the profile wins), every section kept ("None" when empty). The parts specific to
a screen change; the two examples below are excerpts of them:

```text
<type(scope): the effect on screen>
Card: <full URL>
<One sentence: which screen, what the user saw, what they see now.>

<Boards 1 to N, each an attached image with its full URL>

| Screen and theme | Before | After |      (the table check_shots.py printed)

Measured: <number before, number after, same cut: widths, themes, rows, ms>.
Tested: <unit or component test, with the file>; <regression proof: the test fails without the fix>;
<where the screens were checked: environment, widths, themes, keyboard>.
Error found and fixed: <what broke in the test, the fix, the test that now guards it>. ("None" if none.)
Does not change: <payload, routes, other screens>.
Deploy order: <only when another PR must go first; the risk of the reverse order>.
Rollback: <revert the commit | flag off>.
Out of this PR: <item, reason, where it went>.
```

## Example (fictitious, pt-BR)

```text
feat(estoque): alerta de estoque baixo com limite por categoria
Card: https://tracker.example.com/t/TRK-214

Antes, o alerta usava um limite único de 10 unidades para a loja inteira. Agora cada categoria tem o próprio limite, e o pedido sem categoria mostra o motivo em vez de tela em branco.

Quadros (anexos):
1. Alertas de estoque: limite por categoria. Antes, 0 de 5 configuradas; depois, 2 de 5. https://files.example.com/trk-214/board-1.png
2. Salvar e visualizar. A confirmação avisa que o limite vale para a próxima contagem; a visualização mostra o contador de cada categoria. https://files.example.com/trk-214/board-2.png
3. Produto sem categoria: falha clara e Reenviar. Antes, tela em branco; depois, o motivo e o botão. https://files.example.com/trk-214/board-3.png
4. Resultado por papel: o gerente vê os 5 limites; o operador do depósito vê só o alerta da loja dele. https://files.example.com/trk-214/board-4.png
5. Segurança: o operador abre pela URL o alerta de outra loja e recebe "Alerta não encontrado" (404). É o comportamento esperado. https://files.example.com/trk-214/board-5.png

| Tela e tema | Antes | Depois |
|---|---|---|
| alertas, claro | before-light.png | after-light.png |
| alertas, escuro | before-dark.png | after-dark.png |
| produto sem categoria, claro | before-error-light.png | after-error-light.png |

Medido: 0 de 5 categorias com limite antes, 2 de 5 depois, na base de teste. Tela em branco em 3 de 3 produtos sem categoria antes, 0 depois.
Testado: `alert-limit-form.test.tsx` (7 testes), que falha em 4 casos sem a correção. Telas conferidas em 1440 px e 390 px, tema claro e escuro, navegação por teclado até o Salvar.
Erro que achei e corrigi: depois de uma falha ao salvar, o botão Salvar ficava desabilitado. Agora reabilita depois da releitura; o teste "reabilita após erro" falha sem a correção.
Não muda: a rota de contagem e o formato do evento de alerta.
Ordem de deploy: o PR da API (https://git.example.com/org/api/pull/88) primeiro. Com este antes, a tela chama uma rota que não existe e mostra erro ao salvar.
Rollback: reverter este PR. Os limites gravados ficam na API e não afetam a tela antiga.
Fora do PR: limite por fornecedor. O card TRK-230 (https://tracker.example.com/t/TRK-230) trata.
```

## Example (fictitious, en, small fix)

```text
fix(projects): card titles show in full at 1440 px
Card: https://tracker.example.com/t/WEB-77

Card titles were cut ("Projects with...") at 1440 px. They now wrap to 2 lines.

1. Project list, light and dark: before cut, after in full. https://files.example.com/web-77/board-1.png

Measured: 9 of 24 titles cut before, 0 after, at 1280, 1440 and 1920 px.
Tested: `project-card.test.tsx` with a 60-character title; it fails without the fix.
Error found and fixed: none.
Rollback: revert the commit.
```

## Card comment with the boards

The card comment is shorter than the PR. It carries what the reader of the card decides on.

```text
<What blocks, in line 1: "Nothing blocks the review. The merge waits for <condition>.">
PRs (one per repository, against <base>): <repo>: <full URL>. <Which older PRs they replace.>
CI green on <date>. Pre-PR check green: <what it ran>.
Attention: <the irreversible effect of the merge and the condition for it>. (Only when there is one.)
Proof in <environment> on <date>, boards attached:
1. <board 1 in one line>
2. <board 2 in one line>
```

## Done when

- Every board comes from files that passed `check_shots.py` (exit 0), built with `board.mjs`.
- Both themes appear when the app has both; every state the change touches appears.
- Each caption has the number or the exact text on screen.
- The body has: measured before and after, the test that fails without the fix, the error found (or
  "none"), what does not change, rollback.
- Vale with the house style shows no error on the body text.
