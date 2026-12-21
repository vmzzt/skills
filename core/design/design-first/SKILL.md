---
name: design-first
description: >-
  Design before code for a new or changed screen: real-page screenshot, 3 HTML prototypes, an
  annotated canvas of every screen and state for the coder, panel of 3 evaluators, approval that
  freezes it, matching code, measured fidelity, pre-PR critique with worst-case data. Use for
  a new screen, redesign, porting a prototype. Not for auditing a live screen, tokens, a color or
  image to HTML (frontend-craft). Gatilhos: "tela nova", "redesenho", "protótipo", "canvas de telas",
  "faz igual ao protótipo", "ficou diferente do desenho", "avalia a usabilidade", "critica a tela
  antes do PR", "new screen".
---

# design-first

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Iterating in code costs a build, a deploy and the context of the agent that is coding something
already decided. Iterating in a prototype costs one HTML file. Owner of gate G3 (design approved,
screens only). Called by `deliver-task` when the change touches UI; `client-sim` and `review`
consume its proof.

## Step 0. Inputs

1. Profile: `design.system` (tokens and components), `design.tool` (empty means HTML prototype),
   `design.approved_dir` (where approved prototypes live; default `design/<screen>/approved/`),
   `design.viewports` (default 1440 and 390 px), `design.themes`, `project.owner` (who approves).
2. The design system of the project, or `frontend-craft` step 9 to create one. No design system:
   create at least the tokens and the components this screen needs BEFORE drawing it.
3. Accepted scenarios (`spec-bdd`) for the screen: what the user does, which states exist.

Roles: `strong` creates the three directions and judges hierarchy and states; `mechanical` and
`standard` sit on the usability panel; `standard` builds code from the approved prototype and runs
fidelity; `strong` reviews fidelity failures.

## Step 1. Start from the real page

1. Screenshot the REAL current screen, full page, at each viewport width of the profile, with data
   copied from a real record (no placeholder text, no empty list unless the state is "empty"). File
   name `before-<state>-<width>.png`. A preview is never a crop drawn apart from the real page.
2. Write in one sentence what changes and why (user goal, not decoration).
3. Write the **state table**: one row per mandatory state of each screen (default, empty, loading,
   partial, error with recovery, success or toast, permission-denied, long-text, offline or slow,
   destructive-confirm), each `shown` or `n/a: <reason>`, and one row per state of each component
   (default, hover, focus, active, disabled, loading, error). Columns: `state | how to reach it |
   test id`. The test id is filled in step 6. It becomes `screens[].states` of the canvas
   (`references/canvas.md` section 5).

## Step 2. Prototype in HTML (default)

One folder per direction (`design/<screen>/directions/<direction>/index.html` and only its files), project tokens as CSS
variables, every element with the `data-testid` the code will use, every state reachable by
`?state=<name>`, served privately (local `127.0.0.1` or a private artifact link, never public), the
real `before-*.png` in `design/<screen>/`, never inside the folder of a direction (`panel.py` refuses it). A design tool only when `design.tool` names one, with the same rules.
Method: `references/prototype.md`.

## Step 3. Three directions

Produce 3 directions that differ in structure, not only in color: layout, hierarchy, density or
interaction model. All three inside the design system. For each:

Each direction states its idea, before and after (same viewport and data), trade-off, states and risk: fields in `references/directions.md`.

Recommend one with the reason. Wording, spacing within the system, icon choice and microcopy are
decided by the agent; the human picks the direction, not every pixel. Show the three before/after
pairs to the approver, `project.owner` (send the images where the approver reads them; a file path
is not a delivery). The owner picks one direction.

The picked direction becomes the **annotated canvas**, the deliverable the code reads: on the
platform's design-canvas artifact type when it offers one, else the self-contained HTML canvas copied
from `templates/canvas/`. Pages for screens (one artboard per state, a before artboard for a screen
that exists), flow, token sheet, components with redlines, handoff, and optionally presentation and
a UX or QA change round. Beside each state artboard: an implementation note (component, props,
tokens by name, data field and its source, validation, format, i18n), a state note (trigger, copy
keys, recovery) and an acceptance note (Given, When, Then, test id); beside the default artboard also
screen, interaction and accessibility notes. Every string in the copy deck with a key, every value a
token, every datum a field with its source. `"$SKILLS_DIR/design-first/scripts/canvas.py" check <dir>` until exit 0; it prints the
screens x states matrix. Format, note kinds and example: `references/canvas.md`.

## Step 4. Usability panel (before any screen code)

Render the canvas first (`"$SKILLS_DIR/design-first/scripts/canvas.py" render <dir>`): the viewer is part of the
digest. The panel reviews the canvas (`--prototype <dir>/canvas.json`, a screenshot per artboard). Three
independent evaluators (role `mechanical` or `standard`, read-only; different models when the
role table offers them, else different criteria: Nielsen ten, WCAG 2.2, laws of UX) each get only the
prototype with its digest (`"$SKILLS_DIR/design-first/scripts/panel.py" --digest <file>`: the HTML and the
files of its folder), the state screenshots, the scenarios, the heuristics and the 20 laws of
UX (`references/ux-laws.md`), and return JSON issues with severity 0 to 4, each citing the law it
violates (or `none`) and the screenshot. A problem found outside the panel (by the author, the owner
or a later check) is written the same way: element, state, law id and the screenshot of that state
(`before-<state>-<width>.png` or `?state=<name>`), and fixed in the prototype before approval. Consolidate with `"$SKILLS_DIR/design-first/scripts/panel.py" --prototype <file> e1.json e2.json e3.json --out panel.md`
(it refuses evaluations of another digest, also after an edit of a CSS or image the page loads); fix every
agreed issue of severity 3 or 4, ask the owner on every divergent group. An evaluator never receives
the author's or the owner's opinion, nor another evaluator's output: a divergent group goes to the
owner, never back to its evaluator with the team's view. Method:
`references/usability-panel.md`.

