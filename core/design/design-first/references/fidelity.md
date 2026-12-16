# Fidelity proof: spec, states and pitfalls

## Writing the spec

Pick the elements that carry the design decision. Usually 6 to 15 per screen:

- page title, section titles, body text, secondary text;
- primary action, secondary action, destructive action;
- input default and focus;
- card or panel container (background, border, radius, padding);
- gaps between the main blocks (measure with `height`/`width` of spacer elements or with
  `margin-top`/`padding` properties).

Properties worth measuring: `font-size`, `font-weight`, `line-height`, `letter-spacing`, `font-family`
(first family only), `color`, `background-color`, `border-color`, `border-width`, `border-radius`,
`padding-*`, `gap`, `height`, `width`, `box-shadow` (string compare), `opacity`.

Take the expected values from the design variables, never from the CSS you just wrote. A spec copied
from the implementation is tautological and always passes.

## Against the approved HTML prototype (default)

The approved prototype is the expected value. List the properties per element and let the script
measure both sides:

```json
{
  "url": "http://localhost:3000/settings",
  "prototype": "design/settings/approved/v2/index.html",
  "prototypeSha256": "<digest from the approval record (panel.py --digest)>",
  "viewport": { "width": 390, "height": 844 },
  "elements": [
    { "name": "page title", "selector": "[data-testid=settings-title]",
      "props": ["font-size", "font-weight", "line-height", "color"] },
    { "name": "save", "selector": "[data-testid=settings-save]", "state": "focus",
      "props": ["height", "border-radius", "background-color", "outline-color"] }
  ]
}
```

- `prototypeSha256` is required with a prototype. The script hashes the bytes it will open (a path,
  a path with `?state=`, a `file:` URL or an `http` URL) and refuses any other version (exit 2). A file
  prototype is served to the browser from those bytes on a private origin (`http://prototype.invalid/`),
  so the data a script loads is in the render; any other request is aborted and fails. Over `http` only
  the files the page names are read: a page that loads data by a built name passes only as a file.
- `before` steps run on both pages; the prototype must reach the state with the same clicks, or by
  its own URL (`prototype` may carry `?state=empty`).
- An element the prototype lacks is `MISSING IN PROTOTYPE`: either the selector is wrong or the code
  added something the approval did not include. Both are failures.
- An explicit `expect` value wins over the measured one; use it only for a value the owner changed
  after approval and recorded.

## Reaching a state

| State | How |
|---|---|
| Hover, focus | `"state": "hover"` or `"focus"` on the element |
| Panel open, tab selected | `"before": [{ "action": "click", "selector": "..." }]` |
| Empty, error, loading | a route or query flag that loads fixture data, or a mocked API in the test server |
| Dark / light | `"colorScheme": "dark"` or `"light"` (requires the app to follow the media query or a stored preference set in `before`) |
| Reduced motion | `"reducedMotion": "reduce"` |
| Viewport | `"viewport": { "width": 390, "height": 844 }` and so on, per profile |

One spec file per state keeps reports readable: `spec.<screen>.<state>.<viewport>.json`.

## Reading failures

- Delta of 1 px in line height or box height: often font rendering; keep `tolerancePx` at 1, never
  raise it to hide a real difference.
- Color differs: check whether the token exists in code and whether a parent opacity or overlay is
  applied. Compare `opacity` too.
- Element missing: the selector depends on implementation detail; prefer `data-testid` or role-based
  attributes agreed with the code.
- Overflow at small widths: a fixed width or a long unbreakable string; test with long i18n text.

## Bug reported with a screenshot

1. Describe the pair in one sentence: element A over element B, in which state (zoom, theme, width,
   panel open).
2. Reproduce exactly that state before your own screenshot.
3. The spec measures that pair in that state plus 2 or 3 neighbor states.
4. If the fix changes the approach (for example fixed overlay to in-flow element), measure from zero.

## Side-by-side

`side-by-side.png` puts the approved prototype screenshot (or the design export given with
`--design`) on the left and the render on the right, at the same width. A design tool frame is
exported at 1x for the viewport used. Attach both the side-by-side and `report.md` to
the change description and to the approver.

## Prove fidelity against the approved prototype

The proof is measured, not eyeballed. For each row of the state table:

1. Spec with the elements that carry the design (6 to 15 per screen), each with `props` to measure.
   Expected values come from the approved prototype, never from the CSS you wrote.
2. Run `"$SKILLS_DIR/design-first/scripts/fidelity.mjs" --spec <spec.json> --out <dir> --prototype <approved file>` with
   `prototypeSha256` in the spec. It refuses another version of the file, measures the same selectors
   on the prototype and on the app in the same viewport, scheme, motion and state, checks horizontal
   overflow, and writes `report.md`, `prototype.png`, `render.png` and `side-by-side.png`.
3. Run it for each viewport in the profile, dark and light (if both exist), reduced motion, and the
   hover and focus states of the primary controls.
4. Accessibility in the same pass: contrast measured on the render
   (`frontend-craft/scripts/audit-render.mjs`), visible focus, targets at least 44x44 px on touch
   layouts, keyboard order.
5. Any `FAIL` row is fixed in code; if the prototype was wrong, fix it there, new version, approval.
6. Evidence is a real screenshot of the running app. Never a mock-up presented as the result.

Spec format, state recipes and pitfalls: `references/fidelity.md`.
