# Design system document template

Copy into the product (a `DESIGN.md` or the product's design skill) and fill every section. Delete
nothing; write "not applicable" with the reason.

```markdown
# <Product> design system  (v<x.y>, <date>)

## Context
1. Users, duration of use, device, light:
2. Mode: operate | browse
3. Two feelings at once:
4. Must never look like:
5. Surfaces and themes (default first):

## Principles (max 6)
| Principle | Check |
|---|---|

## Color tokens (theme: dark)
| Token | Value | Role | Contrast on bg / s1 / s2 / s3 |
|---|---|---|---|
| --bg | | window and canvas background | base |
| --surface-1 | | fixed panels | |
| --surface-2 | | cards, inputs, menus | |
| --surface-3 | | hover, selected item | |
| --border | | dividers (decorative) | |
| --border-strong | | input borders | |
| --text | | primary text | |
| --text-2 | | secondary text, labels | |
| --text-3 | | hints, metadata, placeholder | |
| --action | | primary action, selection, focus | |
| --action-hover | | | |
| --action-bg | | selected item background | |
| --on-action | | text on primary button | |
| --ok / --ok-bg | | success | |
| --warn / --warn-bg | | attention, pending | |
| --error / --error-bg | | error, denied, destructive | |
| --info / --info-bg | | information, working | |

(repeat for the second theme)

## Typography
Families: UI <family>, display <family or same>, mono <family> (code, paths, hashes, numbers)
Scale (ratio <r>): <sizes>. Body minimum: <px>. Line height: body <x>, titles <y>.
Numbers in tables: tabular. Title letter spacing: <value>.

## Spacing, radius, elevation
Grid <4> px. Steps: <list>.
Radii: control <x>, card <y>, window <z>, pill 9999.
Elevation: level 1 <shadow>, level 2 <shadow>. Only floating elements.

## Signature motif
Motif: <description>. Appears only in: <3 to 5 places>.

## Components
### <Component>
Anatomy: | Sizes: default <h>, touch 44 | Variants: | Tokens:
States: default, hover, focus-visible, active, disabled, loading, error, empty, selected

## Motion
| Moment | Duration | Easing | What moves | State expressed |
|---|---|---|---|---|
Reduced motion: direct state change; progress indicators stay.

## Voice
Language rules: | Button pattern: | Error pattern: problem + fix | Empty state pattern:
Glossary: <term> = <meaning> (one word per concept)

## Guards
Contrast: tokens.contrast.json + test | Drift: token-drift.sh | Render audit: rules.json, screens:
Fidelity: design-first

## Pitfalls already seen
- <drift> -> <guard that now catches it>

## Changelog
- <date> v<x.y>: <change>
```

## Building the palette (order that avoids rework)

1. Background and surfaces first, neutral or tinted on purpose (decide; do not let a tint creep in).
2. Text levels: measure each on every surface step; adjust text, not surfaces.
3. Action color: check as text (4.5:1) and as icon/border (3:1) on every surface; pick the text on
   top of the action color (4.5:1).
4. Semantic colors: distinct from the action color and from each other for common color-vision
   deficiencies; always paired with text and icon.
5. Second theme: same roles, values re-tuned; the action color usually darkens on light surfaces.
   No hex appears in both theme tables for the same role; a hex received from the design tool
   fills the light table only.
6. Run `contrast.py`; write the ratios into the table; lock them in a test.

## Auditing an existing product (first pass)

1. Run `audit-render.mjs` on every main screen in each theme and at the mobile and desktop widths.
2. Histogram of font sizes, radii, spacing: the most frequent values become the first scale; outliers
   become fixes.
3. Collect every raw color in the code; group by role; collapse near-duplicates into one token.
4. Write the pitfalls found as lines in the "Pitfalls" section, each with the guard that will catch it.
