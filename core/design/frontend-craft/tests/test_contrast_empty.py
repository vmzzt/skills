"""Tests of scripts/contrast.py: a check with no pair to compare proves nothing (a contrast file
without checks is bad input, and so is each check whose fg or on list is empty or blank).

Run: python3 -I core/design/frontend-craft/tests/test_contrast_empty.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "contrast.py")


def run(checks):
    d = tempfile.mkdtemp(prefix="contrast-empty-")
    p = os.path.join(d, "tokens.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"colors": {"text": "#777", "bg": "#777"}, "checks": checks}, f)
    r = subprocess.run([sys.executable, "-I", SCRIPT, p], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class EmptyPairs(unittest.TestCase):
    def test_empty_fg_is_refused(self):
        code, out = run([{"fg": [], "on": ["bg"]}])
        self.assertEqual(code, 2, out)
        self.assertNotIn("OK: all pairs", out)

    def test_empty_on_and_blank_names_are_refused(self):
        for chk in ({"fg": ["text"], "on": []}, {"fg": [" "], "on": ["bg"]}, {"fg": ["text"], "on": [""]}):
            code, out = run([chk])
            self.assertEqual(code, 2, f"{chk}: {out}")

    def test_one_empty_check_among_good_ones_is_refused(self):
        code, out = run([{"fg": ["text"], "on": ["bg"]}, {"fg": [], "on": ["bg"]}])
        self.assertEqual(code, 2, out)


class Shape(unittest.TestCase):
    def test_json_of_another_shape_is_a_usage_error(self):
        good = {"colors": {"a": "#777"}, "checks": [{"fg": ["a"], "on": ["a"]}]}
        for data in ([], "x", 3, None, dict(good, colors=["a"]), dict(good, checks=3), dict(good, checks={"fg": 1})):
            p = os.path.join(tempfile.mkdtemp(prefix="contrast-shape-"), "tokens.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(data, f)
            r = subprocess.run([sys.executable, "-I", SCRIPT, p], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, f"{data}: {r.stdout}{r.stderr}")
            self.assertNotIn("Traceback", r.stderr, data)
            self.assertIn("bad input", r.stderr, data)


if __name__ == "__main__":
    unittest.main(verbosity=1)
