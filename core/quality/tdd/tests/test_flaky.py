#!/usr/bin/env python3
"""Tests of scripts/flaky.sh: a rate counts only runs of the test. A command that could not run (127, 126)
or a wrong option is a usage error (exit 2), never "the test is red every run".

Run: python3 -I core/quality/tdd/tests/test_flaky.py
"""
import os
import subprocess
import tempfile
import unittest

FLAKY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "flaky.sh")


def flaky(*args):
    r = subprocess.run(["bash", FLAKY, *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


class Flaky(unittest.TestCase):
    def test_command_that_cannot_run_is_not_a_rate(self):
        not_executable = tempfile.mkstemp()[1]
        for cmd in ("no-such-command-x", not_executable):
            with self.subTest(cmd=cmd):
                code, out, err = flaky("-n", "3", "--", cmd)
                self.assertEqual(code, 2, out + err)
                self.assertIn("could not run", err)
                self.assertNotIn("FAILING", out)
                self.assertNotIn("passed", out)

    def test_no_temporary_folder_is_not_a_rate(self):
        """TMPDIR names a folder that does not exist: `true` was reported red in 3 of 3 runs, a failure of the test."""
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run(["bash", FLAKY, "-n", "3", "--", "true"], capture_output=True, text=True,
                               env=dict(os.environ, TMPDIR=os.path.join(d, "gone")))
        self.assertEqual((r.returncode, r.stdout), (2, ""), r.stderr)
        self.assertIn("no temporary folder", r.stderr)

    def test_usage_errors(self):
        for args, words in ((["-n"], "missing value for -n"), (["-t"], "missing value for -t"),
                            (["-x", "3", "--", "true"], "unknown option: -x")):
            with self.subTest(args=args):
                code, out, err = flaky(*args)
                self.assertEqual(code, 2, out + err)
                self.assertIn(words, err)

    def test_green_red_and_intermittent(self):
        self.assertEqual(flaky("-n", "3", "--", "true")[:2], (0, "3/3 passed\n"))
        code, out, _ = flaky("-n", "3", "false")
        self.assertEqual(code, 1)
        self.assertIn("FAILING: 3/3", out)
        count = tempfile.mkstemp()[1]
        code, out, _ = flaky("-n", "3", "--", "bash", "-c", f'echo >> {count}; [ "$(wc -l < {count})" -ne 2 ]')
        self.assertEqual(code, 1)
        self.assertIn("FLAKY: 1/3", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
