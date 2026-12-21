# Property-based testing

Method loaded on demand by `tdd` (step 9).

An example test checks the cases you thought of. A property checks a rule over inputs you did not
think of, and shrinks the first counterexample to its smallest form. It complements `tdd`; it never
replaces the scenario tests of the spec. Called by `tdd` (layer table), `review` (test dimension)
and `debugging` ("sometimes wrong output").

## 0. Inputs

1. Project profile (`stack.adapter`) and `../_adapters/<language>/README.md`: the property library already in the
   repo (for example Hypothesis, fast-check, proptest, jqwik, FsCheck) and its test command.
2. No library in the repo: propose it as a follow-up task, never install it inside a feature change.
   Meanwhile, a table-driven test with the edge cases from step 3 is the fallback.

Roles: `strong` chooses properties and judges failures; `standard` writes generators and tests from
the chosen properties; `mechanical` runs and collects shrunk examples.

## 1. Where it pays (look for these in the diff)

| Pattern in the code | First property to try | Priority |
|---|---|---|
| `encode`/`decode`, `serialize`/`parse`, `toJSON`/`fromJSON` | round trip | high |
| `normalize`, `sanitize`, `canonicalize`, `format`, slug | idempotence, plus output invariant | high |
| Validator next to a normalizer | normalized input is always valid | medium |
| Money, units, rounding, currency in minor units | conservation (sum of parts equals total), bounds | high |
| Sort, comparator, ranking, dedupe | ordered output, same multiset, idempotence | medium |
| Custom collection (`add`/`remove`/`get`) | model-based: compare with a simple reference model | medium |
| State machine, workflow, permission matrix | sequence of random commands keeps invariants | high |
| Optimized or refactored function | expected value from the old function or reference | high |

Skip it for plain CRUD with no transformation, UI layout, one-off scripts and anything whose side
effect cannot be isolated (network, database writes): those go to the other layers of `tdd`.

## 2. Pick the strongest property that holds

From weakest to strongest: does not throw < type and shape preserved < invariant < idempotence <
round trip or an independently computed expected value. "Does not throw" alone is a vacuous test unless crashing is the bug.

| Property | Form |
|---|---|
| Round trip | `decode(encode(x)) == x` |
| Idempotence | `f(f(x)) == f(x)` |
| Invariant | `holds(x) -> holds(f(x))` (length, sum, sortedness, uniqueness, bounds) |
| Independent expected value | `fast(x) == slow_reference(x)` |
| Inverse | `g(f(x)) == x` |
| Commutative or associative | `f(a,b) == f(b,a)`; `f(f(a,b),c) == f(a,f(b,c))` |
| Easy to verify | `is_sorted(sort(x))`, `parse(render(x))` accepted |
| Model-based | random command list on real object and on a dictionary or list model: same observable state |

Ground every property in a source: type annotation, doc comment, spec scenario, protocol document,
existing example tests. A property you cannot ground is a guess; ask or drop it.

## 3. Generators that match the domain

- Generate the real domain, not the type: valid e-mails, amounts in minor units within the real
  limits, dates inside the supported window, strings with unicode, empty, whitespace and very long.
- Build valid inputs by construction instead of filtering. Filters that discard most inputs make the
  test vacuous; the library reports the discard rate: read it.
- Add explicit edge examples next to the generator: empty, one element, max size, zero, negative,
  boundary of each limit, the counterexample of every bug ever found here.
- Synthetic data only (`tdd` step 7). Never seed a generator with production data.
- Fix the seed in CI or print it on failure, so a red run is reproducible.

## 4. Write it

```
Property: normalized phone numbers are stable
  For any phone string s in the supported formats
  normalize(normalize(s)) == normalize(s)
  and normalize(s) matches the canonical pattern
Edge examples: "", "+55", "(11) 9 1234-5678", 30 digits, full-width digits
Seed: printed on failure
```

Run it red first when it guards a bug: the shrunk counterexample must be the reported bug or a
smaller form of it. Then fix, then green. Keep the counterexample as an explicit example forever.

## 5. Review checklist (own tests and in `review`)

| Defect | Severity | Signal | Fix |
|---|---|---|---|
| Tautology | Critical | assertion compares an expression with itself, or recomputes the code's logic | use an algebraic property or a reference |
| Vacuous | Critical | contradictory or very narrow assumptions; high discard rate | generate valid inputs by construction |
| No assertion | High | body only calls the function | add the property |
| Reimplementation | High | the expected value is computed the same way as the code | expected value from an independent source |
| Over-filtered | Medium | several assume/filter calls | redesign the generator |
| No edge examples | Medium | only the random generator | add explicit examples |
| Unbounded runtime | Low | default example count on a slow function | set count and deadline per the adapter |

## 6. A failure is a claim, not a bug yet

1. Reproduce with the shrunk input as a plain example test. Flaky: it is a test or environment bug.
2. Ground it: does the documented contract promise the property for this input? If the input is
   outside the supported domain, fix the generator, not the code.
3. Classify: test bug (wrong property or generator), ambiguous spec (decision for the owner, with
   options and a recommendation), or real bug (`debugging`, then `tdd` step 5 with the shrunk input
   as the regression example).

## 7. Done

- [ ] Each high-priority pattern in the diff has a property or a written reason why not.
- [ ] Each property cites its source; none is tautological or vacuous (discard rate read).
- [ ] Explicit edge examples, including every past counterexample.
- [ ] Seed reproducible; runtime bounded; summary line of the run read.
- [ ] Each failure classified with evidence; real bugs have a regression example.

Catalog of generators and model-based recipes: `references/property-recipes.md`.

## Property-based testing (method: `references/property-testing.md`)

Only when the property library is already a dependency (else table-driven edge cases and a follow-up).

1. Look in the diff for: encode/decode, normalize/sanitize, validator next to a normalizer, money and
   rounding, sort and dedupe, custom collection, state machine, optimized function with a reference.
2. Pick the strongest property that holds and ground it in a source (type, spec scenario, protocol):
   round trip or an independently computed expected value > idempotence > invariant > shape > "does not throw" (vacuous alone).
3. Generate the real domain by construction, not by filtering; read the discard rate; add explicit
   edge examples and every past counterexample; synthetic data only; seed fixed or printed.
4. A failure is a claim: reproduce the shrunk input as a plain example, check the contract covers the
   input, then classify as test bug, ambiguous spec (owner decision) or real bug (`debugging`, step 5).
   Generators and model-based recipes: `references/property-recipes.md`.
