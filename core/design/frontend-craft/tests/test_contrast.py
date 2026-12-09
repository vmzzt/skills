"""Tests of scripts/contrast.py floors: a min below 3.0 is refused; a text check (role text, or no
role) is held at 4.5. Uses the pair of the review proof: #777 on #fff is 4.48:1.

Run: python3 -I core/design/frontend-craft/tests/test_contrast.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "contrast.py")
COLORS = {"a": "#777777", "b": "#ffffff", "c": "#767676"}


def run(checks):
    d = tempfile.mkdtemp(prefix="contrast-")
    p = os.path.join(d, "tokens.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"colors": COLORS, "checks": checks}, f)
    r = subprocess.run([sys.executable, "-I", SCRIPT, p], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Contrast(unittest.TestCase):
    def test_min_below_three_is_refused(self):
        code, out = run([{"fg": ["a"], "on": ["b"], "min": 2, "use": "low min"}])
        self.assertEqual(code, 2, out)
        self.assertIn("below the WCAG floor 3.0", out)

    def test_text_use_is_held_at_four_and_a_half(self):
        for use in ("body", "body text", "secondary text", "Text on card"):
            code, out = run([{"fg": ["a"], "on": ["b"], "min": 3.0, "use": use}])
            self.assertEqual(code, 1, use + out)
            self.assertIn("raised to 4.5", out)
            self.assertIn("FAIL", out)

    def test_large_text_and_ui_keep_three(self):
        # since cycle 2 the floor comes from the closed "role" field, never from the words of "use"
        code, out = run([{"fg": ["a"], "on": ["b"], "min": 3.0, "role": "large-text", "use": "large text"},
                         {"fg": ["a"], "on": ["b"], "min": 3.0, "role": "ui-component", "use": "icon and UI component"}])
        self.assertEqual(code, 0, out)

    def test_passing_pair_still_passes(self):
        code, out = run([{"fg": ["c"], "on": ["b"], "min": 4.5, "use": "body"}])
        self.assertEqual(code, 0, out)

    def test_missing_min_takes_the_floor_not_a_traceback(self):
        code, out = run([{"fg": ["a"], "on": ["b"], "use": "body"}])  # no role, no min: text, 4.5; 4.48 fails
        self.assertEqual(code, 1, out)
        self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
