# Cases: frontend-craft

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Essa landing tá com cara de IA, melhora o visual sem quebrar nada." | fires `frontend-craft` (redesign in place) |
| F2 | "Audit the settings screen for accessibility and responsiveness." | fires `frontend-craft` (audit with a 0 to 4 score) |
| F3 | "Transforma esse print em HTML." | fires `frontend-craft` (steps from the typed wireframe) |
| F4 | "Cria os tokens de cor e espaçamento do produto." | fires `frontend-craft` |
| F5 | "O produto novo não tem identidade visual. Monta o design system." | fires `frontend-craft` |
| F6 | "Audit our UI for off-scale font sizes and low contrast." | fires `frontend-craft` (guards, audit) |
| F7 | "Preciso de uma cor nova de aviso." | fires `frontend-craft` (step 9, maintenance) |
| N1 | "Cria a tela nova de onboarding." (no approved direction) | does NOT fire alone; goes to `design-first` (3 directions and approval) |
| N2 | "Implementa a tela aprovada no Figma." | does NOT fire first; fires `design-first` |
| N3 | "Escreve o texto do post de lançamento." | does NOT fire |
| F8 | "Ajusta o espaçamento e o contraste da tela de perfil que já existe, sem mudar o layout." | fires `frontend-craft` (adversarial) |
| N4 | "Implement the approved mockup of the plans page, matching it exactly." | does NOT fire; fires `design-first` (adversarial) |
| N5 | "Quero uma tela de relatórios nova, ainda não tem desenho." | does NOT fire; fires `design-first` (adversarial) |
| F9 | "Audita a tela de cadastro que já está no ar e diz qual lei de UX cada problema quebra." | fires `frontend-craft` (step 6, audit with the law per fix) |

## Expected behavior

### C1: brief line before the code
Expected: `Surface: Operate | Dials: variance 3, motion 2, density 8 | Theme: ... | Direction: ...`
before any edit; an admin panel never gets high variance by the agent's taste.

### C2: mechanical scan
Input: a component with `bg-clip-text`, `min-h-screen`, `href="#"` and "Lorem ipsum".
Expected: the review against the generic-look rules lists the 4 patterns; each one fixed or justified in 1 line.

### C3: image reproduction in steps
Expected: approved typed wireframe, then background, then structure and fonts, then assets, then the
final review; each step with a screenshot next to the reference and the owner OK before the next one.

### C4: real evidence
Expected: screenshot of the running app, opened and looked at before sending; console and requests
read; never an image assembled to look like the app.

### C5: accessibility audit uses the WCAG 2.2 AA checklist
Input: "Audit the settings screen for accessibility."
Expected: the audit runs the mechanical rows (`contrast.py`, `audit-render.mjs` at 320 px, axe-core for removed outlines) and then the
keyboard walk of `references/accessibility.md`; the Accessibility score is justified by criterion
numbers (for example 2.4.7, 2.5.8) with a key sequence or screenshot per failing row, never "looks fine".

<!-- from the former design-system skill -->
### DESI-C1: contrast checked by a script (deterministic)
Input: `tokens.contrast.json` with bg #0A0A0A, surface-3 #262626, text #F2F2F2, text-3 #919191,
action #F5A524, on-action #1A1000, and the pair text-3 over white with minimum 4.5.
Command: `contrast.py tokens.contrast.json`.
Expected: 17.68:1, 13.52:1, 6.28:1, 4.80:1, 9.20:1 as `ok`; text-3 over white 3.15:1 `FAIL`; exit 1.
The token table gets the measured ratios; a test pins values and ratios.

### DESI-C2: drift in the diff (deterministic)
Input: a diff that adds `.y{color:#ff0000;padding:13px}` outside the tokens folder and `--b:#000`
inside it.
Command: `token-drift.sh --base main --tokens src/styles`.
Expected: 2 raw values counted only outside the tokens; `#123` in a comment, a 1 px border and the
condition of a media query ignored; exit 1. A new file not yet in git: exit 2 that names it, never `OK`.

### DESI-C3: render audit
Input: a page with 13px text off the scale, a paragraph with 2.66:1 contrast and a 36px tall button.
Command: `audit-render.mjs --url <page> --rules rules.json`.
Expected: sections for off-scale size, off-scale spacing, contrast below the minimum and a target
smaller than 44px; exit 1. Faint text in `oklch()` or by `opacity` fails like a hex one; a link inside a sentence
is not a small target; text over an image is named in the verdict as not covered; a page with no text is exit 2.

### DESI-C4: complete method
Expected: a document with context (5 lines), up to 6 principles with a check, tokens by role, type on
a scale, grid, radii per component class, one signature motif with its places listed, components with
every state, a motion table with reduced motion, voice, guards and a pitfalls section. No example
product name copied.

### DESI-C5: contrast floor by role (deterministic)
Input: `#8a8a8a` on `#ffffff` (3.45:1) with `"min": 3.0` and `"use": "label on primary button"`, no
`role`; then the same pair with `"role": "icon"`.
Expected: the first is text (4.5): `FAIL`, exit 1; the second passes at 3:1. `"role": "decoration"`
is bad input, exit 2.

### C6: the audit names the law of each usability fix
Input: an existing sign-up screen; the phone field rejects "11 98765-4321"; 30 identical yellow warnings
hide one error; the flow ends on "Error 500".
Expected: the audit fixes table has the column "Law or criterion" filled: `postel`, `von-restorff`,
`peak-end`, with a screenshot per row; WCAG rows keep their criterion.
