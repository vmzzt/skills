#!/usr/bin/env python3
"""Tests of scripts/area_test.py, the gate of an area test run: one fake project per executor on the
machine (pytest, node), ready-made reports for the others (JUnit XML, Jest JSON).

Each class is one rule of the gate: refuses a command with no target (exit 2), false green (exit 1),
slow case, repeat under load. The exit code is the contract; the message names the cause.

Run: python3 -I core/quality/tdd/tests/test_area_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "area_test.py")
HAVE_PYTEST = subprocess.run([sys.executable, "-c", "import pytest"], capture_output=True).returncode == 0
HAVE_NODE = shutil.which("node") is not None

OK_TEST = "def test_adds():\n    assert 1 + 1 == 2\n"
SLOW_TEST = "import time\n\ndef test_slow():\n    time.sleep(1.2)\n"
# fails on its 2nd run: the counter file outlives the pytest process
ODD_TEST = textwrap.dedent("""\
    import os

    def test_second_run_fails():
        counter = os.environ["COUNTER"]
        n = int(open(counter).read() or 0) + 1 if os.path.exists(counter) else 1
        open(counter, "w").write(str(n))
        assert n != 2, "seed=" + os.environ.get("AREA_TEST_SEED", "none")
    """)
JEST_GREEN = {"startTime": 4102444800000, "numTotalTests": 1, "numPassedTests": 1, "numFailedTests": 0,
              "numTotalTestSuites": 1, "numFailedTestSuites": 0, "numRuntimeErrorTestSuites": 0,
              "testResults": [{"name": "{ROOT}/tests/a.test.js", "status": "passed", "assertionResults": [
                  {"fullName": "adds", "title": "adds", "status": "passed", "duration": 3}]}]}
JEST_SUITE_DID_NOT_RUN = dict(JEST_GREEN, numTotalTests=0, numPassedTests=0, numFailedTestSuites=1,
                              numRuntimeErrorTestSuites=1,
                              testResults=[{"name": "{ROOT}/tests/a.test.js", "status": "failed",
                                            "assertionResults": [], "message": "Cannot find module"}])
JUNIT_ZERO = '<testsuites><testsuite name="pytest" tests="0" failures="0" errors="0"/></testsuites>'
JUNIT_XXE = ('<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
             '<testsuites><testsuite name="s" tests="1"><testcase classname="tests.test_ok" name="t" time="0.1">'
             '<system-out>&x;</system-out></testcase></testsuite></testsuites>')


class Project:
    def __init__(self, case):
        self.dir = tempfile.mkdtemp(prefix="area-test-")
        case.addCleanup(shutil.rmtree, self.dir, True)
        os.makedirs(os.path.join(self.dir, "tests"))

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def git_commit_all(self):
        for args in (["init", "-q"], ["add", "-A"],
                     ["-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "base"]):
            subprocess.run(["git", *args], cwd=self.dir, check=True, capture_output=True)

    def gate(self, *args, env=None):
        e = dict(os.environ, **(env or {}))
        r = subprocess.run([sys.executable, SCRIPT, "run", *args], cwd=self.dir, capture_output=True,
                           text=True, env=e, timeout=120)
        return r.returncode, r.stdout + r.stderr


PYTEST = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]


def pytest_cmd(report, *rest):
    return ["--report", report, "--", *PYTEST, f"--junitxml={report}", *rest]


@unittest.skipUnless(HAVE_PYTEST, "pytest is not installed")
class NoTarget(unittest.TestCase):
    """Row 2: a command that names no file, folder or filter is refused, never run."""

    def test_command_with_no_target_is_refused_and_not_run(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        code, out = p.gate(*pytest_cmd("rep.xml"))
        self.assertEqual(code, 2, out)
        self.assertIn("no target", out)
        self.assertFalse(os.path.exists(os.path.join(p.dir, "rep.xml")), "the command ran")

    def test_missing_file_and_repo_root_are_no_target(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        for target in ("tests/test_gone.py", ".", p.dir):
            with self.subTest(target=target):
                code, out = p.gate(*pytest_cmd("rep.xml", target))
                self.assertEqual(code, 2, out)

    def test_file_folder_and_filter_are_targets(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        for rest in (["tests/test_ok.py"], ["tests"], ["tests/test_ok.py::test_adds"], ["-k", "adds", "tests"]):
            with self.subTest(rest=rest):
                code, out = p.gate(*pytest_cmd("rep.xml", *rest))
                self.assertEqual(code, 0, out)
        code, out = p.gate(*pytest_cmd("rep.xml", "-k", "adds"))
        self.assertEqual(code, 0, out)

    def test_all_needs_a_reason(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        code, out = p.gate("--all", "", *pytest_cmd("rep.xml"))
        self.assertEqual(code, 2, out)
        code, out = p.gate("--all", "whole suite once at the gate", *pytest_cmd("rep.xml"))
        self.assertEqual(code, 0, out)
        self.assertIn("whole suite once at the gate", out)


@unittest.skipUnless(HAVE_NODE, "node is not installed")
class NodeRunner(unittest.TestCase):
    """The same gate on the second executor on the machine."""

    CMD = ["node", "--test", "--test-reporter=junit", "--test-reporter-destination=rep.xml"]

    def test_node_green_and_no_target(self):
        p = Project(self)
        p.write("tests/a.test.js", "const t = require('node:test'); t('adds', () => {});\n")
        code, out = p.gate("--report", "rep.xml", "--", *self.CMD)
        self.assertEqual(code, 2, out)
        code, out = p.gate("--report", "rep.xml", "--", *self.CMD, "tests/a.test.js")
        self.assertEqual(code, 0, out)

    def test_node_failing_case_is_red(self):
        p = Project(self)
        p.write("tests/a.test.js", "const t = require('node:test'); t('adds', () => { throw new Error('x'); });\n")
        code, out = p.gate("--report", "rep.xml", "--", *self.CMD, "tests/a.test.js")
        self.assertEqual(code, 1, out)


class FalseGreen(unittest.TestCase):
    """Row 3: exit 1 when a suite did not run, nothing ran, or the report is missing or old."""

    def ready(self, p, name, text):
        p.write(name, text)

    @unittest.skipUnless(HAVE_PYTEST, "pytest is not installed")
    def test_real_run_green_then_stale_report_left_on_disk(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        self.assertEqual(p.gate(*pytest_cmd("rep.xml", "tests/test_ok.py"))[0], 0)
        # a command that writes no report now: the file of the previous round is still there
        code, out = p.gate("--report", "rep.xml", "--", "true", "tests/test_ok.py")
        self.assertEqual(code, 1, out)
        self.assertIn("older than this run", out)

    def test_missing_report(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        code, out = p.gate("--report", "nope.xml", "--", "true", "tests/test_ok.py")
        self.assertEqual(code, 1, out)
        self.assertIn("report not found", out)

    def test_old_mtime_is_stale_even_with_green_content(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        rep = p.write("rep.xml", '<testsuite name="s" tests="1"><testcase classname="tests.test_ok" name="t" time="0.1"/></testsuite>')
        os.utime(rep, (1_000_000_000, 1_000_000_000))
        code, out = p.gate("--report", "rep.xml", "--", "true", "tests/test_ok.py")
        self.assertEqual(code, 1, out)
        self.assertIn("older than this run", out)

    def test_no_test_ran(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        p.write("ready.xml", JUNIT_ZERO)
        code, out = p.gate("--report", "rep.xml", "--", "cp", "ready.xml", "rep.xml", "tests/test_ok.py") if False else \
            p.gate("--report", "rep.xml", "--", "sh", "-c", "cp ready.xml rep.xml", "sh", "tests/test_ok.py")
        self.assertEqual(code, 1, out)
        self.assertIn("no test ran", out)

    def test_jest_suite_that_did_not_run(self):
        p = Project(self)
        p.write("tests/a.test.js", "")
        for name, data, want in (("green", JEST_GREEN, 0), ("broken", JEST_SUITE_DID_NOT_RUN, 1)):
            with self.subTest(name):
                p.write("ready.json", json.dumps(data).replace("{ROOT}", p.dir))
                code, out = p.gate("--report", "rep.json", "--", "sh", "-c", "cp ready.json rep.json", "sh",
                                   "tests/a.test.js")
                self.assertEqual(code, want, out)
                if want:
                    self.assertIn("did not run", out)

    def test_jest_report_from_an_earlier_round_by_its_own_start_time(self):
        p = Project(self)
        p.write("tests/a.test.js", "")
        old = dict(JEST_GREEN, startTime=1_000_000_000_000)
        p.write("ready.json", json.dumps(old).replace("{ROOT}", p.dir))
        code, out = p.gate("--report", "rep.json", "--", "sh", "-c", "cp ready.json rep.json", "sh", "tests/a.test.js")
        self.assertEqual(code, 1, out)
        self.assertIn("older than this run", out)

    def test_target_file_absent_from_the_report(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        p.write("tests/test_other.py", OK_TEST)
        p.write("ready.xml", '<testsuite name="s" tests="1"><testcase classname="tests.test_ok" name="t" time="0.1"/></testsuite>')
        code, out = p.gate("--report", "rep.xml", "--", "sh", "-c", "cp ready.xml rep.xml", "sh",
                           "tests/test_ok.py", "tests/test_other.py")
        self.assertEqual(code, 1, out)
        self.assertIn("did not run: tests/test_other.py", out)

    def test_command_exit_code_never_disappears(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        p.write("ready.xml", '<testsuite name="s" tests="1"><testcase classname="tests.test_ok" name="t" time="0.1"/></testsuite>')
        code, out = p.gate("--report", "rep.xml", "--", "sh", "-c", "cp ready.xml rep.xml; exit 3", "sh",
                           "tests/test_ok.py")
        self.assertEqual(code, 1, out)
        self.assertIn("command exit 3", out)

    def test_xml_with_an_external_entity_is_refused_not_read(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        p.write("ready.xml", JUNIT_XXE)
        code, out = p.gate("--report", "rep.xml", "--", "sh", "-c", "cp ready.xml rep.xml", "sh", "tests/test_ok.py")
        self.assertEqual(code, 1, out)
        self.assertIn("DOCTYPE", out)
        self.assertNotIn("root:", out)


@unittest.skipUnless(HAVE_PYTEST, "pytest is not installed")
class SlowCase(unittest.TestCase):
    """Row 4: a case above the ceiling is listed; new or changed fails, old only warns."""

    def test_new_slow_case_fails_and_a_higher_ceiling_passes(self):
        p = Project(self)
        p.write("tests/test_slow.py", SLOW_TEST)
        code, out = p.gate("--max-case-s", "0.5", *pytest_cmd("rep.xml", "tests/test_slow.py"))
        self.assertEqual(code, 1, out)
        self.assertIn("test_slow", out)
        self.assertIn("new or changed", out)
        code, out = p.gate("--max-case-s", "5", *pytest_cmd("rep.xml", "tests/test_slow.py"))
        self.assertEqual(code, 0, out)

    def test_old_slow_case_only_warns_and_a_change_makes_it_fail(self):
        p = Project(self)
        p.write("tests/test_slow.py", SLOW_TEST)
        p.git_commit_all()
        code, out = p.gate("--max-case-s", "0.5", *pytest_cmd("rep.xml", "tests/test_slow.py"))
        self.assertEqual(code, 0, out)
        self.assertIn("warning", out)
        self.assertIn("test_slow", out)
        p.write("tests/test_slow.py", SLOW_TEST + "\n# touched\n")
        code, out = p.gate("--max-case-s", "0.5", *pytest_cmd("rep.xml", "tests/test_slow.py"))
        self.assertEqual(code, 1, out)

    def test_profile_limit_beats_the_default_ceiling(self):
        p = Project(self)
        p.write("tests/test_slow.py", SLOW_TEST)
        code, out = p.gate(*pytest_cmd("rep.xml", "tests/test_slow.py"))
        self.assertEqual(code, 0, out)  # default: a quarter of the executor deadline, well above 1.2 s
        p.write(".agent/profile.md", "# Profile\nlimits:\n  test_case_max_s: 0.5\n")
        code, out = p.gate(*pytest_cmd("rep.xml", "tests/test_slow.py"))
        self.assertEqual(code, 1, out)
        self.assertIn("profile", out)

    def test_default_ceiling_is_a_quarter_of_the_jest_deadline(self):
        p = Project(self)
        p.write("tests/a.test.js", "")
        slow = json.loads(json.dumps(JEST_GREEN))
        slow["testResults"][0]["assertionResults"][0]["duration"] = 1500  # 5 s deadline: ceiling 1.25 s
        p.write("ready.json", json.dumps(slow).replace("{ROOT}", p.dir))
        code, out = p.gate("--report", "rep.json", "--", "sh", "-c", "cp ready.json rep.json", "sh", "tests/a.test.js")
        self.assertEqual(code, 1, out)
        self.assertIn("1.25", out)


@unittest.skipUnless(HAVE_PYTEST, "pytest is not installed")
class RepeatUnderLoad(unittest.TestCase):
    """Row 5: N runs with a busy machine, stop at the first failure with the round and the seed."""

    def test_stops_at_the_first_failing_round_with_its_seed(self):
        p = Project(self)
        p.write("tests/test_odd.py", ODD_TEST)
        counter = os.path.join(p.dir, "counter")
        code, out = p.gate("--repeat", "5", "--load", "--seed", "100",
                           *pytest_cmd("rep.xml", "tests/test_odd.py"), env={"COUNTER": counter})
        self.assertEqual(code, 1, out)
        self.assertIn("round 2", out)
        self.assertIn("seed 102", out)
        self.assertIn("stopped", out)
        with open(counter) as f:
            self.assertEqual(f.read(), "2", "ran past the first failure")

    def test_stable_test_passes_every_round_under_load(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        code, out = p.gate("--repeat", "3", "--load", *pytest_cmd("rep.xml", "tests/test_ok.py"))
        self.assertEqual(code, 0, out)
        self.assertIn("3/3 rounds passed", out)
        self.assertIn("load: ", out)

    def test_repeat_still_refuses_a_command_with_no_target(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        code, out = p.gate("--repeat", "3", *pytest_cmd("rep.xml"))
        self.assertEqual(code, 2, out)

    def test_a_round_with_a_stale_report_is_a_failed_round(self):
        p = Project(self)
        p.write("tests/test_ok.py", OK_TEST)
        p.write("rep.xml", '<testsuite name="s" tests="1"><testcase classname="tests.test_ok" name="t" time="0.1"/></testsuite>')
        os.utime(os.path.join(p.dir, "rep.xml"), (1_000_000_000, 1_000_000_000))
        code, out = p.gate("--repeat", "2", "--report", "rep.xml", "--", "true", "tests/test_ok.py")
        self.assertEqual(code, 1, out)
        self.assertIn("round 1", out)


class Usage(unittest.TestCase):
    def test_usage_errors(self):
        p = Project(self)
        for args in ([], ["--report", "r.xml"], ["--report", "r.xml", "--"], ["--repeat", "0", "--report", "r.xml", "--", "true"],
                     ["--max-case-s", "-1", "--report", "r.xml", "--", "true", "."], ["--", "true"]):
            with self.subTest(args=args):
                code, out = p.gate(*args)
                self.assertEqual(code, 2, out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
