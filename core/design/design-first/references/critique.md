# Critique of the built screens

Read from `design-first` Step 8. Fidelity (Step 7) proves the code matches the approved prototype on
the data the prototype had. The critique asks a harder question: does the built screen still hold
with the worst data and in every state, on desktop and mobile? Agents are good at the happy path and
weak at the human edge; this step is where that weakness is caught before a user finds it.

## 1. Who critiques

A fresh agent, role `standard`, read-only. It gets: the design document (tokens, components, rules
with their ids), the approved prototype record, the state table, the running build (URL or local
command) and the list of changed screens. It never gets the build conversation, the author's opinion
or a previous critique's verdict. The owner is the final editor: the critique presents, it does not
fix in the same pass.

## 2. Worst-case data per state

| State | How to reach it | What usually breaks |
|---|---|---|
| default | real record copied from the base | nothing, which is why it proves little alone |
| empty | a new account, a filter with no match | missing empty state, a table with only headers |
| loading | throttle the network, delay the API in the test double | layout shift, a spinner forever, double submit |
| error | the API double returns 500 and a validation error | raw error text, lost input, no way to retry |
| one-item | a list with exactly one row | plural text, a grid that stretches one card |
| many-items | 500 rows, 30 tabs, 12 badges | no pagination or virtualization, overflowing toolbars |
| long-text | the longest real name of the domain, a 40-character word, a long translation, large and negative numbers | truncation without a title, wrap that pushes buttons, numbers that misalign (use tabular figures) |
| missing-optional | every optional field empty | "undefined", empty labels, broken avatars |
| no-permission | a role without access | a button that fails on click instead of being hidden or disabled with a reason |
| slow-network | slow 3G or a 3 s delay on the main call | no feedback, a second request on the second click |

Same case, two names: `permission-denied` of the canvas is `no-permission` here. `offline` of the canvas is the
cached screen and `slow-network` is the live one throttled: capture both.

A state that cannot be rendered is `cannot_judge` with the reason. More than a quarter of the pairs
in that state is not a critique: render them, or the owner accepts the gap in writing (`owner_ok` in
the trace). The trace names the commit it judged; `critique.py check --head` refuses another one.

Each state at each viewport of the profile (at least one desktop width and one mobile width; both
themes when the product has two). `critique.py check` takes the list with `--states` and
`--viewports`; its default list is the table above at 1440 and 390 px.

## 3. Free checks

Run what the project already has and merge the findings into the same list; never install a paid
service for this step.

- Accessibility scanner on each state (axe or the browser's accessibility tree): contrast, names,
  focus order, visible focus, 44 by 44 px touch targets.
- The anti-generic-look checklist of `frontend-craft` (generic gradients, decorative emoji, the same
  card three times, a hero that says nothing): a match is a finding with the rule `none` unless the
  design document forbids it.
- A lint of the design document itself when the change edits it.
- A lab performance trace of the changed route, desktop and throttled mobile: largest contentful paint
  above 2.5 s or layout shift above 0.1 is a finding with the cause the trace names.

A check that did not run is `not covered: <tool>, <reason>`, never clean.

## 4. The trace

One JSON file per critique in `design/<screen>/critique/<yyyy-mm-dd>-<screen>.json` (format in the
header of `scripts/critique.py`), screenshots next to it, committed with the change or in a docs
change. Each finding has a stable kebab-case `key` for the correction (`long-name-truncation`,
`price-wraps-on-mobile`): the same correction keeps the same key across critiques, so repeats can be
counted.

## 5. Write back

`critique.py recurring` counts each key across the traces. At 3 distinct critiques the correction is
a pattern, not an accident: propose a rule for the design document with the 3 traces as its source,
and after the owner approves, add it as a list item or table row with the rule text and the marker
`<!-- critique:<key> -->` on that same line (a marker alone or on a comment line does not count). The
command fails until the rule is written (or the owner declines it: then write the declined rule with
its marker and "declined, <date>, <reason>" so it is not proposed again). A correction the owner
makes that no rule covers is proposed as a rule at once, without waiting for 3 repeats.
