"""The worked example of references/expected-values.md section 2 computes what it claims: each assert is
evaluated with the documented bug (compares only the length) and with the fix (character by
character), and its comment `<with the bug> | <with the fix>` must match.

Run: python3 -I core/quality/tdd/tests/test_expected_values_example.py
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED_VALUES = os.path.join(HERE, "references", "expected-values.md")
ASSERT = re.compile(r'\s*assert(True|False)\(StringUtils\.equals\("(\w+)", "(\w+)"\)\);\s*//\s*(pass|FAIL) \| (pass|FAIL)')


def with_bug(a, b):
    return len(a) == len(b)


def fixed(a, b):
    return a == b


class ExpectedValueExample(unittest.TestCase):
    def test_each_assert_matches_its_comment(self):
        text = open(EXPECTED_VALUES, encoding="utf-8").read()
        start = text.index("```java")
        block = text[start:text.index("```", start + 7)]
        rows = [m for m in map(ASSERT.match, block.splitlines()) if m]
        self.assertGreaterEqual(len(rows), 3, "the example lost its annotated asserts")
        for m in rows:
            want = m.group(1) == "True"
            got = ("pass" if with_bug(m.group(2), m.group(3)) == want else "FAIL",
                   "pass" if fixed(m.group(2), m.group(3)) == want else "FAIL")
            self.assertEqual(got, (m.group(4), m.group(5)), m.group(0).strip())

    def test_example_shows_a_test_that_protects_the_bug_and_the_sourced_one(self):
        text = open(EXPECTED_VALUES, encoding="utf-8").read()
        self.assertIn("pass | FAIL: protects the bug", text)
        self.assertIn("FAIL | pass: red today", text)


if __name__ == "__main__":
    unittest.main(verbosity=1)
