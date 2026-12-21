#!/usr/bin/env python3
"""pr_drift.sh (deliver-task and ship copies): exit 1 means UPDATE_NOW, so an option with no value is a
usage error, exit 2, as its header says.

Run: python3 -I core/workflow/deliver-task/tests/test_pr_drift.py
"""
import os
import subprocess
import tempfile
import unittest

WF = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = [os.path.join(WF, s, "scripts", "pr_drift.sh") for s in ("deliver-task", "ship")]


class Usage(unittest.TestCase):
    def test_an_option_without_a_value_is_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", "-b", "main", d], check=True)
            subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com",
                            "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "base"], check=True)
            for script in SCRIPTS:
                for args in (["--head"], ["--max-behind"], ["--head", ""], ["--max-behind", ""]):
                    with self.subTest(script=script, args=args):
                        r = subprocess.run(["bash", script, d, "main", *args], capture_output=True, text=True)
                        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                        self.assertIn(args[0], r.stderr)
                r = subprocess.run(["bash", script, d, "main", "--head", "main", "--max-behind", "0"],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
