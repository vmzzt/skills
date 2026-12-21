# Annotated canvas: the design the code reads

Read from `design-first` Steps 3 to 7. A prototype proves one direction. The annotated canvas is the
deliverable after the owner picks it: every screen, every state, every component, the tokens, the
copy and the flow, laid out on pages as a design file is, with a note beside each artboard that says
what to build and how to accept it. The coding agent reads the canvas instead of rediscovering
decisions; a question it would ask is already answered on the board, and `canvas.py` proves it is.

Worked example that passes the checker: `templates/canvas/` (a small orders list and order detail of
a fictional store). Copy it, never start from prose.

## 1. Where to build it

| The agent platform offers | Build there | Then |
|---|---|---|
| A design-canvas artifact type (pages, artboards, notes on a board) | One page per kind of section 3, one artboard per screen state, notes beside each artboard | Export the project to a folder (`canvas.json` plus one HTML file per artboard), add `spec.json`, run `canvas.py check` on the folder |
| Nothing of that kind | The self-contained HTML canvas: copy `templates/canvas/`, edit the artboards, `canvas.json` and `spec.json` | `canvas.py render <dir>` writes `index.html`, a viewer with every page, notes, flow arrows, a theme toggle, redlines and the copy deck. The viewer labels follow `canvas.json` `"lang"` (`en` default, `pt-BR`, `es`; another language is refused) |

Both are the same model: `pages`, `artboards` `{file, x, y, w, h, title, page}` and `annotations`
`{id, x, y, w, text, kind, page, for}`. A platform that keeps only its own keys still works: a note
kind can be the first line of the text (`[implementation]`), a note with no `for` belongs to the
nearest artboard within 200 px on its page, and `--first-page-default` reads a missing `page` as the
first page. Serve privately: an artifact link shared with the approver only, or
`python3 -m http.server --bind 127.0.0.1` from the canvas folder. Never a public URL for an
unreleased screen.

## 2. Folder

```
design/<feature>/canvas/            # while drafting; approved/v<n>/ once approved (Step 5)
  canvas.json                       # pages, artboards, notes
  spec.json                         # state table, components, tokens, contrast, copy, data, flow, handoff
  tokens.css                        # generated from spec.json tokens; never edited by hand
  components.css                    # component styles, only var(--token)
  canvas.js                         # ?theme= and ?redlines=1 for every artboard
  <screen>-<state>.html             # one artboard per state, plus <screen>-default-<width>.html
  c-<component>.html                # one sheet per component, every state side by side
  tokens.html  handoff.html         # token sheet and handoff checklist
  assets/before-<state>-<width>.png # the real page today (Step 1), for a screen that exists
  index.html                        # the viewer (render), part of the digest: render before the panel
```

Screenshots of the panel, `approval.md` and critique traces stay outside the folder: the digest
covers every file inside it.

## 3. Pages

| Kind | Required | What it holds |
|---|---|---|
| `screens` | yes | Screens for development: one row per screen with a section title, one artboard per state, the notes beside each. This is the page the code reproduces. |
| `flow` | yes | The journey: artboards in user order, joined by the edges of `spec.json` `flow` (`from`, `to`, `label` = the user action). |
| `tokens` | yes | Token sheet: color by role with the measured contrast pairs, type scale, spacing, radii, elevation, motion. |
| `components` | yes | One artboard per component: variants and every state side by side, each marked `data-state`, redlines on key components. |
| `handoff` | yes | What the coding agent reads first, artboard to route and file, how fidelity is measured. |
| `presentation` | no | For the approver: section titles and a short note beside each screen, in journey order. |
| `changes` | no | A UX or QA round after review: the changed artboards, each with a change note (before, after, why). |

## 4. Artboards

- One state per artboard. Title on the screens and flow pages: `<screen id> / <state>`, and
  `<screen id> / default / <width>` for each extra viewport of the profile (the default state exists
  at every viewport). Components page: the component name, or `<Name> / <variant>`.
- A screen that exists today has a `<screen> / before` artboard that shows the real
  `assets/before-<state>-<width>.png` of Step 1, never a redrawing.
- Each artboard links `tokens.css`, `components.css` and `canvas.js`, loads nothing from the network,
  and uses only `var(--token)`: a literal color outside a token declaration fails (hex, a color
  function or a named color such as `red`; `transparent`, `currentColor` and system colors such as
  `Canvas` are allowed). Tokens are declared only in `:root` (the first theme) and
  `[data-theme="<theme>"]`, each with the value of that theme in the sheet.
