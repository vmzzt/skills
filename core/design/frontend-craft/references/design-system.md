# Design system method

Method loaded on demand by `frontend-craft` (step 9).

A design system is a set of decisions that a test can check. Anything that cannot be checked is
taste, and taste drifts. This skill is the method; the product's own system lives in its profile (a
skill or a `DESIGN.md` in the product repo) and is the source for `design-first`.

## 0. Inputs

1. Project profile: `project.name`, `design.system` (tokens file), `design.tool`, `design.viewports`,
   `project.owner` (who approves). Surfaces (web, desktop, mobile): `stack.notes`, else ask once.
2. Existing UI: screenshots of every main screen, the current CSS/theme files, the design tool library.
3. For maintenance: the change that touches tokens or components.

Roles: `strong` decides principles, palette and components; `standard` writes token files, component
specs and tests; `mechanical` runs the audits and counts.

## 1. Context first (5 lines, written at the top of the system doc)

1. Who uses it, for how long, on which device, in which light (dark room, office, outdoors).
2. Mode: operate (the person is doing a task, density and speed matter) or browse (reading, persuasion).
3. The two feelings the product must convey at the same time (for example: control and warmth).
4. What the product must never look like (the generic template it could be mistaken for).
5. Surfaces and themes: which exist, which is the default.

## 2. Principles: at most 6, each one testable

Write each principle with the check that enforces it. Examples of the shape:

| Principle | Check |
|---|---|
| Every effect expresses a state | Motion table has a "state" column; an animation without a state is removed |
| Keyboard first | Every action has a shortcut or tab order; focus ring visible on every control |
| Safety is visible | Destructive and blocked states use color AND text AND icon; never color alone |
| One primary action per screen | Render audit counts primary buttons per screen |

A principle without a check is a slogan: rewrite it or drop it.

## 3. Tokens

All values live in ONE tokens source (variables in the design tool mirrored to a code file, or the
reverse). Components and screens use tokens only.

**Color**, by role, never by hue name:
- Neutral surfaces in steps (background, surface 1, 2, 3) with a defined use for each step; borders
  (decorative and strong).
- Text levels (primary, secondary, hint) measured on every surface step they appear on.
- Action color (primary, hover, selected background, text on action).
- Semantic colors (success, warning, error, info), each with its own background token.
- Special states of the domain (for example quarantine, locked, paid) with color plus text plus icon.
- Second theme derived by role, not by inverting hex values; the action color is re-tuned to keep
  contrast. Each role has its own hex per theme: a hex that appears in both theme columns, or an
  input hex copied into the dark column because it already passes there, is a reuse to fix.

**Contrast is checked, not estimated.** Write `tokens.contrast.json` (pairs, each with its `role`)
and run `contrast.py tokens.contrast.json`. The role sets the floor: `text` 4.5:1 (also the default when
`role` is missing), `large-text`, `icon`, `border`, `ui-component` and `focus-indicator` 3:1. A label on a
button, a link, a caption and a placeholder are `text`; the words of `use` never change the floor. Put the resulting ratios in the token table. The token file gets a test that locks
values and ratios, so a change to a color fails until the table is updated.

**Typography**: at most 2 families plus one mono (mono only for code, paths, hashes, numeric tables).
A scale with a fixed ratio and 5 to 7 sizes per surface; minimum body size; line height for body and
titles; tabular numbers in tables; letter spacing for large titles. Sizes outside the scale are defects.

**Spacing and shape**: base grid (4 px is the usual base) with named steps; a small set of radii, each
tied to a component class (control, card, window, pill); elevation only for elements that float, with
one shadow recipe per level; borders 1 px unless a component spec says otherwise.

Detailed token table template: `references/design-system-template.md`.

## 4. Signature motif

Pick ONE visual motif that identifies the product (a shape, a cut corner, a pattern) and list the
exact places where it appears (3 to 5). Everywhere else it is absent. A motif used everywhere is noise.

## 5. Components

For each component write a spec with: anatomy, sizes (default and touch), variants (primary, secondary,
danger, ghost), tokens used, and every state:

`default, hover, focus-visible, active, disabled, loading, error, empty, selected` (as applicable).

Rules that apply to all: touch targets at least 44x44 px; focus ring from the action color, visible
on every surface; disabled is not the only signal (explain why when possible); loading prefers a
skeleton over a spinner for content; destructive actions are smaller and away from the primary;
success toasts disappear in 3 to 5 s, errors persist until acted on.

## 6. Motion

Table with: moment, duration, easing, what moves, which state it expresses. Hover and focus around
100 to 150 ms; entrances 200 to 300 ms; one signature moment per screen at most. With
`prefers-reduced-motion: reduce`, every movement becomes a direct state change; progress indicators
stay.

## 7. Voice of interface text

