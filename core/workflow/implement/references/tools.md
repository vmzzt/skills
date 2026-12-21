# Tools: implement

Code smells (long functions, deep nesting, many parameters, swallowed exceptions) are found by the
linter of each language, configured once in the project and run by the adapter's area gate. No
in-house smell scanner.

| Language | Tool and rules |
|---|---|
| Python | Ruff: `C901` (complexity), `PLR0913` (arguments), `PLR0915` (statements), `BLE001` (blind except), `S110` (try-except-pass), `ERA001` (commented-out code), `FIX`/`TD` (TODO without issue) |
| TypeScript and JavaScript | ESLint: `complexity`, `max-depth`, `max-params`, `max-lines-per-function`, `no-empty`; typescript-eslint for type rules |
| C# | .NET analyzers (`dotnet build -warnaserror`) with `CA1502` and `CA1031` enabled in `.editorconfig` |
| Rust | Clippy: `cargo clippy -- -D warnings -W clippy::cognitive_complexity` (`too_many_arguments` is on by default; `cognitive_complexity` is off until named) |

## Fast lane (local)

The adapter gives the area command; run it on the changed files only:

```bash
ruff check <changed .py files>
npx eslint --max-warnings 0 <changed .ts files>
```

## Slow lane (CI gate)

The same linters run on the whole project in the CI of the project. A new rule exception is written
inline with a reason.

## Reading the result

Every line is file:line with a rule id. Fix it or add an inline exception with a reason; never raise
the global threshold in the same PR as the code that breaks it.

## Only a human decides

- Thresholds for the project (recorded in the linter config).
- Whether a refactor belongs in this change or in its own PR.

## Sources (checked 2026-12-09)

- https://docs.astral.sh/ruff/rules/
- https://eslint.org/docs/latest/rules/
- https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/overview
- https://rust-lang.github.io/rust-clippy/master/
