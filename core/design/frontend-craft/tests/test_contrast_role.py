"""Cycle 2 review: #8a8a8a on white (3.45:1) with "min": 3.0 passed as "label on primary button", "link",
"caption", "placeholder" and an empty use, because the text floor depended on the words "text" or
"body" in a free text field. The floor now comes from a closed "role" field; no role means text (4.5).

Run: python3 -I core/design/frontend-craft/tests/test_contrast_role.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "contrast.py")
COLORS = {"grey": "#8a8a8a", "white": "#ffffff"}


def run(checks):
    d = tempfile.mkdtemp(prefix="contrast2-")
    p = os.path.join(d, "tokens.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"colors": COLORS, "checks": checks}, f)
    r = subprocess.run([sys.executable, "-I", SCRIPT, p], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Role(unittest.TestCase):
    def test_free_text_use_never_lowers_the_floor(self):
        for use in ("label on primary button", "link", "caption", "placeholder", "", "large text", "icon"):
            code, out = run([{"fg": ["grey"], "on": ["white"], "min": 3.0, "use": use}])
            self.assertEqual(code, 1, f"{use!r}: {out}")
            self.assertIn("FAIL", out)

    def test_non_text_roles_keep_three(self):
        for role in ("icon", "border", "large-text", "ui-component", "focus-indicator"):
            code, out = run([{"fg": ["grey"], "on": ["white"], "min": 3.0, "role": role, "use": "body text"}])
            self.assertEqual(code, 0, f"{role}: {out}")

    def test_text_role_is_held_at_four_and_a_half(self):
        code, out = run([{"fg": ["grey"], "on": ["white"], "min": 3.0, "role": "text"}])
        self.assertEqual(code, 1, out)
        self.assertIn("raised to 4.5", out)

    def test_unknown_role_is_bad_input(self):
        for role in ("decoration", "Text", "large text", 3):
            code, out = run([{"fg": ["grey"], "on": ["white"], "min": 3.0, "role": role}])
            self.assertEqual(code, 2, f"{role!r}: {out}")
            self.assertNotIn("Traceback", out)

    def test_min_defaults_to_the_role_floor(self):
        code, out = run([{"fg": ["grey"], "on": ["white"], "role": "icon"}])
        self.assertEqual(code, 0, out)
        code, out = run([{"fg": ["grey"], "on": ["white"]}])
        self.assertEqual(code, 1, out)

    def test_min_below_three_still_refused(self):
        code, out = run([{"fg": ["grey"], "on": ["white"], "min": 2, "role": "border"}])
        self.assertEqual(code, 2, out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
