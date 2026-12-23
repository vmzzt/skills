#!/usr/bin/env python3
"""Tests of scripts/area_test.py with fake executors (a small Python script that writes a JUnit or Jest report):
nothing here needs pytest, jest, vitest or node. Real executors: test_area_test_real.py.

One test per finding of the reviews: the script guesses nothing (target, executor, ceiling, what is new), the
report must hold exactly the files asked for, and nothing outlives the script. Every process a test opens runs
inside its throwaway project, and the cleanup of the project kills what is left there, also after a failure.

Run: python3 -I core/quality/tdd/tests/test_area_test.py
"""
import contextlib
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
        gate = open("/proc/%d/stat" % os.getppid()).read().rsplit(")", 1)[1].split()[1]  # fake, guard, gate
        mark, found = "area-test-load-" + gate, []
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
                fa = "" if opt.get("--no-paths") else ' file="%s"' % opt.get("--loc", f)
                fa = ' classname="%s"' % opt["--classname"] if "--classname" in opt else fa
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
        case.addCleanup(self.sweep)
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

    def living(self):
        """Command lines of the processes that run inside this project, by pid (a zombie has no folder)."""
        found = {}
        for d in filter(str.isdigit, os.listdir("/proc")):
            try:
                if (os.readlink(f"/proc/{d}/cwd") + "/").startswith(os.path.realpath(self.dir) + "/"):
                    found[int(d)] = slurp(f"/proc/{d}/cmdline").replace("\0", " ")
            except OSError:
                pass
        return found

    def left_after(self, seconds):
        """What is still alive once everything had that long to end."""
        end = time.monotonic() + seconds
        while self.living() and time.monotonic() < end:
            time.sleep(0.05)
        return self.living()

    def sweep(self):
        while self.living():
            for pid in self.living():
                with contextlib.suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
            time.sleep(0.05)

    def popen(self, *args):
        return subprocess.Popen([sys.executable, SCRIPT, "run", *args], cwd=self.dir, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)

    def gate(self, *args, cwd="."):
        r = subprocess.run([sys.executable, SCRIPT, "run", *args], cwd=os.path.join(self.dir, cwd),
                           capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout + r.stderr

    def run(self, files, fake=(), gate=(), report="rep.xml", cwd="."):
        """The gate with the fake executor; the report path goes to both."""
        return self.gate(*(["--files", *files] if files else []), "--report", report, *gate, "--", sys.executable,
                         os.path.join(self.dir, "fake_runner.py"), "--report", report, *fake, cwd=cwd)


def slurp(path, mode="r"):
    with open(path, mode) as f:
        return f.read()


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
        self.assertEqual(code, 2, out)
        self.assertIn("report not found", out)
        self.assertIn("--junit-xml", out)  # says which option of the runner writes one
        code, out = p.gate("--files", "tests/a.test.js", "--report", "rep.xml", "--", "false")
        self.assertEqual(code, 1, out)  # the command failed: red, whatever the report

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

    def test_no_report_is_never_green(self):
        """cargo reads the appended path as a name filter and runs 0 tests; python3 runs only the first script."""
        p = Project(self)
        for extra in ([], ["--no-report", "cargo test writes no junit"]):
            with self.subTest(extra=extra):
                code, out = p.gate("--files", "tests/a.test.js", *extra, "--", "true")
                self.assertEqual(code, 2, out)
        code, out = p.gate("--files", "tests/a.test.js", "--", "true")
        for words in ("--junit-xml", "--outputFile", "--test-reporter=junit", "cargo test"):
            self.assertIn(words, out)

    def test_a_file_that_ran_without_being_asked(self):
        """an option that takes a list swallows the appended file, or the script already has a glob: all ran."""
        p = Project(self)
        for kind, report in (([], "rep.xml"), (["--jest"], "rep.json")):
            with self.subTest(kind=kind):
                code, out = p.run(["tests/a.test.js"], fake=[*kind, "tests/b.test.js"], report=report)
                self.assertEqual(code, 1, out)
                self.assertIn("ran without being asked: tests/b.test.js", out)
                for way in ("jest --runTestsByPath", "vitest", "--dir", "--exclude"):   # vitest has no exact path option
                    self.assertIn(way, out)
        code, out = p.run(["tests/a.test.js"], fake=["tests/not-on-disk.test.js"])
        self.assertEqual(code, 1, out)  # a location that names no file is not a file that was asked for
        self.assertIn("name no file", out)
        code, out = p.run(["tests/a.test.js"], fake=["tests/b.test.js"], gate=["--report-has-no-paths", "x"])
        self.assertEqual(code, 1, out)  # the reason does not hide a path the report does give

    def test_the_same_path_under_another_folder_is_another_file(self):
        p = Project(self)
        p.git("init", "-q")
        for f in ("packages/api/tests/a.test.js", "src/x/route.test.js", "src/y/route.test.js"):
            p.write(f, "")
        for asked, ran, cwd in (("tests/a.test.js", "packages/api/tests/a.test.js", "."),
                                ("route.test.js", "../y/route.test.js", "src/x")):
            for kind, report in (([], "rep.xml"), (["--jest"], "rep.json")):
                with self.subTest(asked=asked, kind=kind):
                    code, out = p.run([asked], fake=[*kind, "--drop", asked, ran], report=report, cwd=cwd)
                    self.assertEqual(code, 1, out)
                    self.assertIn("not checked: ", out)

    def test_relative_path_that_names_two_files_is_not_checked_until_its_root_is_given(self):
        p = Project(self)
        p.git("init", "-q")
        p.write("api/tests/a.test.js", "")
        for root, want in (([], 1), (["--report-root", ".."], 1), (["--report-root", "."], 0)):
            with self.subTest(root=root):
                code, out = p.run(["tests/a.test.js"], gate=root, cwd="api")
                self.assertEqual(code, want, out)

    def test_module_name_of_pytest_from_the_root_or_from_a_subfolder(self):
        p = Project(self)
        p.git("init", "-q")
        p.write("api/tests/test_x.py", "")
        for asked, cwd in (("api/tests/test_x.py", "."), ("tests/test_x.py", "api")):
            for name, want in (("api.tests.test_x", 0), ("api.tests.test_x.TestPay", 0), ("api.tests.test_y", 1)):
                with self.subTest(cwd=cwd, name=name):
                    code, out = p.run([asked], fake=["--classname", name], cwd=cwd)
                    self.assertEqual(code, want, out)

    def test_a_tracked_file_or_a_test_is_never_deleted_as_the_report(self):
        p = Project(self)
        p.git("init", "-q")
        p.write("kept.json", "{}")
        p.commit_all("base")
        p.write("tests/new.test.js", "")
        for report in ("kept.json", "tests/new.test.js", "tests"):
            with self.subTest(report=report):
                self.assertEqual(p.run(["tests/new.test.js"], report=report)[0], 2)
                self.assertTrue(os.path.exists(os.path.join(p.dir, report)))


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

    def test_new_slow_case_in_a_subfolder_with_space_and_accent_and_with_all(self):
        p = Project(self)
        p.git("init", "-q", "-b", "main")
        p.commit_all("base")
        p.git("checkout", "-q", "-b", "feature")
        p.write("api/tests/a\u00e7\u00e3o nova.test.js", "")
        p.commit_all("feature")
        p.write("api/tests/untracked.test.js", "")
        slow = ["--max-case-s", "0.5", "--base", "main"]
        for name in ("tests/a\u00e7\u00e3o nova.test.js", "tests/untracked.test.js"):
            for cwd, f in ((".", "api/" + name), ("api", name)):
                for target, fake in ((["--files", f], []), (["--all", "once"], [f])):
                    with self.subTest(f=f, target=target[0]):
                        code, out = p.run([], fake=[*self.SLOW, *fake], gate=[*slow, *target], cwd=cwd)
                        self.assertEqual(code, 1, out)
                        self.assertIn("created or changed since main", out)
        code, out = p.run([], fake=[*self.SLOW, "--no-paths", "x"], gate=[*slow, "--all", "once"])
        self.assertEqual(code, 1, out)  # the report does not say which file is slow, and there are new test files
        code, out = p.run([], fake=[*self.SLOW, "tests/a.test.js"], gate=[*slow, "--all", "once"])
        self.assertEqual(code, 0, out)  # an old file only warns, also with --all

    def test_a_long_limits_block_is_read_at_once(self):
        p = Project(self)
        p.write(".agent/profile.md", "limits:\n" + "".join(f"  key_{n}: {n}\n" for n in range(60)))
        start = time.monotonic()
        self.assertEqual(p.run(["tests/a.test.js"])[0], 0)
        self.assertLess(time.monotonic() - start, 20)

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

    def test_load_is_one_busy_process_per_core_at_the_priority_of_the_caller(self):
        p = Project(self)
        out_file = os.path.join(p.dir, "load.json")
        code, out = p.run(["tests/a.test.js"], fake=["--count-load", out_file, "--sleep", "0.3"], gate=["--load"])
        self.assertEqual(code, 0, out)
        count, nice = json.loads(slurp(out_file))
        self.assertEqual(count, os.cpu_count())
        self.assertEqual(set(nice), {str(os.nice(0))})

    def test_nothing_outlives_a_stopped_script_not_even_the_child_of_a_child(self):
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT, signal.SIGKILL):
            with self.subTest(sig=sig.name):
                p = Project(self)
                pidfile = os.path.join(p.dir, "pid")  # like npx: sh waits for the runner, it does not become it
                proc = p.popen("--files", "tests/a.test.js", "--report", "rep.xml", "--load", "--repeat", "2", "--",
                               "sh", "-c", '"$@"; exit $?', "sh", sys.executable, "fake_runner.py", "--report", "rep.xml",
                               "--pidfile", pidfile, "--sleep", "30")
                self.addCleanup(proc.wait)
                self.addCleanup(proc.kill)
                end = time.monotonic() + 20
                while not (os.path.exists(pidfile) and slurp(pidfile)) and time.monotonic() < end:
                    time.sleep(0.05)
                self.assertIn(int(slurp(pidfile)), p.living())
                proc.send_signal(sig)
                self.assertNotEqual(proc.wait(timeout=20), 0)
                self.assertEqual(p.left_after(3), {})

    def test_nothing_outlives_a_script_killed_while_it_starts(self):
        """AREA_TEST_KILLS=160 for the full proof; the kill sweeps the first moments after the first child."""
        p = Project(self)
        for n in range(int(os.environ.get("AREA_TEST_KILLS", "24"))):
            proc = p.popen("--files", "tests/a.test.js", "--report", "rep.xml", "--load", "--",
                           "sh", "-c", "sleep 30")
            try:
                while proc.poll() is None and not slurp(f"/proc/{proc.pid}/task/{proc.pid}/children"):
                    pass
                time.sleep((n % 16) * 0.001)
            finally:
                proc.kill()
                proc.wait()
        self.assertEqual(p.left_after(3), {})

    def test_load_ends_by_itself_at_the_deadline_of_the_round(self):
        p = Project(self)
        proc = p.popen("--files", "tests/a.test.js", "--report", "rep.xml", "--load", "--deadline", "0.07", "--",
                       "sh", "-c", "sleep 30")
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        def loops():
            return [c for c in p.living().values() if "area-test-load" in c]
        end = time.monotonic() + 20
        while len(loops()) < os.cpu_count() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertEqual(len(loops()), os.cpu_count())
        proc.send_signal(signal.SIGSTOP)  # the script is alive and can clean nothing
        end = time.monotonic() + 12
        while loops() and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(loops(), [])

    def test_the_deadline_kills_the_command_of_the_round(self):
        p = Project(self)
        pidfile = os.path.join(p.dir, "pid")
        code, out = p.run(["tests/a.test.js"], fake=["--pidfile", pidfile, "--sleep", "30"],
                          gate=["--deadline", "0.03", "--repeat", "2"])
        self.assertEqual(code, 1, out)
        self.assertIn("(deadline)", out)
        self.assertEqual(p.left_after(3), {})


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
        self.assertIn("--junit-xml", r.stdout)  # the skill sends the reader here for the report option


