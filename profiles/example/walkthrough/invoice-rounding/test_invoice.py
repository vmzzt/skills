"""Tests of invoice_total_cents. Plain asserts and a tiny runner: the output is the same on every run.

Run: python3 test_invoice.py   (needs invoice.py in the same folder; exit 0 when all pass)
"""
import random
import sys
from fractions import Fraction

from invoice import invoice_total_cents as total


def test_three_lines_round_once_on_the_document():  # S1, the reported bug
    got = total([(333, 1), (333, 1), (333, 1)], 825)
    assert got == 1081, f"expected 1081, got {got}"


def test_exact_half_rounds_up():  # S2
    got = total([(1000, 1)], 825)
    assert got == 1083, f"expected 1083, got {got}"


def test_empty_invoice_is_zero():  # S3
    assert total([], 825) == 0


def test_free_line_is_allowed():  # S3
    got = total([(0, 5), (1000, 1)], 825)
    assert got == 1083, f"expected 1083, got {got}"


def test_negative_amount_is_rejected():  # S3
    try:
        total([(-1, 1)], 825)
    except ValueError:
        return
    raise AssertionError("expected ValueError for a negative unit price")


def test_property_matches_exact_fractions_rounded_once():  # S4
    rng = random.Random(20261208)
    for _ in range(500):
        lines = [(rng.randint(0, 100000), rng.randint(0, 20)) for _ in range(rng.randint(0, 8))]
        bp = rng.choice([0, 100, 500, 825, 1900, 2500])
        subtotal = sum(u * q for u, q in lines)
        exact = Fraction(subtotal * bp, 10000)
        want = subtotal + int(exact + Fraction(1, 2))  # half up of a non-negative fraction
        got = total(lines, bp)
        assert got == want, f"expected {want}, got {got} for {lines} at {bp} bp"


def test_property_grouping_does_not_change_the_total():  # S4
    rng = random.Random(7)
    for _ in range(300):
        unit, a, b = rng.randint(1, 5000), rng.randint(0, 9), rng.randint(0, 9)
        assert total([(unit, a), (unit, b)], 825) == total([(unit, a + b)], 825), (unit, a, b)


def main():
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
        except AssertionError as e:
            failed += 1
            print(f"FAIL {name}: {type(e).__name__}: {e}")  # the type: the red run must fail on an assertion, not an import
    print(f"tests: {len(tests) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