- Language and spelling rules of the product; sentence length short; no em dash.
- Buttons name the action ("Create workspace"), never a bare "OK" or "Submit".
- Errors say the problem and the fix.
- Empty states teach the next step, with the shortcut if one exists.
- A fixed glossary of domain terms; one word per concept, everywhere.
- Text decisions are made by the designer role (the agent), within this voice.

## 8. Guards (what keeps the system alive)

| Guard | Tool | Where it runs |
|---|---|---|
| Tokens locked with their contrast ratios | unit test over the tokens file + `contrast.py` | gate |
| No raw values added outside the tokens | `"$SKILLS_DIR/frontend-craft/scripts/token-drift.sh" --base <target> --tokens <path>` (before the commit too: `git add -N` each new file first; never raise `--max` to pass) | gate, pre-PR |
| Render follows the scale | `"$SKILLS_DIR/frontend-craft/scripts/audit-render.mjs" --url <page> --rules rules.json` per main screen, theme and width | gate for UI changes |
| Fidelity of new screens | `design-first` `fidelity.mjs` | per change |
| Known pitfalls | "Pitfalls" section in the system doc, one line per drift already seen, each with its guard | review |

Every drift found in review becomes a pitfall line AND, when possible, a rule in one of the scripts.

## 9. Maintenance flow

1. Change proposed (new token, new component, new variant).
2. Check: does an existing token or component cover it? Reuse beats addition.
3. Add to the design tool library and to the tokens file in the same change; run `contrast.py`.
4. Update the system doc (token table with ratios, component spec, changelog line with date).
5. Run the guards; screenshots of affected components in each theme.
6. Version the system (tag or changelog entry) so screens can say which version they follow.

## 10. Output

```
Design system: <product> v<version>
Tokens: <n> colors (contrast report OK), <n> type sizes, spacing <steps>, radii <set>
Components: <n> specs, states complete: <yes/list missing>
Guards wired: contrast, drift, render audit (<screens x themes x widths>)
Pitfalls: <n> lines
```

A design system is a set of decisions a test can check; what cannot be checked is taste, and it drifts.
The product's own system lives in its profile (a `DESIGN.md` or profile skill) and feeds `design-first`.

## Steps of SKILL.md Step 9, full text

1. Context in 5 lines at the top of the system doc: who, device and light, operate or browse mode,
   two feelings at once, what it must never look like, surfaces and default theme.
2. At most 6 principles, each with the check that enforces it; a principle without a check is dropped.
3. ONE tokens source. Color by role (surfaces, text levels, action, semantic, domain states), the
   second theme derived by role: propose each dark value now (its own lighter or darker step for the
   role on the dark surface), then measure it; never the light hex reused or inverted. A hex the
   designer sends is the light value: the dark value of the same role is a separate, re-tuned hex.
   This holds when the input hex fails on the light surface and passes on the dark one (a light
   yellow, for example): re-tune the light value darker AND still propose a dark value of its own;
   the input hex is never copied into the dark column. The answer shows the values as a table
   `Role | Use | Light hex | Dark hex | Ratio light | Ratio dark | Min`, one row per use: a text row
   with Min `4.5:1` and an icon or border row with Min `3:1`, both always present for a new color
   role. Then the line `Dark check: <dark hex> differs from <light hex> and from the input <hex>`;
   equal hex values mean not re-tuned, so pick another step before sending. Contrast measured: `"$SKILLS_DIR/frontend-craft/scripts/contrast.py" tokens.contrast.json`
   (the answer names both minimums: 4.5:1 for text, 3:1 for large text, icons and borders; each check
   declares `role` from the closed list `text`, `large-text`, `icon`, `border`, `ui-component`,
   `focus-indicator`, and a check without `role` is text at 4.5; the free text `use` never lowers a
   floor; a `min` below 3 is refused), ratios written in the token table and locked by a test.
   At most 2 families plus mono; a fixed type scale; a spacing grid; radii tied to component classes.
4. One signature motif in 3 to 5 named places. Components specified with anatomy, sizes, variants,
   tokens and every state. Motion table (moment, duration, easing, state expressed), reduced motion
   turns movement into direct state changes. Voice: actions named, errors say problem and fix.
5. Guards in the gate: token lock test plus `contrast.py`; `"$SKILLS_DIR/frontend-craft/scripts/token-drift.sh" --base <target>
   --tokens <path>` (no raw values outside tokens); `"$SKILLS_DIR/frontend-craft/scripts/audit-render.mjs" --url <page> --rules
   rules.json` per main screen, theme and width. Every drift seen in review becomes a pitfall line
   and, when possible, a rule in one of these scripts.
6. Change flow: reuse before adding; design tool library and tokens file change together; doc and
   changelog updated; screenshots per theme; system versioned. Token table template:
   `references/design-system-template.md`.
