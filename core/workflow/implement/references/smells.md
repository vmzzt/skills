# Code smells catalog (with the fix)

Names follow Fowler, *Refactoring* 2nd ed. (2018), chapter 3, and the refactoring catalog at
refactoring.com/catalog. Each entry: how to spot it on a diff, the refactoring, the test that guards
the move.

| Smell | How to spot on a diff | Refactoring | Guard |
|---|---|---|---|
| Mysterious name | Reader needs to open the body to know what it does | Rename Function / Variable / Field | Area tests unchanged and green |
| Duplicated code | Same 3+ lines in 2 places with the same reason to change | Extract Function, Slide Statements, Pull Up Method | Tests of both callers |
| Long function | Section comments inside one body; scroll needed | Extract Function, Replace Temp with Query, Decompose Conditional | Characterization test before |
| Long parameter list | 4+ params; boolean flag param | Introduce Parameter Object, Remove Flag Argument, Preserve Whole Object | Call-site tests |
| Global data | Module-level mutable variable read in many places | Encapsulate Variable, then pass explicitly | Test that two callers do not interfere |
| Mutable data | Object changed after creation by several parties | Encapsulate, Change Reference to Value, Split Variable | Test of the invariant |
| Divergent change | One module edited for unrelated features | Split Phase, Extract Class, Move Function | Tests per new piece |
| Shotgun surgery | One feature edit touches many modules | Move Function / Field, Combine Functions into Class, Inline | Feature test |
| Feature envy | Method calls getters of another object repeatedly | Move Function, Extract then Move | Unit test on new owner |
| Data clumps | Same group of fields in params and records | Extract Class, Introduce Parameter Object | Value object tests |
| Primitive obsession | Money as float, codes as strings, ranges as two ints | Replace Primitive with Object, Replace Type Code with Subclasses | Validation tests |
| Repeated switches | Same switch on a type code in several places | Replace Conditional with Polymorphism | One test per case |
| Loops | Loop that filters, maps and accumulates in one body | Replace Loop with Pipeline | Same output test |
| Lazy element | Class or function that adds a name and nothing else | Inline Function / Class, Collapse Hierarchy | Area tests |
| Speculative generality | Hook, parameter or abstraction with no second use | Collapse Hierarchy, Inline, Remove Dead Code | Area tests |
| Temporary field | Field set only in some code paths | Extract Class, Introduce Special Case | Tests of each path |
| Message chains | `a.b().c().d()` | Hide Delegate, Extract then Move | Unit test |
| Middle man | Class whose methods only delegate | Remove Middle Man, Inline | Area tests |
| Insider trading | Two modules exchange internals | Move Function, Hide Delegate, define a port | Module rule (`software-architecture` step 6) |
| Large class | Many fields, many reasons to change | Extract Class, Extract Superclass, Replace Type Code with Subclasses | Tests per new class |
| Refused bequest | Subclass ignores most of the parent | Replace Subclass with Delegate | Behavior tests |
| Comments as deodorant | Comment explains a confusing block | Extract Function named after the comment, Rename | Area tests |
| Swallowed error (not in Fowler; added) | `catch {}` or catch that returns empty/success | Rethrow, map to typed error, or handle with a test | Test that feeds the failure |
| Hidden time / randomness (added) | `now()`, `random()` inside business logic | Inject a clock or source | Deterministic test |

## Safe refactoring protocol (summary)

1. Tests green before. 2. One move. 3. Tests green after. 4. Commit (`refactor:`), no behavior
change. 5. Repeat. Red after a move: revert the move, take a smaller step.

Characterization test (Feathers, *Working Effectively with Legacy Code*, 2004, ch. 13): call the code,
assert what it does today (even if wrong), narrow to the behavior you will touch.
