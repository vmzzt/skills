#!/usr/bin/env python3
"""area_test.py against real executors. Each test says why it is skipped: CI installs none of them, so the
rules themselves are proven with fake executors in test_area_test.py.

Run: python3 -I core/quality/tdd/tests/test_area_test_real.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "area_test.py")
HAVE_PYTEST = subprocess.run([sys.executable, "-c", "import pytest"], capture_output=True).returncode == 0
NODE = shutil.which("node")


def gate(cwd, *args):
    r = subprocess.run([sys.executable, SCRIPT, "run", *args], cwd=cwd, capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout + r.stderr


class Real(unittest.TestCase):
    def project(self, rel, text):
        d = tempfile.mkdtemp(prefix="area-real-")
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, os.path.dirname(rel)))
        with open(os.path.join(d, rel), "w") as f:
            f.write(text)
        return d

    @unittest.skipUnless(HAVE_PYTEST, "skipped: pytest is not installed on this machine")
    def test_pytest_twice_in_a_row_with_the_report_options_in_the_command(self):
        d = self.project("tests/test_ok.py", "def test_adds():\n    assert 1 + 1 == 2\n")
        cmd = ["--files", "tests/test_ok.py", "--report", "rep.xml", "--", sys.executable, "-m", "pytest", "-q",
               "-p", "no:cacheprovider", "--junit-xml", "rep.xml"]
        for _ in range(2):  # the second run must not read the first report as a target or as a failure
            code, out = gate(d, *cmd)
            self.assertEqual(code, 0, out)

    @unittest.skipUnless(NODE, "skipped: node is not installed on this machine")
    def test_node_test_runner_names_no_file_so_the_file_is_not_checked(self):
        d = self.project("tests/a.test.js", "require('node:test')('adds', () => {});\n")
        base = ["--files", "tests/a.test.js", "--report", "rep.xml", "--"]
        cmd = [NODE, "--test", "--test-reporter=junit", "--test-reporter-destination=rep.xml"]
        code, out = gate(d, *base, *cmd)
        self.assertEqual(code, 1, out)
        self.assertIn("not checked: tests/a.test.js", out)
        code, out = gate(d, "--report-has-no-paths", "node junit has no file", *base, *cmd)
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
