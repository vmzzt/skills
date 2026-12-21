# Module rule (API and implementation modules)

Method loaded on demand by `software-architecture` (step 6).

When the root is forced, the agent follows the structure without being told. The rule lives in the
gate, not in a wiki. Owner of the "module rule green" half of gate G4. Called by `impact-map` (before
changing a module), `implement` (new dependency) and `review` (coupling findings).

## 0. Inputs

1. Project profile: `stack.adapter` (language), `gate.module_rule`. Where modules live: the repository.
2. `../_adapters/<language>/README.md`, section "Module rule": tool, ready config, command.
3. The current dependency graph (the tool prints it). Never reason about coupling from memory.

Roles: `mechanical` runs the tool and lists violations; `strong` decides module boundaries, approves
or rejects an exception.

## 1. The rules

| # | Rule | Why |
|---|---|---|
| MR-0 | Every module has exactly one kind: `api`, `impl`, `kernel` or `root` | An unclassified module escapes every rule |
| MR-1 | No dependency cycles, at any level | A cycle makes two modules one module with two names |
| MR-2 | `api` does not depend on another `api` | Abstractions stay small and independent; composition happens in `impl` |
| MR-3 | `impl` does not depend on another `impl`; it depends on the other module's `api` | Implementations are replaceable and testable with fakes |
| MR-4 | `api` does not depend on `impl` or `root` | The abstraction never knows who implements it |
| MR-5 | `kernel` (pure shared types, no I/O) depends only on `kernel` | The shared base stays dependency-free |
| MR-6 | Nothing depends on `root` (composition root, app entry, wiring) | Wiring is the only place that sees every implementation |

Allowed: `impl -> own api`, `impl -> other api`, `impl -> kernel`, `api -> kernel`,
`root -> anything`. Test code follows the same rules as the module it tests, except that a test may use
fakes from a test-support module.

How each language maps "module" (package, crate, project, folder) and the naming: see the adapter.

The rules say who may depend on whom; the shape inside them matters too: deep modules (small
interface, much behavior), seams only where two adapters really vary, the deletion test, and "design
it twice" for an interface that matters: `references/deep-modules.md`.

## 2. The exceptions file

Legacy code rarely starts clean. Violations that exist today go to a **versioned exceptions file**
(TOML or JSON, next to the tool config) with one entry per edge:

```toml
[[exceptions]]
from = "billing-impl"
to = "ledger-impl"
reason = "ledger port not extracted yet; follow-up task in the tracker of the profile"
until = "2027-03-31"
```

Rules for the file, all checked by the gate:

- **EX-1** every entry has `reason` and `until`.
- **EX-2** an expired entry fails the gate (fix it or renew it with a new reason in a reviewed change).
- **EX-3** an entry that is not needed anymore fails the gate: delete it. The file only shrinks.
- A change that ADDS an entry needs `strong` review and a human OK; the change description says why
  the dependency cannot go through an `api`.
- The number of entries is part of the change summary: before and after.

The dependency linter of the language (`references/tools.md`) encodes MR-0 to MR-6 and EX-1 to EX-3. Adapters
either use it (graph produced by the language tool) or express the same rules natively.

## 3. Setting it up in a repository

1. Inventory modules and current edges with the adapter tool. Save the graph output.
2. Classify each module (MR-0). Name convention preferred (`*-api`, `*-impl`, or folders `api/` and
   `impl/` inside each module). Write the classification in the tool config.
3. Run the rule. Every current violation becomes an exception entry with reason and date. Zero
   violations outside the file.
4. Wire the command in the gate (local pre-PR and CI on every PR). The gate fails on any new
   violation, expired or stale exception.
5. Record the decision (`decision-record`) and add the rule to the project profile.

## 4. Changing modules (the daily use)

Before adding an import that crosses modules:

1. Which kinds are the two sides? Check the table in step 1.
2. `impl -> impl` needed: extract the needed contract into the target's `api` (interface, port, DTO)
   and depend on that. The target `impl` implements it; `root` wires it.
3. `api -> api` needed: move the shared type into `kernel` if it is pure, or compose in the `impl`.
4. Cycle: find the edge that points "up" and invert it with an interface in the lower module, or merge
   the two modules if they always change together.
5. Run the rule locally before committing. Green, with the exceptions count unchanged or lower.

New module: create `api` and `impl` together, `api` first with the contract and a fake for tests.

## 5. Review checklist

- [ ] Rule command ran in the gate on this change; output read (`OK` line or zero violations).
- [ ] Exceptions file did not grow; if it did, reason, date and human OK are in the change.
- [ ] No module left unclassified.
- [ ] New cross-module calls go through an `api` with a test using a fake implementation.
- [ ] Wiring of new implementations happens only in `root`.

## 6. Output

```
Module rule: <tool> <command> -> OK | N violations
Exceptions: <before> -> <after> (added: <edges with reason>, removed: <edges>)
Decisions: <new module, extracted api, inverted edge>
```

Rationale, examples of inversion and naming per language: `references/module-patterns.md`.
