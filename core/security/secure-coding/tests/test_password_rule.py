"""The password rule of secure-coding follows NIST SP 800-63B-4 3.1.1.2 and ASVS 5.0 6.2.1 / 11.4.2:
15 characters for a single factor, 8 only with MFA, and the OWASP storage minimums, in both the
reference text and the control plan the script prints.

Run: python3 -I core/security/secure-coding/tests/test_password_rule.py
"""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTROLS = os.path.join(HERE, "references", "controls.md")
PLAN = os.path.join(HERE, "scripts", "control_plan.py")


class PasswordRule(unittest.TestCase):
    def test_reference_text(self):
        with open(CONTROLS, encoding="utf-8") as f:
            text = " ".join(f.read().split())
        for needle in ("minimum 15 characters when the password is the only factor", "minimum 8 only when",
                       "800-63B-4 section 3.1.1.2", "ASVS 5.0 6.2.1", "11.4.2", "m = 19 MiB", "t = 2, p = 1",
                       "N = 2^17, r = 8, p = 1", "cost 10 or more", "72 bytes", "600,000 iterations"):
            self.assertTrue(needle in text, f"missing in controls.md: {needle}")
        self.assertFalse("configured cost" in text, "controls.md still says 'configured cost'")
        self.assertFalse("15 recommended" in text, "controls.md still says '15 recommended'")

    def test_control_plan_prints_the_rule(self):
        r = subprocess.run([sys.executable, "-I", PLAN, "--risk", "R2", "--themes", "authn,crypto"],
                           capture_output=True, text=True)
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("under 15 characters is refused when it is the only factor", out)
        self.assertIn("600,000 iterations", out)
        self.assertNotIn("configured KDF and cost", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
