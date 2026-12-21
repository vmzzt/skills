# UI audit template

```markdown
# UI audit: <screen or route> | build <id> | <date>

Viewports: <list> | Themes: <list> | Reduced motion: checked yes/no | Roles: <list>

| Dimension | Score 0-4 | Worst evidence |
|---|---|---|
| Accessibility | | contrast 3.1:1 on secondary text, dark theme, card.tsx:42 (screenshot a11y-1.png) |
| Performance | | |
| Theming | | |
| Responsive | | |
| Integrity | | |
| **Total** | /20 | |

## Fixes ordered by user impact
| # | Fix | Dimension | Law or criterion | Evidence | Effort (agent h) |
|---|---|---|---|---|---|

## Not covered
<viewport, state or role not checked, and why>
```

Scoring anchors:

- 4: no defect found with the measured checks; nothing left but taste.
- 3: minor defects that do not block a task (one target 40 px, one hard-coded color).
- 2: defects users meet in normal use (missing loading state, hard-coded colors on a whole section).
- 1: tasks fail for some users (no keyboard path, layout breaks on mobile, dead controls).
- 0: the dimension is absent (no tokens at all, desktop only, no labels).

Accessibility does not use these anchors: its scale is at the end of `accessibility.md`.

Every deduction cites a file:line or a screenshot. A score without evidence is not reported.
Each fix names the WCAG criterion or the law of UX it answers (ids in
`design-first/references/ux-laws.md`, for example `postel` for a field that rejects a pasted value
with spaces, `peak-end` for a journey that ends on a raw technical error).

## Audit (score, do not fix)

Score 0 to 4 per dimension, with file:line or screenshot evidence for EVERY deduction. A dimension
with no evidence in the input (Performance without a trace or a budget run, for example) gets no
score: write `not measured` with the measurement to run, and give the total over the scored
dimensions ("11 of 16, Performance not measured"). Never a guessed score. Accessibility is 0 when a
row of section 1 or 2 fails on the main flow (scale at the end of `references/accessibility.md`); cite the
WCAG criterion of each failing row. For Accessibility,
run `references/accessibility.md` first (mechanical rows, then the keyboard walk):

| Dimension | 0 | 4 |
|---|---|---|
| Accessibility | fails basic contrast, keyboard or labels | WCAG 2.2 AA met on the render, keyboard complete, semantics right (checklist in `references/accessibility.md`; the score rule is at its end) |
| Performance | layout thrash, unoptimized media | lazy media, no jank, budgets met |
| Theming | hard-coded values everywhere | tokens everywhere, both themes correct |
| Responsive | desktop only | every viewport, targets and text scaling fine |
| Integrity | dead links, fake controls, missing states | every control works, every state exists |

Report: total, the worst dimension first, then fixes ordered by user impact. Template:
`references/audit-template.md`.

## Redesign of an existing screen

1. Scan: framework, styling method, tokens, current patterns. Screenshot every state that exists.
2. Diagnose: run the audit (step 6) and the refuse list (step 4); list every weak point and missing state.
3. Fix with the existing stack, in place. Do not rewrite from scratch; keep behavior, copy, routes
   and anything outside scope. Replacing copy or adding claims needs the owner.
4. Prove: side-by-side before and after for each state (`design-first` step 7).
