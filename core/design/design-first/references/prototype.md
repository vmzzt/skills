# HTML prototype: the default drawing board

An HTML prototype costs nothing, runs in any browser, can be measured by script, and is read and
written by any agent without a paid seat. A design tool (Figma, paper.design) is an option the
profile turns on; it is never required.

## File layout

```
design/<screen>/
  before-<state>-<width>.png      # step 1, the real page
  directions/a/index.html         # one folder per direction: the page and only the files it uses
  directions/b/index.html
  canvas/                         # the annotated canvas of the picked direction (references/canvas.md)
  approved/v1/                    # the approved canvas (or page), committed, never edited in place
  panel/e1.json e2.json e3.json   # usability panel input
  panel.md                        # panel.py output
  approval.md                     # the approval record
```

The digest of a prototype covers every file of its own folder, pages included (a partial page a script
loads counts), hidden files (`.DS_Store`) left out. A symlink in the folder is refused: copy the file.
Screenshots, panel input and records stay outside. The old layout (a page directly in `directions/` or
`approved/`, or next to `panel/` or `approval.md`) is refused with exit 2: move each page to its own
folder, digest again and get the approval again.

## Template

```html
<!doctype html>
<html lang="<product language>">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title><screen> / <direction></title>
<style>
  /* tokens: copied from the design system source, never typed by hand */
  :root { --surface-1: ...; --text-1: ...; --action: ...; --space-2: ...; --radius-2: ...; }
  [data-theme="dark"] { --surface-1: ...; }
  /* components: only var(--token) below this line */
</style>
</head>
<body>
  <nav data-testid="state-switcher"><!-- links ?state=default, ?state=empty, ... --></nav>
  <main data-testid="screen-<screen>"> ... </main>
  <script>
    // one function per state row; reads ?state= and ?theme=, renders fixture data
  </script>
</body>
</html>
```

## Rules a script can check

| Rule | Check |
|---|---|
| Tokens only | `grep -nE '#[0-9a-fA-F]{3,8}\b\|rgb\(' <file>` returns lines only inside the `:root` and theme blocks |
| One file, no network | `grep -nE 'src="https?:\|href="https?:' <file>` returns nothing (fonts and icons inlined or local) |
| Same ids as code | every selector of the fidelity spec exists in the prototype (`fidelity.mjs` reports `MISSING IN PROTOTYPE` otherwise) |
| Every state reachable | each row of the state table opens with `?state=<name>`; the panel screenshots come from these URLs |
| Real copy | no "Lorem", "John Doe", "Item 1"; `grep -nE "Lorem|John Doe|Item [0-9]" <file>` finds nothing |
| Frozen when approved | `panel.py --digest approved/v<n>/index.html` (every file of `approved/v<n>/`, pages included, hidden files left out, so data a script loads by a built name counts) equals the hash in `approval.md` |

## Serving

- Artifact or shared HTML page of the agent tool: paste the file; share its private link with the approver only.
- Local: `cd design && python3 -m http.server 8765 --bind 127.0.0.1`, then
  `http://127.0.0.1:8765/<screen>/directions/a/index.html?state=empty`. Bind to 127.0.0.1 only.
- Screenshots per state and viewport: `fidelity.mjs` writes `prototype.png`; for the panel, one
  screenshot per state row with the same tool (Playwright) at each viewport width.

## Before and after

Put the `before-<state>-<width>.png` image and the prototype screenshot side by side at the same
width and state. One pair per direction for the default state, plus every state the direction
changes. Send the images, not file paths.

## When the profile names a design tool

- Figma: open the file over the MCP, read the library and variables, build with library components,
  export each frame at 1x per viewport. Fidelity then writes frame values into `expect`.
- paper.design: HTML and CSS canvas that agents read and write over a local MCP; closed source,
  freemium, desktop for macOS and Windows only (check the vendor page before adopting). Its export is
  HTML, so the `--prototype` mode of `fidelity.mjs` works on it as on a hand-written file.

## Prototype in HTML (default)

The prototype is a real HTML file, not a picture, so it can be measured later. Method and template:
`references/prototype.md`.

1. One folder per direction: `design/<screen>/directions/<direction>/index.html`, the project tokens as
   CSS variables at the top, every color, size and radius written as `var(--token)`.
2. Every element that will exist in code carries the `data-testid` the code will use. These ids are
   the contract between prototype and app; `fidelity.mjs` measures by them.
3. Every row of the state table reachable by `?state=<name>` (or a visible switcher).
4. Serve it: an artifact or shared HTML page of the agent tool (private link), or a local file
   served with `python3 -m http.server --bind 127.0.0.1` from the `design/` folder. Never a public URL
   for an unreleased screen.
5. Import the current page as the "before": the `before-*.png` files from step 1, shown next to it.

Design tool instead (only when `design.tool` in the profile names one): Figma over its MCP, or
paper.design (closed source, freemium, desktop app). Same rules: library components and variables
only, frames named `<screen> / <direction> / <state> / <viewport>`, PNG export per frame for the
side-by-side. Fidelity then uses the frame values in `expect` (`references/fidelity.md`).

## Code from the approved prototype

1. The approved prototype is reproduced, not reinterpreted: same structure, same `data-testid`, same
   tokens, same copy. Generated code is a reference: map it to existing project components.
2. Tokens in code come from the same source as the prototype variables. A literal value in the diff
   that exists as a token is a review finding.
3. Each row of the state table gets one test (`tdd`, UI layers); write its id in the `test id`
   column. Done when the row count equals the count of filled test ids.

## Approval (the prototype becomes the source)

1. Copy the approved folder to `design.approved_dir` as `v<n>/` and commit it with the
   change. Record: path, sha256, screenshots per state, approver role, date, panel verdict and the
   owner's answers to the divergent questions.
2. Nothing is coded before the record exists. Code started early is discarded, not "adapted".
3. A change requested after approval goes to the prototype: new version `v<n+1>`, new sha256, panel
   on the changed rows, new record. Never a direct change in code without a prototype version.