## Step 5. Approval (the prototype becomes the source)

Run `"$SKILLS_DIR/design-first/scripts/canvas.py" check <dir> --final` (exit 0: no gap, no open
question, the viewer is the render of these files). A canvas edited since the panel is rendered again and goes
back to Step 4 on the changed rows: its digest is another. Then commit the approved folder as `v<n>/` in `design.approved_dir` with a record
(path, sha256 equal to the one the panel printed and to `canvas.py digest`, the coverage matrices,
state screenshots, approver role, date, panel verdict, answers). The approved canvas is the source
the code must reproduce. Nothing is coded before the record; early code is discarded. A later change
is a new version with a new record and a change round page, never a direct code change
(`references/prototype.md`).

## Step 6. Code from the approved prototype

Read the canvas first, in the order of its handoff page: `spec.json`, then the artboards of the
screen and the notes beside each. Reproduce it, never reinterpret it: same structure, `data-testid`,
tokens, copy keys and data fields by name, mapped to existing components; a literal value that exists
as a token is a finding; one test per artboard state named by its acceptance `Test` (`tdd`), done
when rows equal filled test ids (`references/prototype.md`).

## Step 7. Prove fidelity against the approved prototype

Measured, not eyeballed, per row of the state table: a spec of 6 to 15 elements with `props` whose
expected values come from the approved prototype: each state artboard of the canvas is one
(`--prototype approved/v<n>/<screen>-<state>.html`, `prototypeSha256` from `panel.py --digest` of that
artboard file), run with
`"$SKILLS_DIR/design-first/scripts/fidelity.mjs" --spec <spec.json> --out <dir> --prototype <approved file>` (it refuses another digest and opens a snapshot of the checked bytes),
for each viewport, both themes (dark: `?theme=dark` on the prototype too), reduced motion, and hover and focus of the primary controls;
contrast, visible focus, 44x44 px touch targets and keyboard order in the same pass. A `FAIL` is fixed
in code, or in a new prototype version. Evidence is a real screenshot of the running app. Steps, spec
format and pitfalls: `references/fidelity.md`.

## Step 8. Critique the built screens (last step, before the PR)

Building and judging are separate passes: the critique runs in a fresh agent (role `standard`) that
gets only the design document, the approved prototype and the running build, never the build
conversation. Method: `references/critique.md`.

1. Stress every changed screen with worst-case data, desktop and mobile (each viewport of the
   profile): default, empty, loading, error, one item, many items (scroll, pagination), longest
   strings (names, translations, numbers with many digits, negative values), missing optional
   fields, no permission, slow network (throttled). Screenshot each state at each viewport.
2. Run the free checks the project has (accessibility scanner, anti-generic-look detector of
   `frontend-craft`, design document lint, a lab performance trace of the route) and merge their
   findings; a tool that did not run is `not covered: <tool>, <reason>`.
3. Write the facts of each screen first, then the verdict PASS or FIX with a numbered list: screen,
   state, viewport, the rule of the design document it breaks (or `none`), evidence (screenshot,
   file:line or measured number), the concrete fix. A state that cannot be seen is "cannot judge"
   with what is missing, never a guessed pass.
4. Save the trace and run `"$SKILLS_DIR/design-first/scripts/critique.py" check --trace <trace.json> --head <sha>`
   (the commit under review; every state at every viewport, or its reason; "cannot judge" on more
   than a quarter of them needs the owner's OK in the trace). FIX items go back to Step 6 or to a new
   prototype version.
5. Write back: `"$SKILLS_DIR/design-first/scripts/critique.py" recurring --traces <critique dir> --design <design document>`.
   A correction seen in 3 critiques becomes a rule of the design document (a list item or table row
   with the rule text and the marker `critique:<key>`) after the owner approves it; until then the command fails, so the same
   correction does not come back a fourth time.

## Step 9. Done (G3, and the UI part of G6 and G7)

- [ ] `before-<state>-<width>.png` of the real page for every width in the profile.
- [ ] Three directions with before/after and trade-offs; one recommended; owner picked one.
- [ ] `panel.py` verdict `OK`, or every agreed issue of severity 3 or 4 fixed and every divergent
      question answered by the owner.
- [ ] Annotated canvas: `canvas.py check --final` ok (every screen x mandatory state and every
      component state drawn or `n/a: <reason>`, required notes, copy deck, tokens, contrast, flow,
      handoff), matrices in the record.
- [ ] Approved canvas committed in `design.approved_dir` with sha256 in the approval record.
- [ ] Only design system components and tokens used; new tokens added to the system first.
- [ ] State table: one test id per row; row count equals test count.
- [ ] `fidelity.mjs --prototype` report `OK` for each viewport, theme and interactive state.
- [ ] Contrast, focus and target size measured on the render.
- [ ] Critique of the built screens: `critique.py check` ok (every worst-case state at desktop and
      mobile, or its reason), verdict PASS, `critique.py recurring` ok.

## Step 10. Output

Fill the template of `references/output.md`, every line.
