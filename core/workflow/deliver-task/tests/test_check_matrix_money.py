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
    "test: tests/transfer/race.spec.ts::one debit for 10 parallel spends (red in G4); concurrent run "
    "with verify on the balance (G7) | ledger | pending | planned |",
    "| REQ-7 | money change | replay: the same idempotency key from the 5 first calls in parallel gives one "
    "effect | S7 | test: tests/transfer/idem.spec.ts::one effect per key (red in G4); replay run "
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


def run(path, *extra):
    r = subprocess.run([sys.executable, "-I", SCRIPT, path, "--stage", "spec", *extra],
                       capture_output=True, text=True, cwd=os.path.dirname(path))
    return r.returncode, r.stdout + r.stderr


class MoneyRows(unittest.TestCase):
    def test_proof_rows_are_refused(self):
        code, out = run(matrix(PROOF), "--money")
        self.assertEqual(code, 1, out)
        self.assertIn("no REQ row for double spend", out)
        # the base matrix already proves replay (REQ-2, REQ-5): only the double spend row is missing
        self.assertNotIn("REQ row for replay", out)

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
