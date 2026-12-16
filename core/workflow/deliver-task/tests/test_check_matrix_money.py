"""Tests of scripts/check_matrix.py --money: the double spend and replay rows must be in scope, carry a
State and name the test. A "concurrency of UI loading" row does not count as the double
spend row.

Run: python3 -I core/workflow/deliver-task/tests/test_check_matrix_money.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SCRIPT = os.path.join(HERE, "scripts", "check_matrix.py")
BASE = os.path.join(ROOT, "profiles", "example", "walkthrough", "requirements.md")

GOOD = [
    "| REQ-6 | money change | double spend: 10 parallel spends of one balance give one success | S6 | "
    "test: tests/transfer/race.spec.ts::one debit for 10 parallel spends (red in G4); probe race "
    "with verify on the balance (G7) | ledger | pending | planned |",
    "| REQ-7 | money change | replay: the same idempotency key from the 5 first calls in parallel gives one "
    "effect | S7 | test: tests/transfer/idem.spec.ts::one effect per key (red in G4); probe idempotency "
    "with verify and conflict body (G7) | ledger | pending | planned |",
]
# the two lines of the review proof
PROOF = ["| REQ-7 | replay: out of scope |", "| REQ-6 | concurrency of UI loading |"]


def matrix(rows):
    with open(BASE, encoding="utf-8") as f:
        lines = f.read().splitlines()
    last = max(i for i, l in enumerate(lines) if l.startswith("| REQ-"))
    d = tempfile.mkdtemp(prefix="cm-money-")
    p = os.path.join(d, "requirements.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(lines[:last + 1] + rows + lines[last + 1:]) + "\n")
    return p


def matrix_only(rows):
    """The base matrix with its REQ rows replaced by these rows."""
    with open(BASE, encoding="utf-8") as f:
        lines = [l for l in f.read().splitlines() if not l.startswith("| REQ-")]
    head = max(i for i, l in enumerate(lines) if l.startswith("|---") and lines[i - 1].startswith("| ID | Source"))
    d = tempfile.mkdtemp(prefix="cm-money-")
    p = os.path.join(d, "requirements.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(lines[:head + 1] + rows + lines[head + 1:]) + "\n")
    return p


def run(path, *extra):
    r = subprocess.run([sys.executable, "-I", SCRIPT, path, "--stage", "spec", *extra],
                       capture_output=True, text=True, cwd=os.path.dirname(path))
    return r.returncode, r.stdout + r.stderr


class MoneyRows(unittest.TestCase):
    def test_proof_rows_are_refused(self):
        code, out = run(matrix(PROOF), "--money")
        self.assertEqual(code, 1, out)
        self.assertIn("no REQ row for double spend", out)
        # the base rows name a replay test but no probe: not usable for a money change
        # (gate-selection.md money row: each with its test and probe)
        self.assertIn("REQ row for replay not usable", out)
        self.assertIn("does not name its probe (probe idempotency in G7)", out)

    def test_good_rows_pass(self):
        code, out = run(matrix(GOOD), "--money")
        self.assertEqual(code, 0, out)

    def test_state_and_test_are_required(self):
        no_state = GOOD[0].replace("| pending | planned |", "| pending |  |")
        code, out = run(matrix([no_state, GOOD[1]]), "--money")
        self.assertEqual(code, 1, out)
        self.assertIn("REQ-6 has no State", out)
        no_test = GOOD[0].replace("test: tests/transfer/race.spec.ts::one debit for 10 parallel spends (red in G4); ", "")
        code, out = run(matrix([no_test, GOOD[1]]), "--money")
        self.assertEqual(code, 1, out)
        self.assertIn("does not name the test (a race test)", out)

    def test_without_money_flag_the_rows_are_not_required(self):
        code, out = run(matrix([]))
        self.assertEqual(code, 0, out)

    def test_two_good_rows_alone_pass(self):
        code, out = run(matrix_only(GOOD), "--money")
        self.assertEqual(code, 0, out)

    def test_one_row_cannot_be_both_rows(self):
        # gate-selection.md money row: two REQUIRED matrix rows, double spend and replay, each with its test
        both = ("| REQ-6 | money change | double spend and replay | S6 | "
                "tests/transfer/money.spec.ts::one debit (red in G4); probe race; probe idempotency | ledger | pending | planned |")
        code, out = run(matrix_only([both]), "--money")
        self.assertEqual(code, 1, out)
        self.assertIn("two REQ rows", out)

    def test_bare_word_test_is_not_a_named_test(self):
        bare = [GOOD[0].replace("test: tests/transfer/race.spec.ts::one debit for 10 parallel spends (red in G4)", "test"),
                GOOD[1]]
        code, out = run(matrix(bare), "--money")
        self.assertEqual(code, 1, out)
        self.assertIn("does not name the test (a race test)", out)


class StageOnce(unittest.TestCase):
    def test_repeated_stage_is_a_usage_error(self):
        # the gate asks for one stage; a second --stage must not replace it (fail closed, exit 2)
        p = matrix(GOOD)
        r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--stage", "ship", "--stage", "spec"],
                           capture_output=True, text=True, cwd=os.path.dirname(p))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
