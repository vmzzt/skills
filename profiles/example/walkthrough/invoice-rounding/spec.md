# Spec: TRK-231 invoice tax rounded once on the document

Approach: compute the subtotal in integer minor units, then the tax once, in integer math, with the
rounding mode named by the tax rule of the profile (half up). No float. Alternative rejected: keep
per-line rounding and fix only the half case (leaves the line-versus-document gap of REQ-1).
Decision records: none (reversible, one function)
External effect: none

## Scenarios

### S1: three lines round once on the document (REQ-1)
Given an invoice with three lines of 3.33 (333 cents) each and a tax rate of 8.25 percent (825 bp)
When the total is computed
Then the tax is 82 cents and the total is 1081 cents
Test: test_invoice.py::test_three_lines_round_once_on_the_document (layer: unit)
Finish line: none: pure function, covered by the unit test and the PDF job check in CI

### S2: an exact half rounds up (REQ-2)
Given an invoice with one line of 10.00 (1000 cents) at 825 bp
When the total is computed
Then the tax is 83 cents (82.5 rounded half up) and the total is 1083 cents
Test: test_invoice.py::test_exact_half_rounds_up (layer: unit)
Finish line: none: pure function

### S3: edges of the domain (REQ-3)
Given an empty invoice, an invoice with a free line, and an invoice with a negative unit price
When the totals are computed
Then the empty invoice is 0, the free line adds nothing, and the negative price raises ValueError
Test: test_invoice.py::test_empty_invoice_is_zero, test_free_line_is_allowed, test_negative_amount_is_rejected (layer: unit)
Finish line: none: pure function

### S4: the total is the exact result rounded once (REQ-4)
Given any invoice of up to 8 lines and any rate from the list 0, 100, 500, 825, 1900, 2500 bp
When the total is computed
Then it equals subtotal plus the exact tax rounded half up once, and merging or splitting equal lines never changes it
Test: test_invoice.py::test_property_matches_exact_fractions_rounded_once, test_property_grouping_does_not_change_the_total (layer: unit, property, seed fixed)
Finish line: none: pure function

## Error states

| State | Input | Expected | Test |
|---|---|---|---|
| definitive: 400 | negative unit price or quantity | ValueError, nothing computed | test_invoice.py::test_negative_amount_is_rejected |

## Changes per file

- `invoice.py`: subtotal first, tax once with `(subtotal * tax_bp + 5000) // 10000`.

## Tests that are born

The five unit tests and two property tests of S1 to S4, plus the regression proof of S1 and S2.

## Contract

not applicable: the function signature and the return type do not change.

## Env per environment

not applicable: no environment variable is read.

## Migration and data

not applicable: no stored data changes. A report of old invoices with a different recomputed total is
a separate ticket (TRK-232).

## Rollout and rollback

Normal deploy. Rollback: revert the commit.

## Observability

not applicable: no new failure path.

## Out of scope

Credit notes for invoices already issued (TRK-232).

## Decisions to confirm

| # | Context | Options | Recommendation |
|---|---|---|---|
| 1 | Level of rounding | per line or per document | per document, half up (closed by the owner on 08/12, matrix open question 1) |
