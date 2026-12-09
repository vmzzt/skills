# Mutation operators and equivalence

## High-severity operators (phase 1 of a two-phase campaign)

| Operator | Example | What a survivor usually means |
|---|---|---|
| Conditional negation | `if (a)` to `if (!a)` | a branch with no test on one side |
| Boundary | `<` to `<=` | the limit value is never tested |
| Return value | `return x` to `return null` / `0` / `""` | the result is not asserted |
| Removed call | `audit.log(e)` deleted | side effect never checked (audit, event, cache invalidation) |
| Logical operator | `&&` to `\|\|` | only one condition is exercised |
| Arithmetic | `+` to `-`, `*` to `/` | the computed value is not compared with an independent expected value |

## Lower-severity operators (phase 2)

String literal changes, array or object literal emptied, increment changes, optional chaining
removed, default argument changed, regular expression changes.

## Equivalent mutant: examples with the reason to write

- `i < len` to `i != len` in a loop that starts at 0 and steps by 1: same iterations.
- `x >= 0 ? x : -x` to `x > 0 ? x : -x`: at `x == 0` both return 0.
- A mutation inside a branch that a type or a validation upstream makes unreachable: cite the
  file:line of that guard.

If you need more than two lines to argue equivalence, it is probably not equivalent: write the test.

## Turning a survivor into a test

1. Show the mutant diff (the tool prints it by id).
2. Ask "which user-visible or contract-visible result changes?" and write the scenario.
3. Test at the lowest layer that observes that result.
4. Rerun only that mutant id: it must be killed.
