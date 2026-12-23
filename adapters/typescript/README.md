# Adapter: TypeScript / JavaScript

How a TypeScript or JavaScript project (Node services, web front ends, desktop shells) fulfills the
core skills. The profile says which runner the repo uses (Jest or Vitest, Playwright for browser e2e)
and the package manager (npm, pnpm, yarn). Replace `<area>` with a path or pattern.

## Paths

Every command below runs from the root of your project. `$SKILLS_DIR` is the skills folder the
installer linked (`~/.claude/skills` for Claude Code, `~/.agents/skills` for Codex, or your
`--target`); `install/install.sh` prints the exact `export SKILLS_DIR=...` line at the end. This
adapter is `$SKILLS_DIR/_adapters/typescript/`; a core script is `$SKILLS_DIR/<skill>/scripts/<file>`
(installed with `--prefix P`: `$SKILLS_DIR/P<skill>/scripts/<file>`).

## Install in a project with husky

The kit installs no git hook. Secrets, private keys and real `.env` files are blocked by the
pre-commit framework (`templates/pre-commit-config.yaml` of this repository); husky and pre-commit
can live together (call `pre-commit run` from `.husky/pre-commit`).

## Summary line to read

Jest: `Tests: N passed, N total`. Vitest: `Tests  N passed (N)`. Playwright: `N passed`. Never run with
flags that hide failures (`--silent` on the summary, `-q`, `|| true`).

## Tests by area

| Need | Jest | Vitest |
|---|---|---|
| One file or folder | `npx jest <area>` | `npx vitest run <area>` |
| One test by name | `npx jest <area> -t "<name>"` | `npx vitest run <area> -t "<name>"` |
| e2e with the project config | `npx jest --config <e2e config> <file>` | `npx vitest run --config <e2e config> <file>` |
| Serial (heavy or shared resources) | `--runInBand` | `--no-file-parallelism` |
| Full suite (once per final code state) | `npx jest` | `npx vitest run` |
| Browser e2e | `npx playwright test <spec> --project=<name>` | same |
| Flaky check | `"$SKILLS_DIR/tdd/scripts/flaky.sh" -n 10 -- npx jest <file>` | same with vitest |

Layers: unit next to the code (`*.spec.ts`/`*.test.ts`); integration against the real database engine
(in-memory server or container); component integration with Testing Library; e2e per role; visual
regression with Playwright screenshots on the states the design defines. Property-based with
`fast-check` only if already a dependency. Cap memory of agent-run test processes:
`NODE_OPTIONS=--max-old-space-size=1024 timeout 600 npx ...`.

## Lint, format, types

```bash
npx eslint <changed files or .> --max-warnings=0
npx prettier --check <changed files or .>
npx tsc --noEmit -p tsconfig.json
```

## Module rule (software-architecture, step 6)

- Layout: `src/modules/<name>/api/`, `src/modules/<name>/impl/`, `src/kernel/`, `src/main.ts` or
  `src/app/` as root, `src/test-support/` for fakes (only test files may import it). A test file
  belongs to the module of its folder; a test outside every module fails MR-0. Adjust `ROOT` and prefixes in `module-layout.cjs` if the repo differs
  (monorepo packages work the same with package folders).
- Files to copy to the repo root (they are versioned there):

```bash
a="$SKILLS_DIR/_adapters/typescript"
cp "$a/dependency-cruiser.example.cjs" .dependency-cruiser.cjs
cp "$a/module-layout.cjs" "$a/stale-exceptions.mjs" .
[ -f module-exceptions.json ] || echo '[]' > module-exceptions.json
```

- Dev dependencies: `dependency-cruiser` and `typescript` (without `typescript` installed, TS files
  are not parsed and the tool reports `0 modules cruised`; that output is a failure, not a pass).
- Gate:

```bash
npx depcruise src --config .dependency-cruiser.cjs                                   # MR-0 to MR-6, EX-1, EX-2
npx depcruise src --config .dependency-cruiser.cjs --output-type json | node stale-exceptions.mjs   # EX-3
```

`stale-exceptions.mjs` exits 2 (`not covered`) on a graph that read nothing and 1 when
dependency-cruiser reported an error, so the second command keeps the verdict of the first.

- Exceptions entry: `{ "from": "orders-impl", "to": "payments-impl", "reason": "...", "until": "YYYY-MM-DD" }`.
  An exception only relaxes its own pair; cycles (MR-1) and classification (MR-0) never take exceptions.
- Read the last line: `N modules, N dependencies cruised` must be greater than zero.

## Mutation

Tool: StrykerJS (`@stryker-mutator/core` with the Jest or Vitest runner).

```bash
npx stryker run --mutate "src/modules/orders/impl/charge.ts" --incremental
```

Mutate only the changed files (list from `git diff --name-only <merge-base> -- '*.ts'`). Surviving
mutants on changed lines: add a test or write why the mutant is equivalent. Not installed: follow-up
task; the manual regression proof (`tdd` step 5) still applies.

## Coverage

```bash
npx jest <area> --coverage --coverageReporters=lcov --coverageReporters=text-summary
npx vitest run <area> --coverage
```

Read branch coverage of changed lines; never add tests only to raise the number.

## Quality metrics (quality-gate)

Measure from the project root (`quality-gate` step 1). Complexity with lizard (`pip install lizard`),
module size by the core script:

```bash
mkdir -p .quality
python3 "$SKILLS_DIR/quality-gate/scripts/metrics.py" --root . --ext .ts,.tsx,.js,.jsx --run-lizard --out .quality/current.json
```

Add to the same `metrics.py` call when the project has them:

| Metric | Report | Flag |
|---|---|---|
| Coverage | the jest or vitest coverage command with the `lcov` reporter writes `coverage/lcov.info` | `--coverage <report>` |
| Duplication | `npx jscpd src --reporters json --output .quality` writes `.quality/jscpd-report.json` | `--jscpd .quality/jscpd-report.json` |
| Warnings | `rm -f .quality/eslint.json; npx eslint . -f json -o .quality/eslint.json`, then `node -p "require('./.quality/eslint.json').reduce((n, f) => n + f.warningCount + f.errorCount, 0)"`; no file written is `not measured` | `--warnings <n>` |

Alternative complexity tool: the ESLint `complexity` rule (`["error", 10]`) as a local guard; the gate still reads lizard.

Each function of a change (`function_delta.py`, `quality-gate` step 3) is read with an installed `typescript`, 6 or older.
A change that touches a manifest, a lockfile or the package manager configuration, and any change of someone else, takes
`--compiler <node_modules>` installed from the base, outside the tree: `quality-gate/references/cognitive.md`.

## Security (secure-review)

| Check | Command |
|---|---|
| Advisories (production deps) | `npm audit --omit=dev --audit-level=high` or `pnpm audit --prod --audit-level high` |
| Lockfile honored | `npm ci` or `pnpm install --frozen-lockfile`; installed tree equals the lockfile |
| Install scripts of a new dependency | read `scripts.preinstall/postinstall` in its `package.json` |
| SAST | `semgrep scan --metrics=off --config p/typescript --config p/javascript <changed files>` |
| Fail-open config | `process.env.X \|\| 'literal'` or `?? 'literal'` used for secrets or auth flags |
| Client | no `dangerouslySetInnerHTML` or `innerHTML` with data; CSP not weakened; no secrets in client bundles (`NEXT_PUBLIC_`, `VITE_` prefixes are public) |

## Versioning

Version in `package.json`; tag `v<version>` after the proof on target. Monorepos: one tag per released
package (`<package>@<version>`) when packages ship separately.
