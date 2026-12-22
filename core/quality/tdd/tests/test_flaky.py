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

    def test_usage_errors(self):
        for args, words in ((["-n"], "missing value for -n"), (["-t"], "missing value for -t"),
                            (["-z", "3", "--", "true"], "unknown option: -z")):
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

    def test_stop_at_first_failure_prints_the_round_and_the_seed(self):
        count = tempfile.mkstemp()[1]
        code, out, _ = flaky("-n", "5", "-x", "-s", "100", "--", "bash", "-c",
                             f'echo >> {count}; [ "$(wc -l < {count})" -ne 2 ]')
        self.assertEqual(code, 1)
        self.assertIn("run 2 failed (exit 1, seed 102)", out)
        self.assertIn("stopped at the first failure", out)
        with open(count) as f:
            self.assertEqual(f.read().count("\n"), 2)

    def test_each_run_gets_its_number_and_seed(self):
        code, out, _ = flaky("-n", "1", "-s", "7", "--", "bash", "-c", '[ "$FLAKY_RUN/$FLAKY_SEED" = 1/8 ]')
        self.assertEqual((code, out), (0, "1/1 passed\n"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