class SkillText(unittest.TestCase):
    """the flaky command in the skill carries the path that tools/test-install.sh requires."""

    def test_skill_cites_flaky_sh_with_its_path(self):
        with open(SKILL, encoding="utf-8") as f:
            text = f.read()
        self.assertIn('"$SKILLS_DIR/tdd/scripts/flaky.sh"', text)
        self.assertIn('"$SKILLS_DIR/tdd/scripts/area_test.py"', text)

    def test_a_run_under_load_enters_by_the_door_of_heavy_commands(self):
        """Audit of 22/12: one busy process per core, and two agents had no queue between them."""
        folder, seen = os.path.dirname(SKILL), 0
        for path in [SKILL, *(os.path.join(folder, "references", n) for n in sorted(os.listdir(os.path.join(folder, "references"))))]:
            for line in slurp(path).splitlines():
                if "area_test.py" in line and " run " in line and "--load" in line:
                    seen += 1
                    self.assertIn("heavy_run.py", line.split("area_test.py")[0], os.path.basename(path))
        self.assertGreater(seen, 0)
        self.assertIn("no `heavy_run.py`: one at a time", " ".join(slurp(SKILL).split()))

    @unittest.skipUnless(shutil.which("flock"), "flock: heavy_run.py needs it")
    def test_the_command_of_the_skill_runs_as_written(self):
        command = next(x for x in slurp(SKILL).splitlines() if "heavy_run.py" in x and "--load" in x)
        command = command[command.index('"$SKILLS_DIR'):command.rindex("`")].replace("--repeat 30", "--repeat 2")
        with tempfile.TemporaryDirectory() as d:
            p, core = Project(self), os.path.dirname(os.path.dirname(os.path.dirname(SKILL)))
            for skill in ("quality/tdd", "workflow/plan-and-execute"):
                os.symlink(os.path.join(core, skill), os.path.join(d, os.path.basename(skill)))
            p.git("init", "-q", "-b", "main")
            p.commit_all("base")
            p.git("init", "-q", "--bare", os.path.join(d, "origin.git"))
            p.git("remote", "add", "origin", os.path.join(d, "origin.git"))
            p.git("push", "-q", "-u", "origin", "main")
            report = os.path.join(d, "rep.xml")
            for name, value in (("<test>", "a"), ("<wt>", p.dir), ("<base>", "main"), ("<test file>", "tests/a.test.js"),
                                ("<report>", report), ("<test command>", f"{sys.executable} fake_runner.py --report {report}")):
                self.assertIn(name, command)
                command = command.replace(name, value)
            r = subprocess.run(["bash", "-c", command], cwd=p.dir, capture_output=True, text=True,
                               env=dict(os.environ, SKILLS_DIR=d, SKILLS_STATE_DIR=os.path.join(d, "state")))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("2/2 rounds passed", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
