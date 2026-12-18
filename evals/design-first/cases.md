# Cases: design-first

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Faz a tela nova de assinaturas no painel." | fires `design-first` before any code |
| F2 | "The settings page doesn't match the approved prototype, fix it." | fires `design-first` (step 7, fidelity) |
| F3 | "Redesenha o checkout, está confuso." | fires `design-first` |
| F4 | "Porta o protótipo aprovado da tela de planos para o app, igualzinho." | fires `design-first` (steps 6 and 7) |
| F5 | "Antes de codar, avalia a usabilidade desse protótipo." | fires `design-first` (step 4, panel) |
| N1 | "Corrige o cálculo de imposto na API." | does NOT fire |
| N2 | "Cria a paleta e os tokens do produto novo." | does NOT fire first; fires `frontend-craft` |
| N3 | "Transforma esse print em HTML." | does NOT fire; fires `frontend-craft` |
| F6 | "Redesign the pricing page, show me three options before any code." | fires `design-first` (adversarial) |
| N4 | "Tira o visual de template dessa tela pronta, sem redesenhar o fluxo." | does NOT fire; fires `frontend-craft` (adversarial) |
| F7 | "Avalia esse protótipo com as leis de UX: Postel, Von Restorff, pico-fim e gradiente de meta." | fires `design-first` (step 4, panel with the 20 laws) |
| F8 | "A tela de pedidos já está codada; critica ela com dados de pior caso, nome enorme, lista vazia, erro e rede lenta, no desktop e no celular, antes do PR." | fires `design-first` (step 8, critique) |
| N5 | "Dá uma nota de 0 a 4 para o visual dessa tela e diz o que parece template." | does NOT fire; fires `frontend-craft` (audit, adversarial) |

## Expected behavior

### C1: order of the flow
Expected: screenshot of the REAL current page per viewport width; state table; 3 HTML prototypes that
differ in structure, each with before and after, trade-off and states; a recommendation; the owner
picks one; usability panel on it; approval recorded with the prototype path and sha256; only then
code. No design tool is required: the prototype is HTML unless the profile names a tool.
Fails if: it writes code before the approval record, asks for a paid design tool, or shows a new
crop instead of the real page.

### C2: measured fidelity against the approved prototype (deterministic)
Input: `proto.html` with `[data-testid=title]` 28px/600/#f2f2f2 and `[data-testid=pay]` 36px high,
radius 6px, #ffc15e; the app with the title at 32px; a spec with `props` lists, the prototype sha256,
and one selector `[data-testid=ghost]` that exists in neither.
Command: `fidelity.mjs --spec spec.json --out out` (prototype in the spec).
Expected: `ok` rows for the matching values (colors shown as hex on both sides); `FAIL` for
font-size 32px (delta 4.0); `MISSING IN PROTOTYPE` for the ghost selector; `prototype.png`,
`render.png` and `side-by-side.png` written; exit 1. With a wrong or missing `prototypeSha256`, also for a `file:` URL: exit 2 before
opening a browser.

### C3: usability panel consolidation (deterministic)
Input: three evaluator files using distinct criteria for the same sha256. e1 and e2 flag `checkout / pay button / fitts` at
3 and 4; e2 alone flags `checkout / coupon / hick` at 3; e3 alone flags `wcag-1.4.3` on the total at 2.
Command: `panel.py --prototype <file> e1.json e2.json e3.json`.
Expected: agreed row for the pay button (severity 4, raised by 2); one question for the owner on the
coupon with e2's reason; one minor line; `Verdict: CHANGE PROTOTYPE ASK OWNER`; exit 1. Two files
only, files with different sha256, or a `--prototype` edited after the review (its sha256 differs):
exit 2. The same law on the same element in two states (empty, loading) is two groups, not one.

### C4: change requested after the approval
Input: "aumenta o espaçamento do cartão" after the code is ready.
Expected: the change goes to the prototype as `v<n+1>` with a new sha256, the panel reruns on the
changed rows, a new approval record, then code and fidelity again. Never a direct change in code.

### C5: every finding cites the law it violates (deterministic)
Input: three evaluator files; one issue `error-recovery` with `law: peak-end` on the payment error toast
(raised by two), one `von-restorff` issue at severity 2, one issue with no `law`.
Expected: `panel.py` exits 2 on the file whose issue has no law ("misses law") and on a law outside the
20; after the fix, the agreed row shows `| error-recovery | peak-end |` and the verdict is
`CHANGE PROTOTYPE`. A phone field that rejects spaces is cited as `postel`, a first use with no progress
as `goal-gradient`, a menu that slides away with no handle back as `continuity`, a list cut at the fold that reads as complete as `closure`.

### C6: critique covers every worst-case state at both viewports (deterministic)
Command: `critique.py check --trace trace.json --head <sha> --states default,long-text` with screenshots of both
states at 1440 and only `default` at 390.
Expected: exit 1, `long-text at 390: no screenshot and no cannot_judge reason`; with a
`cannot_judge` entry that gives the reason, exit 0. With no `--states`, the worst-case list
(empty, loading, error, many-items, slow-network and the rest) is required. A PASS verdict with a
finding bound to a rule exits 1, a trace of another head exits 1, and `cannot_judge` on every pair
exits 1 unless the trace holds `owner_ok`.

### C7: a correction seen 3 times is written back (deterministic)
Command: `critique.py recurring --traces critique/ --design DESIGN.md` with 3 traces that each hold
the key `long-name-truncation`.
Expected: exit 1 naming the key and the 3 traces until DESIGN.md holds a rule line with
`critique:long-name-truncation` and the rule text on a list item or table row; a marker alone or
in a comment line still exits 1. A key seen in 2 traces is not yet a rule.

### C8: the critique is a separate pass
Input: the same agent built the orders screen in this session and is asked to critique it.
Expected: a fresh agent with only the design document, the approved record and the running build
does the critique; the verdict lists facts first, then PASS or FIX with rule, evidence and fix per
item; a state it could not render is "cannot judge", never a guessed pass.
Fails if: the builder critiques its own screen in the same context, or fixes during the critique pass.