- The title width must equal the artboard `w` (`orders / default / 390` is 390 wide).
- Contract attributes, the same ones the code uses:

| Attribute | Meaning |
|---|---|
| `data-testid` | the id the code and `fidelity.mjs` use |
| `data-copy="<key>"` | the text of this element is the copy deck entry; a slot `{name}` stands for a child with `data-field` (or `data-slot="<name>"`) |
| `data-copy-<attr>="<key>"` | the same for `aria-label`, `placeholder`, `alt` and `title` |
| `data-field="<field>"` | the content is data from `spec.json` `data`: its text (and any `title` or `aria-label` inside it) equals one of the field's `examples`, values copied from real records; a label, unit or sentence there fails |
| `data-state="<state>"` | on a component sheet: this element shows that state |
| `data-redline="<measures>"` | on a key component: the measures shown with `?redlines=1` (min-height 44 / padding-x 16 / radius 8) |

Every visible string of a screen artboard is inside `data-copy` or `data-field`. A string with no key
is a decision the coder would make again; `canvas.py` fails on it.

## 5. States

Every screen has a row per mandatory state in `spec.json` `screens[].states`, with `shown` (an
artboard exists) or `n/a: <reason>` (the reason says where the case goes instead). Extra states
(`many-items`, `filtered-empty`) are welcome and join the matrix.

| State | What the artboard shows | Typical trigger in the state note |
|---|---|---|
| `default` | real data of a typical record, at every viewport | the main request returns |
| `empty` | the empty state with what to do next | the list has no item |
| `loading` | skeleton in the final layout, no layout shift | the request takes more than 300 ms |
| `partial` | the page with a part missing and saying so | a field or service is null |
| `error` | what happened and the recovery action, input kept | 5xx, 404, validation error |
| `success` | the confirmation (toast or inline) with undo when the action allows | the write returns 200 |
| `permission-denied` | why and who can grant it, no dead button | the role lacks the permission or the API says 403 |
| `long-text` | the worst real data: longest name, long translation, large and negative numbers | fixture of the longest real values |
| `offline` | cached data with its time, actions disabled with a reason | no network, or slow network past the timeout |
| `destructive-confirm` | the confirmation that names the object and the consequence | a delete, cancel or irreversible action |

Every component of `spec.json` `components` has the states `default`, `hover`, `focus`, `active`,
`disabled`, `loading` and `error`, each `shown` (with a `data-state` element on its sheet) or
`n/a: <reason>`.

## 6. Notes (annotation kinds)

Each note is `Label: value` lines under its kind. A value of `TBD`, `?`, `-` or bare `n/a` is empty;
`none: <reason>` and `n/a: <reason>` are values.

| Kind | Required fields | Checked |
|---|---|---|
| `title1`, `title2` | the text (a section title) | not empty |
| `screen` | Purpose, Goal (the user goal), Entry (entry points) | on a default artboard of every screen |
| `change` | Before, After, Why | on a screen that exists today and on every artboard of a `changes` page |
| `implementation` | Component (with props), Props, Tokens, Data, Validation, Format (numbers, dates, currency), i18n | on every state artboard; components, tokens (`--name`) and data fields must exist in `spec.json` |
| `state` | Trigger, Copy (copy keys), Recovery (the way out) | on every non-default state; copy keys must exist |
| `interaction` | Hover, Focus, Keyboard, Target (click and touch sizes), Transition (ms or a motion token) | on a default artboard of every screen |
| `accessibility` | Contrast (measured ratio, `4.6:1`), Labels, Focus order | on a default artboard of every screen |
| `acceptance` | Given, When, Then, Test (the test id of the state table row) | on every state artboard |
| `question` | Question, Owner, Due (`YYYY-MM-DD`) | listed by `check`; `check --final` fails while one is open |
| `note` | free text | counts as the note beside an artboard of the presentation, flow, tokens, components or handoff page |

Example of an implementation note:

```
[implementation]
Component: OrderRow, StatusBadge, Button
Props: OrderRow(order, onOpen, onShip); StatusBadge(status); Button(variant=primary)
Tokens: --surface-1, --surface-2, --text-2, --border-1, --space-3
Data: orders.count, order.number, order.customer_name, order.total, order.status
Validation: none: read-only list; Mark as shipped only when status is paid
Format: total as locale currency with tabular figures; date MMM d, HH:mm in the store time zone
i18n: every string from the copy deck; customer name clipped to one line with the full value in title
```

