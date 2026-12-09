# Tools: software-architecture

Module rules (who may import whom) are enforced by the dependency linter of each language. No
in-house graph checker.

| Language | Tool | Version checked 2026-12-09 |
|---|---|---|
| TypeScript and JavaScript | dependency-cruiser | v18.9.1 |
| Python | Import Linter (`lint-imports`, `layers` and `forbidden` contracts) | current release |
| C# | NetArchTest or ArchUnitNET in a unit test | current release |
| Rust | crate boundaries in the workspace (`Cargo.toml` dependencies) and `cargo deny check` for bans | current release |

## Fast lane (local)

```bash
npx depcruise src --config .dependency-cruiser.js     # TypeScript
lint-imports                                          # Python, reads [tool.importlinter] in pyproject.toml
dotnet test --filter Category=Architecture            # C#
```

## Slow lane (CI gate)

Add the same command as a CI step of the area. A new exception to a module rule is slow lane: it is
written in the tool's config with a reason and an end date.

## Reading the result

- dependency-cruiser prints each violated rule with the from and to module; exit non-zero on an
  `error` severity rule.
- Import Linter prints each broken contract with the import chain; exit 1 when any is broken.

## Only a human decides

- The layers and the allowed directions.
- Any exception to a module rule, with its end date.

## Sources (checked 2026-12-09)

- https://github.com/sverweij/dependency-cruiser
- https://import-linter.readthedocs.io/en/stable/
- https://github.com/BenMorris/NetArchTest
- https://embarkstudios.github.io/cargo-deny/
