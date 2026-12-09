# Typed wireframe

A structural plan of a screen, not a visual copy. Input: a reference image or a written brief.
Output: ASCII (`.wireframe.txt`) or SVG (`.wireframe.svg`), saved next to the reference. Ask which
format when the request does not say.

## Rules

1. Every surface with its own style is a labeled region: `nav`, `hero`, `media`, `card`, `panel`,
   `table`, `form`, `footer`, `modal`, `tooltip`.
2. Same look, same label; a visual variant gets the next label: `card`, `card2`, `card3`.
3. Regions nest when one surface sits inside another (cards in a list, a tooltip over a chart).
4. Every visible text and control sits in a typed tag. Nothing loose.
5. Content is the real visible text (or the brief's text), truncated with `...` only when long.

## Tags

| Tag | Use |
|---|---|
| `[h1:]` `[h2:]` `[h3:]` | headings |
| `[t1:]` `[t2:]` `[t3:]` | body, meta, micro text |
| `[btn:]` `[btn2:]` `[btn3:]` | buttons with distinct styles |
| `[lnk:]` | inactive navigation link |
| `[lnk*:]` | active navigation item |
| `[in:]` | input with its placeholder or value |
| `[sel:]` `[chk:]` `[tgl:]` | select, checkbox, toggle |
| `[ico:]` | icon (name it: `[ico:search]`) |
| `[img:]` `[av:]` `[chart:]` | image, avatar, chart (name the chart type) |
| `[tag:]` | badge or chip |

## ASCII example

```
+-- nav ---------------------------------------------------------------+
| [ico:logo] [lnk*:Projects] [lnk:Reports] [lnk:Team]   [in:Search] [av:] |
+----------------------------------------------------------------------+
+-- panel -------------------------+ +-- panel ------------------------+
| [h2:Open tasks]   [btn2:New task] | | [h2:Throughput] [sel:Last 30 d] |
| +-- card ----------------------+ | | [chart:line, tasks per day]      |
| | [t1:Fix invoice rounding]    | | +---------------------------------+
| | [tag:High] [t3:due 12/12]    | |
| +------------------------------+ |
+----------------------------------+
```

## Use in the staged reproduction

The wireframe is approved with the plan of the next stages (background technique, font candidates,
assets list). After approval it is not edited by hand: a structural correction regenerates it from
the same reference.

## From a reference image to code (staged)

Each stage ends with a screenshot next to the reference and the owner's OK before the next one:

1. **Typed wireframe**: every region labeled (`nav`, `hero`, `card`, `card2` for a visual variant),
   every visible text and control tagged (`[h1:]`, `[t2:]`, `[btn:]`, `[in:]`, `[ico:]`, `[img:]`).
   The wireframe is the contract; structural corrections go back to it. Format in
   `references/wireframe.md`.
2. **Background**: full background only (color, image layers, texture), no content.
3. **Structure, components and fonts**: font family and weight per tag type decided and loaded
   before fine spacing; values reused become tokens; styles in stylesheets, never inline.
4. **Remaining assets**: icons and images, from licensed sources or generated with the owner's OK.
5. **Final review**: full page side by side, both themes if any, every viewport.

## Drive the running app before claiming

Static HTML: read the file for selectors. Dynamic app: start the server (or use the running one),
navigate, wait for the network to be idle, screenshot and inspect the rendered DOM, then act with
the selectors found. Read the console and failed requests on every run. Evidence is a real
screenshot of the running app, opened and looked at before it is sent; a drawing that imitates the
app is never evidence. Journeys for a release go to `client-sim`; this step is the author's own check.
