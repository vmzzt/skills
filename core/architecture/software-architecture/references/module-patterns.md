# Patterns for fixing module violations

## Inverting an impl -> impl edge

Before:

```
orders-impl  --->  payments-impl      (MR-3 violation)
```

After:

```
orders-impl  --->  payments-api   <---  payments-impl
                        ^
root (wires payments-impl as the payments-api implementation)
```

Steps: define the port in `payments-api` (only what `orders` needs), make `payments-impl` implement
it, inject it in `orders-impl` through the constructor, wire in `root`. Test `orders-impl` with a fake
of the port.

## Breaking a cycle

1. Find the edge that goes against the intended direction (lower level calling higher level).
2. Put an interface in the lower module describing what it needs; the higher module implements it.
3. If the two modules always change together and share most types, merge them: a cycle is often one
   module split in the wrong place.

## api -> api

Two abstractions need the same type: if the type is pure data with no behavior and no I/O, move it to
`kernel`. If it carries behavior, the composition belongs in an `impl` that depends on both `api`
modules.

## Shared utilities

A "utils" or "common" module with I/O is not a kernel. Split it: pure helpers to `kernel`, I/O helpers
to an `impl` behind an `api`.

## Naming per language (summary; adapters have the configs)

| Language | Module unit | Convention |
|---|---|---|
| TypeScript | folder or workspace package | `src/modules/<name>/api`, `src/modules/<name>/impl`, `src/kernel`, `src/main` |
| Python | package | `<pkg>.<name>.api`, `<pkg>.<name>.impl`, `<pkg>.kernel`, `<pkg>.main` |
| Rust | crate in a workspace | `<name>-api`, `<name>-impl`, `kernel`, the binary crate as root |
| C# | project (`.csproj`) or namespace | `<Name>.Api`, `<Name>.Impl`, `Kernel`, the host project as root |

## Why the gate and not documentation

A rule that only lives in a document is followed by whoever read it. A rule that fails the build is
followed by every person and every agent, including the ones that never read anything. The exceptions
file makes the debt visible and lets it only go down.
