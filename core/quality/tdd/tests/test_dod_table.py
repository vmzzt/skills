#!/usr/bin/env python3
"""The tdd definition of done (SKILL.md step 11) and its evidence table (references/layers.md) agree:
the number in "Checks 1 to N" is the number of table rows, the checks listed in the sentence are as many
as N, and the class rule of step 5.6 has its own row asking for `class | rule | fixture`.

Run: python3 -I core/quality/tdd/tests/test_dod_table.py
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class DefinitionOfDone(unittest.TestCase):
    def setUp(self):
        self.skill = read("SKILL.md")
        self.layers = read("references", "layers.md")
        self.rows = re.findall(r"^\| (\d+) \| (.+?) \| (.+?) \|$", self.layers.split("| # | Check | Evidence |")[1], re.M)

    def test_count_in_the_skill_matches_the_table(self):
        m = re.search(r"^Checks 1 to (\d+) \((.+?)\):", self.skill, re.M)
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1)), len(self.rows))
        self.assertEqual(len(re.split(r",\s*(?![^()]*\))", m.group(2))), len(self.rows))

    def test_class_rule_has_a_row_with_its_evidence(self):
        row = [r for r in self.rows if "class rule" in r[1].lower()]
        self.assertEqual(len(row), 1, self.rows)
        self.assertIn("class | rule | fixture", row[0][2].replace("\\|", "|"))
        self.assertIn("reason", row[0][2])


if __name__ == "__main__":
    unittest.main(verbosity=1)