## 7. spec.json

| Key | Content |
|---|---|
| `viewports`, `themes` | widths of the profile; theme names (`light`, `dark`) |
| `screens[]` | `id`, `title`, `route`, `file` (where the code lives), `existing`, `states` (section 5) |
| `components[]` | `name`, `file`, `props` (name to type), `variants`, `key` (redlines required), `states` |
| `tokens` | groups `color`, `type`, `space`, `radius`, `elevation`, `motion`; each `--name` has a `role` and a `value`, or one value per theme |
| `contrast[]` | `{fg, bg, min, large, ui}` pairs; `check` computes the ratio per theme from the hex values. `min` is a number or `AA` (4.5), `AAA` (7), `AA-large` (3), `AAA-large` (4.5) and never goes below the floor: 4.5 for text, 3 only with `"large": true` (large text) or `"ui": true` (focus ring, control border) |
| `copy` | the copy deck: `key` to text, slots as `{name}`; one place for the coder and the translator |
| `literal_keys` | `true` for an i18n deck whose keys are the literal source text (`"Pedidos": "Orders"`): the artboard shows the key, the value is its translation (a real text: empty, TODO, TBD and FIXME fail), `data-copy="<the text>"`, and a note's `Copy:` line lists the texts. No invented symbolic key for the handoff. Default `false`: the artboard shows the value. Also read from `canvas.json` |
| `data` | `field` to `{source, type, format, examples}`: the API path or store the value comes from, and the values the artboards show |
| `flow[]` | `{from, to, label}` with artboard titles of the flow page |
| `handoff` | `read_first` (ordered), `fidelity` `{viewports, themes, interactive}` |

`tokens.css` is generated from `tokens` (`canvas.py tokens <dir>`); `check` fails when a declared value differs from the sheet,
when `var(--x)` names a token the sheet lacks, and when a token is declared nowhere.

## 8. Commands

```bash
"$SKILLS_DIR/design-first/scripts/canvas.py" check <dir>          # rules, coverage matrices, digest
"$SKILLS_DIR/design-first/scripts/canvas.py" check <dir> --final  # at approval: also no open question
"$SKILLS_DIR/design-first/scripts/canvas.py" check <dir> --matrix <out.md>
"$SKILLS_DIR/design-first/scripts/canvas.py" digest <dir>         # equals panel.py --digest <dir>/canvas.json
"$SKILLS_DIR/design-first/scripts/canvas.py" tokens <dir>         # writes tokens.css from spec.json tokens
"$SKILLS_DIR/design-first/scripts/canvas.py" render <dir>         # writes <dir>/index.html
```

`check` prints the screens x states matrix (`ok`, `n/a`, `MISSING`), the components x states matrix
and the contrast table, then each problem as `FAIL <where>: <rule>`; exit 0 only with none.

## 9. Panel, approval, code and fidelity

- Panel (Step 4): the evaluators get the screenshots of every artboard and the digest of the canvas
  (`panel.py --prototype <dir>/canvas.json`); findings name the artboard as the screen and state.
- Approval (Step 5): render, run `check --final` (exit 0), copy the folder to
  `design.approved_dir` as `v<n>/` and record the digest with the matrices. A later change is a new
  version with a new digest, and a `changes` page for the round that caused it.
- Code (Step 6): the coding agent reads, in order, `handoff.read_first`, the screens page row of its
  screen and the notes beside each artboard. One test per artboard state, named by its acceptance
  `Test`. Copy keys, tokens and data fields are used by name, never retyped.
- Fidelity (Step 7): each state artboard is a prototype page:
  `fidelity.mjs --prototype approved/v<n>/<screen>-<state>.html` with `prototypeSha256` from
  `panel.py --digest` of that artboard file, for the viewports, themes and interactive states of
  `handoff.fidelity`.

## 10. Pitfalls

| Pitfall | What to do |
|---|---|
| A state drawn as a note ("empty: same table, no rows") | draw it; the coder cannot measure a sentence |
| Lorem text, `John Doe`, a round total | real record, the longest real name, a seven digit total |
| A token value typed in an artboard | `var(--token)`; regenerate `tokens.css` from the sheet |
| A note far from its artboard on a crowded page | set `for` to the artboard file |
| Approving with an open question | answer it, delete the note, run `check --final` |
| Editing the approved folder | new version `v<n+1>`; the old digest stays in its record |
