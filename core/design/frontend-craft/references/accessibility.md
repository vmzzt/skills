# Accessibility checklist (WCAG 2.2 level AA)

Run it on the rendered screen, not on the source. Each row has a way to check and the evidence to keep
(a command output, a screenshot, or a line in the audit). A row that does not apply says why in one
line; it is never skipped silently. Level AA of WCAG 2.2 includes A. Criterion numbers are the ones
of the standard, so a finding can be filed against a name everybody knows.

Mechanical first, by hand second: scripts catch roughly a third of the problems; the keyboard walk and
the screen reader pass catch the rest.

## 1. Mechanical (script, same result every run)

| Check | Criterion | How |
|---|---|---|
| Text contrast 4.5:1 (3:1 for large text, 24 px or 19 px bold) | 1.4.3 | `"$SKILLS_DIR/frontend-craft/scripts/contrast.py" tokens.json`, and `scripts/audit-render.mjs` on the rendered page; text it lists as not measured (over an image or gradient) by eye |
| Contrast 3:1 for borders of inputs, icons that carry meaning, focus ring | 1.4.11 | `contrast.py` with the pairs listed as tokens |
| Interactive target at least 24 by 24 CSS px (the design target is 44); a link inside a sentence is exempt | 2.5.8 | `audit-render.mjs` with `minTarget` in `rules.json` |
| No horizontal scroll at 320 px width, content intact at 400 percent zoom | 1.4.10 | `audit-render.mjs --width 320` reports overflow |
| Every image has `alt` (empty for decoration), every input a label, page has `lang` and a title | 1.1.1, 3.3.2, 3.1.1, 2.4.2 | the project lint (`jsx-a11y`, `vuejs-accessibility`) and `axe-core` in the e2e |
| Focus outline not removed without a replacement; no `href="#"` fake links | 2.4.7, 2.4.4 | axe-core and eslint-plugin-jsx-a11y (`references/tools.md`); grep `outline: none` and `href="#"` |

## 2. Keyboard walk (by hand, evidence: a list of the keys pressed and what happened)

Unplug the mouse. Tab through the whole screen and the main flow, then Shift+Tab back.

| Check | Criterion |
|---|---|
| Every action reachable and operable by keyboard; custom controls answer Enter and Space, menus and dialogs Escape | 2.1.1 |
| No keyboard trap: focus leaves every widget, a dialog returns focus to its trigger when closed | 2.1.2, 2.4.3 |
| Focus order follows the reading order; no positive `tabindex` | 2.4.3 |
| Focus is always visible, with a ring of at least 3:1 contrast | 2.4.7, 1.4.11 |
| Focus is not hidden behind a sticky header, banner or cookie bar | 2.4.11 (new in 2.2) |
| A skip link or landmarks let a user jump over repeated blocks | 2.4.1 |
| Any drag has a click or keyboard alternative (reorder, slider, upload) | 2.5.7 (new in 2.2) |
| Shortcuts of one character can be turned off or remapped | 2.1.4 |

## 3. Structure and names (by hand with the accessibility tree open)

| Check | Criterion |
|---|---|
| Headings in order, one `h1`, landmarks (`header`, `nav`, `main`, `footer`), lists and tables are real elements | 1.3.1 |
| A native element before an ARIA role (`button`, not `div role=button`); if ARIA is used, role, name and state are all set and update | 4.1.2 |
| The accessible name contains the visible label text | 2.5.3 |
| Link text says the destination out of context ("Download the invoice", not "click here") | 2.4.4 |
| Form fields: visible label, `autocomplete` for personal data, required marked in text and not by color alone | 3.3.2, 1.3.5, 1.4.1 |
| Errors: named in text, next to the field, with how to fix it; the first error receives focus; a status message is announced without moving focus (`role=status` or `aria-live`) | 3.3.1, 3.3.3, 4.1.3 |
| Information is not carried by color alone (state, chart series, required) | 1.4.1 |
| Text stays usable with the user text spacing (line 1.5, paragraph 2, letter 0.12, word 0.16) and at 200 percent zoom | 1.4.12, 1.4.4 |
| Content shown on hover or focus can be dismissed, hovered and persists | 1.4.13 |
| Same help and same navigation in the same place on every page | 3.2.6, 3.2.3 (3.2.6 new in 2.2) |
| Do not ask for the same data twice in one process | 3.3.7 (new in 2.2) |
| Sign-in does not depend on a puzzle or on recalling a code by memory: paste and password managers work, or an alternative exists | 3.3.8 (new in 2.2) |

## 4. Motion and media

| Check | Criterion |
|---|---|
| Anything that moves more than 5 seconds can be paused; nothing flashes more than 3 times a second | 2.2.2, 2.3.1 |
| `prefers-reduced-motion` turns off parallax, auto-play and large transitions | good practice (2.3.3 is AAA) |
| Video has captions, audio has a transcript | 1.2.2, 1.2.1 |
| Time limits can be extended or turned off | 2.2.1 |

## 5. Screen reader pass (once per release candidate of a screen)

One pass with one reader (NVDA or VoiceOver) on the main flow. Evidence: what was announced at each
step, copied as text. Fail the row when a control is announced without a name, a state change is
silent, or the order of reading differs from the visual order.

## How the result enters the audit

The Accessibility dimension of the audit (0 to 4, `SKILL.md` step 6) is scored from this list:
4 means every applicable row passes with evidence; 3 means sections 1 and 2 pass and a row of section 3, 4 or 5
is open; 2 means section 1 passes and a row of section 2 is open outside the main flow; 1 means a row of
section 1 fails only outside the main flow; 0 means a row of section 1 or 2 fails on the main flow. A failing
row is a finding with the criterion number, the element and a screenshot or a key sequence.
