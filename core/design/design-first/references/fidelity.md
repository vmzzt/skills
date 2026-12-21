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
| Panel open, tab selected, field filled | `"before": [{ "action": "click", "selector": "..." }]`; also `hover`, `wait`, `fill` (`selector`, `value`) and `press` (`value`, a key). Any other action is refused |
| Empty, error, loading | a route or query flag that loads fixture data, or a mocked API in the test server |
| Dark / light | `"colorScheme": "dark"` or `"light"` (requires the app to follow the media query or a stored preference set in `before`). The prototype needs its own switch: an artboard of the canvas reads `?theme=dark`, so pass `--prototype "approved/v<n>/<screen>-<state>.html?theme=dark"` (same digest). A prototype in the other theme is exit 2 |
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

## In the same pass

Contrast measured on the render (`frontend-craft/scripts/audit-render.mjs`), visible focus, targets at least
44x44 px on touch layouts, keyboard order. A `FAIL` is fixed in code; if the prototype was wrong, fix it there:
new version, new approval.
