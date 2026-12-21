"""references/layers.md keeps the rule for doubles of an external library: the signature is checked
against the source of the installed version, and a contract test keeps the fake honest.

Run: python3 -I core/quality/tdd/tests/test_layers_doubles.py
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAYERS = os.path.join(HERE, "references", "layers.md")


class DoublesOfExternalLibrary(unittest.TestCase):
    def setUp(self):
        self.text = open(LAYERS, encoding="utf-8").read()

    def test_section_exists_and_names_the_failure(self):
        m = re.search(r"^## Doubles of an external library\n(.*?)(?=^## )", self.text, re.S | re.M)
        self.assertIsNotNone(m, "section 'Doubles of an external library' is missing")
        body = m.group(1)
        self.assertIn("invented", body)           # the failure: a method that does not exist
        self.assertIn("installed version", body)  # the source of truth for the signature
        self.assertIn("contract test", body)      # the guard that keeps the fake honest

    def test_double_table_points_to_the_section(self):
        self.assertIn('"Doubles of an external library" below', self.text)


if __name__ == "__main__":
    unittest.main()
