# Tools: frontend-craft

Accessibility and quality of a screen are checked by mature tools in the browser and in the linter.
Taste stays with the human and the design system. No in-house scanner.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Accessibility rules on a rendered page (WCAG 2.2 A and AA) | axe-core CLI (`@axe-core/cli`) | current release |
| Performance, accessibility and best practices per page | Lighthouse CI (`@lhci/cli`) | current release |
| Accessibility rules in JSX | eslint-plugin-jsx-a11y | current release |
| Contrast of two colors | `contrast.py` of this skill (exact WCAG formula) | |

## Fast lane (local)

```bash
npx eslint --max-warnings 0 <changed files>           # with plugin:jsx-a11y/recommended
npx @axe-core/cli http://localhost:3000/<page> --exit # exit 1 on any violation
```

## Slow lane (CI gate)

```bash
npx @lhci/cli autorun     # reads lighthouserc.json: URLs and assertions (for example accessibility >= 0.95)
```

## Reading the result

- axe prints each violation with rule id (for example `color-contrast`, `label`), impact and the
  selector. Fix every `serious` and `critical`.
- Lighthouse CI fails an assertion with the audit name and the measured value.
- Automated checks find part of the WCAG issues; keyboard and screen reader passes stay manual.

## Only a human decides

- Visual fit with the design system and the approved prototype.
- Keyboard-only and screen reader walkthrough of the changed flow.

## Sources (checked 2026-12-09)

- https://github.com/dequelabs/axe-core-npm/tree/develop/packages/cli
- https://github.com/GoogleChrome/lighthouse-ci
- https://github.com/jsx-eslint/eslint-plugin-jsx-a11y
- https://www.w3.org/TR/WCAG22/
