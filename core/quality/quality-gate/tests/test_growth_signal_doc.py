"""The sudden-growth signal is documented where an agent reads the gate: rows.md defines it (a warning
to investigate reuse, never a pass or a FAIL on its own) and SKILL.md Step 6 lists it.

Run: python3 -I core/quality/quality-gate/tests/test_growth_signal_doc.py
"""
import os
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*p):
    return open(os.path.join(HERE, *p), encoding="utf-8").read()


class GrowthSignal(unittest.TestCase):
    def test_rows_defines_the_signal(self):
        t = read("references", "rows.md")
        self.assertIn("## Sudden growth signal", t)
        body = t.split("## Sudden growth signal", 1)[1]
        for word in ("reinvented", "crypto", "csrf", "rate limit", "warning"):
            self.assertIn(word, body.lower())

    def test_skill_checklist_lists_it(self):
        self.assertIn("sudden growth", read("SKILL.md").lower())


if __name__ == "__main__":
    unittest.main()
