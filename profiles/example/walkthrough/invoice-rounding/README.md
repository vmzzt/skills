# Walkthrough 2: rounding bug in an invoice (Acme Ledger, fictitious)

The second case of the walkthrough, and the opposite of the first: a small bug in a pure function,
at risk R3 because it is money. Every file in `outputs/` is written by `../regenerate.sh` with the
real scripts of the core, never by hand; CI fails when a script change makes it stale.

The task (TRK-231): "Invoice 8841 total is one cent below the receipt." Cause: tax was rounded per
line, in floating point, half even. The spec says once per document, integer math, half up.

| Step | Gate | Skill | File | Checked by |
|---|---|---|---|---|
| REQ-1 to REQ-4, discovery, spec approval line, the R3 decision | intake, G2 | `deliver-task` | `requirements.md`, `outputs/check_matrix.txt` | `check_matrix.py` |
| Scenarios S1 to S4 with literal expected amounts | G2 | `spec-bdd` | `spec.md`, `outputs/check_spec.txt` | `check_spec.py` |
| The bug, then the fix (`buggy/invoice.py`, `fixed/invoice.py`) and the tests | G4, G5 | `tdd`, `implement` | `test_invoice.py` | runs red on `buggy/`, green on `fixed/` |
| The tests fail without the fix and pass with it, for the right message | G4 | `tdd` | `outputs/regression_proof.txt` | `git apply -R` of the fix, then `git apply` (`tdd` references/tools.md) |
| Mutation on the changed file: 5 mutants, 5 killed | G7 | `tdd` | `outputs/mutants.txt` | `mutation_budget.py` and one-line mutants |
| Review bound to the diff hash, owner OK recorded, then checked as `ship` does | G7, G8 | `review`, `ship` | `outputs/review.txt` | `diff_hash.sh`, `review_record.py` |

What to notice:

- Two of the first tests fail on the old code for the right reason (`expected 1081`, `expected 1083`):
  the per-line level and the half-even mode are two different bugs, and each has its own example.
- The expected amounts are literals from the spec, not a second copy of the formula. The property test
  computes the expected value with exact fractions, rounded once at the end (`core/quality/tdd/references/money.md`).
- R3 here means proof, not ceremony: a pure calculation adds no entry, permission or integration, so
  there is no threat model, but the changed file is mutated and the three review seats read it.
- The review record is tied to the hash of the code state: change one byte after the review and
  `review_record.py check` stops saying "valid".

Run it from the repository root:

```bash
bash profiles/example/walkthrough/regenerate.sh          # rewrite both outputs/ folders
bash profiles/example/walkthrough/regenerate.sh --check  # what CI runs
cd profiles/example/walkthrough/invoice-rounding && PYTHONPATH=fixed python3 test_invoice.py   # 7 passed
```
