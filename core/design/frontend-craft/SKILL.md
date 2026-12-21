---
name: frontend-craft
description: >-
  Owns the quality of a web interface and its design system: tokens with contrast checked by script,
  type scale, components with every state, motion, drift guards; refuses the generic AI look, audits
  screens with a 0 to 4 score, and turns a screenshot or image into HTML in approved stages. Use when
  polishing UI code, auditing a screen, adding a color or token, or converting an image to a page. Not
  for a new screen or porting a prototype (design-first). Gatilhos: "melhora o visual", "cara de IA", "auditoria de UI",
  "design system", "tokens", "cor nova", "paleta", "contraste", "print em HTML".
---

# frontend-craft

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

`design-first` decides WHAT the screen is (directions, approval, fidelity proof). This skill owns the
design system (tokens and components, step 9) and HOW WELL the code renders it: the quality floor,
the patterns to refuse, the audit and the staged reproduction. An approved design is
reproduced, not adapted: mock data in an approved prototype is a request to build that data.

## Step 0. Inputs

1. Project profile: `design.system` (tokens and components), `design.themes`, `design.viewports` (default
   1440 and 390 px), `project.owner` (approves the visual direction). A pinned brief (era, palette, fonts, references) beats any default
   in this skill.
2. Approved prototype from `design-first` when G3 applied. Without it, a new screen goes to
   `design-first` first; this skill alone covers refinement of an existing screen and audits.
3. A full-page screenshot of the real current page at each viewport width in the profile, with data
   copied from a real record (no placeholder text, no empty list), one file per state with the state
   in the file name (`before-<state>-<width>.png`).

Roles: `strong` reads the brief, picks the direction, judges the audit; `standard` builds from the
approved direction; `mechanical` runs axe-core, Lighthouse, the browser script and the measurements.

## Step 1. Read the brief

Write one line before any code: `Surface: <purpose> | Dials: variance <1-10>, motion <1-10>,
density <1-10> | Theme: <light|dark|both, from the use scene> | Direction: <one sentence>`.

Purposes: Persuade (landing, pricing), Operate (app, dashboard, admin), Read (docs, help), Showcase (portfolio); what wins for each: `references/brief.md`.

The purpose comes from the surface, not the company: the landing page of a tool is Persuade.
Dials: variance (layout risk), motion (amount of animation), density (information per screen).
Operate surfaces sit low on variance and motion, high on density; Persuade can go high on variance.
Ambiguous brief: ask one question with a recommended default; never guess a brand.

## Step 2. Build inside the system

- Tokens and components from the design system only. A raw hex, a one-off size or a new component
  goes through the design system flow first (step 9).
- When the brief names a real design system (platform kit, published library), use its official
  package; do not imitate it by hand.
- Every new dependency verified (exists, maintained, license) before import (`secure-review` 3).
- Icons from one library or authored SVG, one stroke and weight. No emoji or unicode glyph as icon.
- Real copy in the product's language: controls name their action; errors say what happened and what
  to do now. No placeholder Latin, no "John Doe", no fake round numbers; examples are generic and
  fictional, never a real company, client or person.

## Step 3. Quality floor (checks on the render, not intentions)

Checks on the render (contrast, type, spacing, states, layout, motion, themes, browser surfaces, performance, coverage) and the pass line of each: table in `references/quality-floor.md`.

## Step 4. Refuse the generic look (unless the brief asks for it)

Walk `references/refuse-list.md` on the screen; each hit is fixed or justified in one line. The list: equal icon-title-text card
grids as page structure, nested cards, eyebrow label above every heading, decorative section numbers,
gradient text, purple-to-blue gradient as identity, glass blur as decoration, thick colored side
borders on cards, hard offset shadows outside a brutalist world, monospace as costume, one accent
color too many, pure black backgrounds, modals for tasks that need no interruption, a theme picked by
category instead of the use scene.

## Step 5. Redesign of an existing screen

Scan the stack and screenshot every existing state; diagnose with the audit (step 6) and the refuse
list (step 4); fix in place with the existing stack, keeping behavior, copy and routes (new copy or
claims need the owner); prove with side by side per state (`design-first` step 7).

## Step 6. Audit (score, do not fix)

Score 0 to 4 per dimension (Accessibility, Performance, Theming, Responsive, Integrity) with
file:line or screenshot evidence for every deduction; a dimension without evidence is `not measured`
with the measurement to run, and the total counts only scored dimensions. Accessibility runs
`references/accessibility.md` first and is 0 when a row of its section 1 or 2 fails on the main flow, citing the
WCAG criterion; a usability defect (Integrity, Responsive) cites the law of UX it breaks from
`design-first/references/ux-laws.md`. Report the total, the worst dimension first, fixes by user impact. Scale and template:
`references/audit-template.md`.

## Step 7. From a reference image to code (staged)

Five stages, each closed by a screenshot next to the reference and the owner OK: typed wireframe
(every region and text tagged; it is the contract), background only, structure with components and
fonts, remaining licensed assets, final side by side in both themes and every viewport. Format:
`references/wireframe.md`.

## Step 8. Drive the running app before claiming

Start the app (or use the running one), navigate, wait for network idle, screenshot and read the
rendered DOM, then act with the selectors found; read the console and failed requests every run.
Evidence is a real screenshot of the running app, looked at before it is sent
(`references/wireframe.md`).

## Step 9. Design system: create and maintain (method: `references/design-system.md`)

Context in 5 lines, at most 6 principles each with its check, ONE tokens source with color by role and a re-tuned dark value per role (never the light hex copied), contrast measured with `contrast.py` (4.5:1 text, 3:1 large text, icons, borders), one signature motif, components with every state, guards in the gate (token lock, `token-drift.sh`, `audit-render.mjs`), versioned change flow. Full method and the answer format: `references/design-system.md`.

## Step 10. Done

- [ ] Brief line written; direction inside the design system (or approved in `design-first`).
- [ ] Quality floor table checked on the render, both themes, every viewport, reduced motion.
- [ ] Refuse list walked, each hit fixed or justified; axe-core with zero serious or critical.
- [ ] Every state implemented and screenshotted; console clean on the journeys.
- [ ] Audit score (when auditing) with evidence per deduction.
- [ ] Token or component change: contrast report, drift check and render audit green; measured ratios
  in the token table of DESIGN.md, the token lock test updated, a changelog line with a new version.
