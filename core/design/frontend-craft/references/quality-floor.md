# Quality floor: checks on the render

Read at `frontend-craft` Step 3.

| Check | Pass when |
|---|---|
| Contrast | body and placeholder text at least 4.5:1, large text at least 3:1, measured on the render in each theme (`scripts/audit-render.mjs`; what its verdict names as not covered is checked by eye) |
| Type | body measure 60 to 75 characters; clear scale and weight steps; tabular numbers in data; no orphan word in headings; real copy at every breakpoint without overflow |
| Spacing | tokens only; more space above a heading than below; aligned baselines and actions across sibling cards |
| States | default, hover, focus visible, active, disabled, loading (shape-matching skeleton), empty, error, long content, many items |
| Layout | no horizontal scroll at any viewport; full-height sections use dynamic viewport units; container max width; touch targets at least 44x44 px (a link inside a sentence is exempt) |
| Motion | one intentional moment, transform and opacity, ease-out; `prefers-reduced-motion` keeps state changes visible without the movement |
| Themes | both themes when the product has them; a page never inherits the wrong theme; no lone section in the other theme |
| Browser surfaces | focus ring, selection color, scrollbar, caret and link underline offset follow the tokens |
| Performance | images sized and lazy below the fold; no layout-property animation; no long task on interaction; Core Web Vitals within the profile targets |
| Coverage | every brief requirement present and findable within seconds |
