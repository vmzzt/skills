"""burn_rate.py never publishes an alert that cannot fire.

Source: SRE Workbook ch. 5 (alert when the error rate over the window exceeds burn_rate x (1 - SLO));
the error rate of a window is at most 100 percent, so a threshold at or above 100 percent never fires
(SLO 90 percent: page 2 percent in 1h needs 144 percent). The script must say so and exit non-zero, never
print the row as a working alert with exit 0.

Run: python3 -I core/architecture/observability/tests/test_burn_rate.py
"""
import os
import subprocess
import sys
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "burn_rate.py")


def run(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Reachable(unittest.TestCase):
    def test_slo_90_page_row_is_unreachable(self):
        code, out = run("--slo", "90")
        self.assertEqual(code, 1, out)
        self.assertIn("UNREACHABLE", out)
        self.assertIn("1h", out)
        self.assertNotIn("100.0000%", out)

    def test_slo_999_has_every_row_reachable(self):
        code, out = run("--slo", "99.9")
        self.assertEqual(code, 0, out)
        self.assertIn("1.4400%", out)
        self.assertNotIn("UNREACHABLE", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
