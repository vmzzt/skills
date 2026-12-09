# Deep modules, seams and "design it twice"

The layer rules (MR-0 to MR-6) say who may depend on whom. This file says what a good module looks
like on the inside of those rules.

## Vocabulary (use these words, consistently)

| Term | Meaning |
|---|---|
| Module | anything with an interface and an implementation, at any scale: function, class, package, service |
| Interface | everything a caller must know: signature, invariants, ordering, error modes, required config, performance |
| Depth | behavior a caller or test gets per unit of interface it must learn |
| Seam | the place where behavior can change without editing that place; where the interface lives |
| Adapter | a concrete thing that fills a seam (the database repository, the fake for tests) |
| Leverage | what callers gain from depth: more capability per thing learned |
| Locality | what maintainers gain: change, bugs and knowledge concentrate in one place |

## Deep vs shallow

A deep module hides a lot behind a small interface. A shallow one exposes many methods or
parameters and passes them through. Questions while designing an interface:

- Can it have fewer entry points? Simpler parameters? Can more complexity move inside?
- **Deletion test**: imagine deleting the module. If the complexity vanishes, it was a pass-through.
  If it reappears in every caller, it earns its place.
- **The interface is the test surface**: tests cross the same seam as callers. Wanting to test
  behind the interface means the module has the wrong shape.
- **One adapter is a hypothetical seam; two adapters make it real.** Do not add a seam (interface,
  port) until something actually varies across it, the test fake counting as the second adapter.

## Testable shape

1. Accept dependencies; do not create them inside (`processOrder(order, paymentGateway)`).
2. Return results; keep side effects at the edges (`calculateDiscount(cart): Discount`).
3. Small surface: fewer methods, fewer tests, simpler setup.

## Design it twice (for an interface that matters)

1. Write the problem space: constraints any interface must meet, dependencies and their kind (pure,
   in-process, remote, owned by others), a rough sketch to make the constraints concrete.
2. Produce 3 or more radically different interfaces, in parallel when agents are available
   (`plan-and-execute` Step 5), each with a different brief:
   - minimal: 1 to 3 entry points, maximum leverage each;
   - flexible: many use cases and extension;
   - common caller first: the default case trivial;
   - ports and adapters for cross-seam dependencies (when there are remote or third-party ones).
3. Each design returns: interface (types, methods, invariants, error modes), a usage example, what
   it hides, dependency strategy and adapters, where leverage is high and where it is thin.
4. Compare on depth, locality and seam placement; recommend one, or a hybrid with the reason. An
   irreversible choice goes to `decision-record`.

## Smells that point here

A class with many public methods each used once; a wrapper that forwards every call; a test that
mocks three collaborators to check one rule; a bug fixed in one caller and still present in four
others. Each is a candidate to deepen a module, not to add another layer.
