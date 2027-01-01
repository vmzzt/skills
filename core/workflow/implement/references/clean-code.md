# Clean code and refactoring

Method loaded on demand by `implement` (refactor step and review readability dimension).

Code is read far more than it is written. The goal is not beauty: it is that the next person (or
agent) changes it correctly on the first try. Every rule below is checkable on a diff.

Roles: `mechanical` runs the linter; `standard` applies a listed refactoring under
green; `strong` decides a naming scheme or splits a module.

## 0. Inputs

1. Project profile: `stack.adapter` (language; its README has the lint and format commands), `gate.area_tests`.
2. `../_adapters/<language>/README.md`: linter rules that already enforce part of this (complexity,
   length, unused). Never restate in review what the linter already fails on: run the linter.
3. The diff, or the files in scope. Clean only what the task touches (scout rule: leave what you touch cleaner than you found it, never beyond the scope).

## 1. Rules while writing (while building)

| # | Rule | Check |
|---|---|---|
| CC-1 | Names say intent and unit: `timeoutMs`, `totalCents`, `isExpired`, `fetchActiveOrders` | No `data`, `info`, `tmp`, `obj`, `handle`, `manager` alone; numeric names carry the unit. Money: integer minor units, one named rounding mode, rounded once at the end (`../tdd/references/money.md`) |
| CC-2 | One word per concept across the codebase (`fetch` vs `get` vs `load`: pick one) | grep the verb: one meaning |
| CC-3 | Booleans read as predicates; no negative names (`isNotValid`) | `if (!isNotX)` absent |
| CC-4 | A function does one thing at one level of abstraction | Its body reads as steps with the same altitude; no mix of HTTP parsing and business rule |
| CC-5 | Small: fits on one screen; nesting depth at most 3 | linter rules of `references/tools.md` |
| CC-6 | Few parameters (at most 3); more becomes a named object | No boolean flag argument that switches behavior: split into two functions |
| CC-7 | Command-query separation: a function either changes state or returns data | A getter that writes is a finding |
| CC-8 | Side effects are visible in the name or the signature (`saveAndNotify`, injected clock, injected I/O) | No hidden write, network call, global mutation or time read inside a pure-looking function |
| CC-9 | Pure core, effects at the edge: decide in pure functions, perform I/O in a thin shell | Business rule testable without mocks |
| CC-10 | Errors never swallowed: no empty catch, no catch that logs and returns success or empty | Each catch rethrows, maps to a typed error, or handles with a test proving the handling |
| CC-11 | Error handling starts from the error-state table of `spec-bdd` step 3, one test per row | Table in the spec; tests named after rows |
| CC-12 | A 200 without confirmation, a malformed external answer or an unmatched item never becomes "empty" or "success" | Test feeds the malformed answer and expects the error state |
| CC-13 | Fail fast at the boundary: validate input once where it enters, trust it inside | No defensive re-validation scattered in the core |
| CC-14 | Comments say why (source, trade-off, an outside constraint we cannot change), never what the next line does. A constraint we can enforce ("do not remove", "keep in sync") becomes a type, test or check and the comment is deleted | Delete any comment the code already says; a constraint comment with no outside source is encode or delete (review 9c) |
| CC-15 | No commented-out code, no TODO without a tracker reference | grep `TODO` without id fails review |
| CC-16 | No duplicated knowledge: the same rule in two places becomes one function | But tolerate similar code until the third copy (rule of three). A format the repository already validates (e-mail, phone, URL, date) uses that validator |
| CC-17 | Magic values become named constants with unit and source | `86400` becomes `SECONDS_PER_DAY` |
| CC-18 | A new exported name or event is findable: a search for it returns no hit of another meaning | `rg -w '<name>'` before you create it: hits of another meaning ask for a more specific name (`InvoiceLineTotal`, not `Total`). Exempt: a name the framework fixes (`index`, `page`, `handler`), a method an interface asks for, and the name of a file, which follows CC-23 |
| CC-19 | An error says what failed, what it expected, what it received and the next step, never a secret, personal data or a whole payload | The test of the error state asserts the message. When the input can hold a secret or personal data, it also feeds a marked value that must be absent from the message, the cause and the logged fields. For a secret: the field name only. Text for an outside client stays generic (`secure-coding`) |
| CC-20 | A comment that explains a decision carries its origin: tracker item, PR, incident, decision record, specification, standard, law or vendor document | The reference opens and says what the comment says. No source: a constraint follows CC-14 (encode or delete); a trade-off states its reason with no reference. Never invent one |
| CC-21 | Exported functions the diff adds declare the types of what enters and leaves, when the language has them | No new type error against the base, in the project's own configuration; no new `any`, untyped `dict` or ignore comment at a module border. A language with no types: the docstring says the shape |
| CC-22 | A new unit or integration test runs under the area command (`gate.area_tests`), with no human step | No screen, manual seed or secret asked by it. A test of another layer (end to end, load, real system) is never dropped or faked for this rule: it runs under the command of its layer (`../tdd/references/layers.md`). Command missing or not in the agent instruction file: a tracker item, not a change here |
| CC-23 | A path can be predicted: a new file follows the folder and name pattern of its neighbors, and its test is where theirs are | The folder holds neighbors with the same pattern (`ls` of it, before you create the file); with none, follow the nearest module or the framework; a new pattern is a decision (`decision-record`) |

