#!/usr/bin/env python3
"""Tests of scripts/area_test.py with fake executors (a small Python script that writes a JUnit or Jest report):
nothing here needs pytest, jest, vitest or node. Real executors: test_area_test_real.py.

One test per finding of the review of the first design: the script guesses nothing (target, executor,
ceiling, what is new), the report is deleted before the run, and nothing outlives the script.

Run: python3 -I core/quality/tdd/tests/test_area_test.py
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.environ.get("AREA_TEST_SCRIPT") or os.path.join(os.path.dirname(HERE), "scripts", "area_test.py")
SKILL = os.path.join(os.path.dirname(HERE), "SKILL.md")

FAKE = textwrap.dedent('''\
    import json, os, sys, time
    a = sys.argv[1:]
    opt = {"--case": [], "--drop": []}
    files = []
    i = 0
    while i < len(a):
        if a[i] in ("--no-paths", "--suitefail", "--jest"):
            opt[a[i]] = True
        elif a[i].startswith("--"):
            i += 1
            (opt[a[i - 1]].append(a[i]) if a[i - 1] in ("--case", "--drop") else opt.__setitem__(a[i - 1], a[i]))
        else:
            files.append(a[i])
        i += 1
    if "--argv-out" in opt:
        json.dump(sys.argv[1:], open(opt["--argv-out"], "w"))
    if "--seed-out" in opt:
        open(opt["--seed-out"], "a").write(os.environ.get("AREA_TEST_SEED", "none") + "\\n")
    if "--pidfile" in opt:
        open(opt["--pidfile"], "w").write(str(os.getpid()))
    if "--count-load" in opt:
        mark, found = "area-test-load-%d" % os.getppid(), []
        for p in os.listdir("/proc"):
            try:
                if p.isdigit() and mark in open("/proc/%s/cmdline" % p).read():
                    found.append(open("/proc/%s/stat" % p).read().rsplit(")", 1)[1].split()[16])
            except OSError:
                pass
        open(opt["--count-load"], "w").write(json.dumps([len(found), found]))
    if "--sleep" in opt:
        time.sleep(float(opt["--sleep"]))
    cases = [c.split(":") for c in opt["--case"]] or [["adds", "0.01", "passed"]]
    shown = [f for f in files if f not in opt["--drop"]]
    rep = opt.get("--report")
    if rep and opt.get("--jest"):
        res = [{"name": os.path.abspath(f), "status": "failed" if opt.get("--suitefail") else "passed",
                "assertionResults": [{"fullName": n, "title": n, "status": s, "duration": float(t) * 1000}
                                     for n, t, s in cases]} for f in shown]
        json.dump({"success": not opt.get("--suitefail"), "numFailedTestSuites": 1 if opt.get("--suitefail") else 0,
                   "testResults": res}, open(rep, "w"))
    elif rep:
        out = ["<testsuites>"]
        for f in shown:
            out.append('<testsuite name="GET /users">')
            for n, t, s in cases:
                fa = "" if opt.get("--no-paths") else ' file="%s"' % f
                body = {"failed": "<failure/>", "skipped": "<skipped/>"}.get(s, "")
                out.append('<testcase name="%s" time="%s"%s>%s</testcase>' % (n, t, fa, body))
            out.append("</testsuite>")
        out.append("</testsuites>")
        open(rep, "w").write("".join(out))
    sys.exit(int(opt.get("--exit", 0)))
    ''')


class Project:
    def __init__(self, case):
        self.dir = tempfile.mkdtemp(prefix="area-test-")
        case.addCleanup(shutil.rmtree, self.dir, True)
        self.write("fake_runner.py", FAKE)
        self.write("tests/a.test.js", "")
        self.write("tests/b.test.js", "")

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def write_bytes(self, rel, raw):
        with open(os.path.join(self.dir, rel), "wb") as f:
            f.write(raw)

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args], cwd=self.dir,
                       check=True, capture_output=True)

    def commit_all(self, msg):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)

    def popen(self, *args):
        return subprocess.Popen([sys.executable, SCRIPT, "run", *args], cwd=self.dir, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)

    def gate(self, *args):
        r = subprocess.run([sys.executable, SCRIPT, "run", *args], cwd=self.dir, capture_output=True, text=True,
                           timeout=60)
        return r.returncode, r.stdout + r.stderr

    def run(self, files, fake=(), gate=(), report="rep.xml"):
        """The gate with the fake executor; the report path goes to both."""
        return self.gate(*(["--files", *files] if files else []), "--report", report, *gate, "--",
                         sys.executable, "fake_runner.py", "--report", report, *fake)


def slurp(path, mode="r"):
    with open(path, mode) as f:
        return f.read()


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    with open(f"/proc/{pid}/stat") as f:
        return f.read().rsplit(")", 1)[1].split()[0] != "Z"


class Target(unittest.TestCase):
    """the agent names the files; no word of the command is read as a target."""

    def test_no_files_is_refused_even_when_the_command_holds_files_and_a_report(self):
        p = Project(self)
        code, out = p.run([], fake=["tests/a.test.js"])
        self.assertEqual(code, 2, out)
        self.assertIn("no target", out)
        p.write("rep.xml", "<testsuites/>")  # a report on disk is not a target
        self.assertEqual(p.run([], fake=["--exit", "0"])[0], 2)

    def test_files_must_exist_and_be_test_files(self):
        p = Project(self)
        p.write("src/split.js", "")
        for files in (["tests/gone.test.js"], ["src/split.js"], ["tests"]):
            with self.subTest(files=files):
                self.assertEqual(p.run(files)[0], 2)

    def test_all_runs_everything_only_with_a_reason(self):
        p = Project(self)
        for reason, want in (("", 2), ("whole suite once, at the gate", 0)):
            with self.subTest(reason=reason):
                code, out = p.gate("--all", reason, "--report", "rep.xml", "--", sys.executable, "fake_runner.py",
                                   "--report", "rep.xml", "tests/a.test.js")
                self.assertEqual(code, want, out)
        self.assertIn("on purpose", out)

    def test_files_go_to_the_end_of_the_command(self):
        p = Project(self)
        argv = os.path.join(p.dir, "argv.json")
        code, out = p.run(["tests/a.test.js", "tests/b.test.js"], fake=["--argv-out", argv])
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(slurp(argv))[-2:], ["tests/a.test.js", "tests/b.test.js"])


class FalseGreen(unittest.TestCase):
    """a green counts only when the report proves it."""

    def test_green_with_paths(self):
        p = Project(self)
        self.assertEqual(p.run(["tests/a.test.js", "tests/b.test.js"])[0], 0)

    def test_report_is_deleted_before_the_run(self):
        p = Project(self)
        p.write("rep.xml", '<testsuite><testcase name="t" file="tests/a.test.js" time="0.1"/></testsuite>')
        code, out = p.gate("--files", "tests/a.test.js", "--report", "rep.xml", "--", "true")
        self.assertEqual(code, 1, out)
        self.assertIn("report not found", out)

    def test_a_requested_file_that_did_not_run(self):
        p = Project(self)
        code, out = p.run(["tests/a.test.js", "tests/b.test.js"], fake=["--drop", "tests/b.test.js"])
        self.assertEqual(code, 1, out)
        self.assertIn("not checked: tests/b.test.js", out)

    def test_same_file_name_in_another_folder_is_another_file(self):
        p = Project(self)
        p.write("x/route.test.js", "")
        p.write("y/route.test.js", "")
        code, out = p.run(["x/route.test.js", "y/route.test.js"], fake=["--drop", "y/route.test.js"])
        self.assertEqual(code, 1, out)
        self.assertIn("y/route.test.js", out)

    def test_no_test_ran_and_failed_case_and_lost_exit_code(self):
        p = Project(self)
        for fake, words in ((["--case", "t:0.1:skipped"], "no test ran"), (["--case", "t:0.1:failed"], "failed"),
                            (["--exit", "3"], "command exit 3")):
            with self.subTest(fake=fake):
                code, out = p.run(["tests/a.test.js"], fake=fake)
                self.assertEqual(code, 1, out)
                self.assertIn(words, out)

    def test_jest_suite_that_failed_after_all_tests_passed(self):
        p = Project(self)
        code, out = p.run(["tests/a.test.js"], fake=["--jest", "--suitefail"], report="rep.json")
        self.assertEqual(code, 1, out)
        self.assertEqual(p.run(["tests/a.test.js"], fake=["--jest"], report="rep.json")[0], 0)

    def test_report_without_paths_is_not_checked_unless_said(self):
        p = Project(self)
        code, out = p.run(["tests/a.test.js"], fake=["--no-paths"])
        self.assertEqual(code, 1, out)
        self.assertIn("not checked: tests/a.test.js", out)
        code, out = p.run(["tests/a.test.js"], fake=["--no-paths"], gate=["--report-has-no-paths", "runner omits file"])
        self.assertEqual(code, 0, out)

    def test_a_slash_or_a_dot_in_a_suite_title_is_not_a_path(self):
        p = Project(self)  # the fake names its suite "GET /users"
        code, out = p.run(["tests/a.test.js"], fake=["--no-paths"], gate=["--report-has-no-paths", "x"])
        self.assertEqual(code, 0, out)

    def test_xml_with_an_entity_or_utf16_is_refused(self):
        p = Project(self)
        for raw in ('<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]><testsuites/>'.encode(),
                    "<testsuites/>".encode("utf-16")):
            with self.subTest(raw=raw[:12]):
                p.write_bytes("ready", raw)
                code, out = p.gate("--files", "tests/a.test.js", "--report", "rep.xml", "--", "sh", "-c", "cp ready rep.xml")
                self.assertEqual(code, 1, out)
                self.assertIn("refused", out)

    def test_no_report_checks_target_and_exit_code_and_says_so(self):
        p = Project(self)
        for rc, want in ("0", 0), ("4", 1):
            with self.subTest(rc=rc):
                code, out = p.gate("--files", "tests/a.test.js", "--no-report", "plain script", "--", sys.executable,
                                   "fake_runner.py", "--exit", rc)
                self.assertEqual(code, want, out)
                self.assertIn("no report (plain script)", out)
        self.assertEqual(p.gate("--files", "tests/a.test.js", "--", "true")[0], 2)  # neither report nor reason


class SlowCase(unittest.TestCase):
    """ceiling from the flag, the profile or 5 s; new means created or changed since the merge-base."""

    SLOW = ["--case", "slow:2:passed"]

    def test_ceiling_flag_profile_and_default(self):
        p = Project(self)
        self.assertEqual(p.run(["tests/a.test.js"], fake=self.SLOW)[:1], (0,))  # default 5 s, no base: warns only
        code, out = p.run(["tests/a.test.js"], fake=self.SLOW, gate=["--max-case-s", "0.5"])
        self.assertEqual(code, 0, out)
        self.assertIn("warning: slow case (no --base)", out)
        p.write(".agent/profile.md", "# Profile\nlimits:\n  test_case_max_s: 0.5\n")
        self.assertIn("limits.test_case_max_s", p.run(["tests/a.test.js"], fake=self.SLOW)[1])

    def test_a_new_slow_case_fails_an_old_one_warns_and_the_moved_base_does_not_matter(self):
        p = Project(self)
        p.git("init", "-q", "-b", "main")
        p.commit_all("base")
        p.git("checkout", "-q", "-b", "feature")
        p.write("tests/c.test.js", "")
        p.write("src/split.js", "x")
        p.commit_all("feature")
        p.git("checkout", "-q", "main")
        p.write("tests/a.test.js", "// changed on main")  # the base moves on after the branch left it
        p.commit_all("main moves")
        p.git("checkout", "-q", "feature")
        slow = ["--max-case-s", "0.5", "--base", "main"]
        code, out = p.run(["tests/a.test.js"], fake=self.SLOW, gate=slow)  # a.test.js untouched since the merge-base
        self.assertEqual(code, 0, out)
        self.assertIn("old file", out)
        code, out = p.run(["tests/c.test.js"], fake=self.SLOW, gate=slow)  # created on the branch
        self.assertEqual(code, 1, out)
        self.assertIn("created or changed since main", out)

    def test_base_that_does_not_exist_is_a_usage_error(self):
        p = Project(self)
        p.git("init", "-q", "-b", "main")
        p.commit_all("base")
        self.assertEqual(p.run(["tests/a.test.js"], fake=self.SLOW, gate=["--base", "nope"])[0], 2)


class Rounds(unittest.TestCase):
    """repeat under load, stop at the first failure, nothing left behind."""

    def test_stops_at_the_first_failing_round_with_its_seed(self):
        p = Project(self)
        seeds = os.path.join(p.dir, "seeds")
        flag = os.path.join(p.dir, "flag")
        code, out = p.gate("--files", "tests/a.test.js", "--report", "rep.xml", "--repeat", "5", "--seed", "100", "--",
                           "sh", "-c", f'echo "$AREA_TEST_SEED" >> {seeds}; n=$(wc -l < {seeds}); '
                           f'[ "$n" -ne 2 ] && exec "$@" || exit 7', "sh", sys.executable, "fake_runner.py",
                           "--report", "rep.xml")
        self.assertEqual(code, 1, out)
        self.assertIn("round 2 of 5 failed, seed 102", out)
        self.assertEqual(slurp(seeds).split(), ["101", "102"])

    def test_stable_rounds_pass(self):
        p = Project(self)
        code, out = p.run(["tests/a.test.js"], gate=["--repeat", "3"])
        self.assertEqual((code, "3/3 rounds passed" in out), (0, True), out)

    def test_load_is_one_busy_process_per_core_at_normal_priority(self):
        p = Project(self)
        out_file = os.path.join(p.dir, "load.json")
        code, out = p.run(["tests/a.test.js"], fake=["--count-load", out_file, "--sleep", "0.3"], gate=["--load"])
        self.assertEqual(code, 0, out)
        count, nice = json.loads(slurp(out_file))
        self.assertEqual(count, os.cpu_count())
        self.assertEqual(set(nice), {"0"})

    def stop_and_check(self, sig, *gate):
        p = Project(self)
        pidfile = os.path.join(p.dir, "pid")
        proc = p.popen("--files", "tests/a.test.js", "--report", "rep.xml", *gate, "--", sys.executable,
                       "fake_runner.py", "--report", "rep.xml", "--pidfile", pidfile, "--sleep", "30")
        self.addCleanup(proc.kill)
        for _ in range(100):
            if os.path.exists(pidfile) and slurp(pidfile):
                break
            time.sleep(0.05)
        marker = f"area-test-load-{proc.pid}"
        child = int(slurp(pidfile))
        os.kill(proc.pid, sig)
        proc.wait(timeout=20)
        time.sleep(0.5)
        left = [d for d in os.listdir("/proc") if d.isdigit() and os.path.exists(f"/proc/{d}/cmdline")
                and marker in slurp(f"/proc/{d}/cmdline")]
        self.assertFalse(alive(child), "the test command is still running")
        self.assertEqual(left, [], "busy processes left behind")

    def test_nothing_outlives_a_terminated_script(self):
        self.stop_and_check(signal.SIGTERM, "--load", "--repeat", "2")

    def test_nothing_outlives_a_script_killed_by_force(self):
        self.stop_and_check(signal.SIGKILL, "--load")

    def test_the_deadline_kills_the_command_of_the_round(self):
        p = Project(self)
        pidfile = os.path.join(p.dir, "pid")
        code, out = p.run(["tests/a.test.js"], fake=["--pidfile", pidfile, "--sleep", "30"],
                          gate=["--deadline", "0.03", "--repeat", "2"])
        self.assertEqual(code, 1, out)
        self.assertIn("(deadline)", out)
        time.sleep(0.3)
        self.assertFalse(alive(int(slurp(pidfile))))


class Usage(unittest.TestCase):
    def test_usage_errors_and_help(self):
        p = Project(self)
        for args in ([], ["--files", "tests/a.test.js", "--report", "r.xml"], ["--report", "r.xml", "--", "true"],
                     ["--files", "tests/a.test.js", "--report", "r.xml", "--repeat", "0", "--", "true"],
                     ["--files", "tests/a.test.js", "--report", "r.xml", "--bogus", "--", "true"]):
            with self.subTest(args=args):
                self.assertEqual(p.gate(*args)[0], 2)
        r = subprocess.run([sys.executable, SCRIPT, "--help"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("--files", r.stdout)


class SkillText(unittest.TestCase):
    """the flaky command in the skill carries the path that tools/test-install.sh requires."""

    def test_skill_cites_flaky_sh_with_its_path(self):
        with open(SKILL, encoding="utf-8") as f:
            text = f.read()
        self.assertIn('"$SKILLS_DIR/tdd/scripts/flaky.sh"', text)
        self.assertIn('"$SKILLS_DIR/tdd/scripts/area_test.py"', text)


if __name__ == "__main__":
    unittest.main(verbosity=1)