CC-18 to CC-23 exist because an agent finds code by text search and reads it in pieces. They add to the
rules above and replace none: an obvious comment is still deleted, and a constraint that can be enforced is still a check (CC-14).
They hold for code the diff adds; old code is renamed or moved only when the task asks for it.

## 2. Refactoring safely (Fowler)

Refactoring changes structure without changing behavior. It is never mixed with a behavior change in
the same commit.

1. **Green first.** Run the area tests. Not green: stop; you are debugging, not refactoring.
2. **No test guards the code:** write a characterization test that pins the narrow observable
   behavior you are about to touch (not the whole output blob), in its own commit. Then refactor.
3. **One named move at a time** (Rename, Extract Function, Inline, Move Function, Introduce
   Parameter Object, Replace Conditional with Polymorphism, Split Phase). Run the area tests after
   each move. Red: undo the move (`git checkout -p` or editor undo), never "fix forward".
4. **Commit structure separately:** `refactor:` commits contain no behavior change; the diff of a
   behavior commit stays small and reviewable.
5. **Use the tool's refactoring** (IDE or language server rename, extract) over hand edits when it
   exists; it updates every reference.
6. **Stop at the scope of the task.** A smell outside scope becomes a tracker item, not a drive-by
   change that bloats the review.

## 3. Smells and the fix

Full catalog with examples: `references/smells.md`. The ones that appear most in review:

| Smell | Signal | Refactoring |
|---|---|---|
| Long function | Over one screen, comments separating "sections" | Extract Function per section; name = the old comment |
| Long parameter list | 4 or more params, or boolean flags | Introduce Parameter Object; split by flag |
| Feature envy | Method uses another object's data more than its own | Move Function to the data owner |
| Data clumps | Same 3 fields travel together | Extract Class or value object |
| Primitive obsession | Money as float, ids as raw strings, status as string | Value object with validation (`Money`, `OrderId`, enum) |
| Shotgun surgery | One change touches many files | Move Function, Combine into a module |
| Divergent change | One file changes for unrelated reasons | Split Phase, Extract Class |
| Repeated switch on type | Same `switch` in several places | Replace Conditional with Polymorphism |
| Temporal coupling | `init()` must be called before `run()` | Constructor makes the object valid; or a builder |
| Mutable shared state | Global or module-level mutable variable | Pass as parameter; make immutable |
| Speculative generality | Abstraction with one implementation and no test fake | Inline Class; add the seam when the second case appears |
| Dead code | Unreachable branch, unused export | Delete; version control keeps it |

## 4. Review checklist (while reviewing)

- [ ] Linter and formatter ran clean on the changed files (last line read).
- [ ] Every new name passes CC-1 to CC-3 and CC-18; no generic name alone.
- [ ] New errors, decision comments, exported types, tests and paths pass CC-19 to CC-23; no sensitive value in a message, a cause or a logged field.
- [ ] No function in the diff above the length and nesting limits without a written reason.
- [ ] Every catch in the diff: rethrow, typed mapping or tested handling. Zero empty catch.
- [ ] Error state table exists for new error handling, with one test per row.
- [ ] Hidden side effects: none. Time, randomness and I/O injected where the logic is tested.
- [ ] Refactoring commits contain no behavior change (diff of tests unchanged or only renamed).
- [ ] Comments explain why; no commented-out code; TODOs carry a tracker id.
- [ ] Findings cite file:line and the named refactoring, not "could be cleaner".

## 5. When it does not fit

- Generated code, vendored code, lockfiles, migrations already applied: never "clean" them.
- A hotfix under incident: smallest correct change; cleanup is a follow-up item.
- Throwaway spike that will be deleted: mark it as a spike; do not polish.
- Style disputes the formatter already settles: run the formatter, do not discuss.

## 6. Tests that are born

| Change | Test |
|---|---|
| Refactoring of untested code | Characterization test of the touched behavior, before the first move |
| New error handling | One test per row of the error state table |
| Extracted pure function | Unit test on it directly, no mocks |
| Value object replacing a primitive | Tests for its validation (invalid input rejected) and equality |
| Bug found while refactoring | Stop refactoring; regression test red first (`debugging`, `tdd`) |

## 7. Output

```
Clean-code: smells found N (file:line, smell, refactoring) | linter: <command> -> OK
Refactorings applied: <move> x N, all under green (area tests: <command> -> exit 0)
Out of scope (tracker items): <list>
```

Sources: `references/clean-code-sources.md`. Smell catalog: `references/smells.md`.
