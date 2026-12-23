#!/usr/bin/env python3
"""Gate of an area test run. The agent names the files; the script guesses nothing.
  area_test.py run --files <test file>... --report <junit.xml|jest.json> [--base REF] [--max-case-s N]
                   [--deadline MIN] [--repeat N] [--load] [--seed S] [--report-root DIR] -- <command>
  --all "<reason>" replaces --files and runs everything; --report-has-no-paths "<why>" is for a runner that writes
  no file path; --report-root is the folder its relative paths start from (else: this one or a parent in the repository).

The files go to the end of <command>. Exit 2: no --files and no --all, or no report. Exit 1: the command failed, no test
ran, a suite did not run, the files of the report are not exactly --files (compared by real path), a case over the ceiling
(--max-case-s, else limits.test_case_max_s of .agent/profile.md, else 5 s) is in a file created or changed since the
merge-base of --base (without --base it only warns), or a round failed. --repeat N runs N rounds (--load: one busy process
per core), stops at the first failure and prints its seed (AREA_TEST_SEED = --seed + round). The command and the load die
with the script, SIGKILL included; only a process that leaves the group of the command (setsid) can outlive it.
"""
import argparse
import contextlib
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import xml.etree.ElementTree as ET

TEST_NAME = re.compile(r"(^|[/._-])(tests?|specs?|e2e)([/._-]|$)|__tests__", re.I)
HOW = """a green needs a report, and the runner writes it at the path of --report <file>:
  pytest --junit-xml=<file> | jest --json --outputFile=<file> | vitest run --reporter=junit --outputFile=<file>
  node --test --test-reporter=junit --test-reporter-destination=<file>
  no such option (cargo test, a plain script): run it without area_test.py, one target at a time, and read its count"""
# Both end by themselves when the script (argv 1) is no longer their parent, so no kill of it leaves one behind.
GUARD = """import os, subprocess, sys
try:
    p = subprocess.Popen(sys.argv[2:])
except OSError as e:
    sys.exit(f"area_test: {e}")
while os.getppid() == int(sys.argv[1]):
    try:
        rc = p.wait(timeout=0.05)
        sys.exit(rc if rc >= 0 else 128 - rc)
    except subprocess.TimeoutExpired:
        pass
os.killpg(0, 9)"""
LOAD = """import os, sys, time
end = time.monotonic() + float(sys.argv[2])
while os.getppid() == int(sys.argv[1]) and time.monotonic() < end:
    for _ in range(20000): pass"""


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, "_seen_" + self.dest, False):
            parser.error(f"{option_string} given more than once")
        if isinstance(values, float) and (values != values or abs(values) == float("inf")):
            parser.error(f"{option_string} must be a finite number, got {values}")
        setattr(namespace, "_seen_" + self.dest, True)
        setattr(namespace, self.dest, values)


class OnceParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)
        for name in (None, "store"):
            self.register("action", name, Once)


def die(msg):
    print(f"area_test: {msg}", file=sys.stderr)
    sys.exit(2)


def git(*args):
    r = subprocess.run(["git", *args], capture_output=True)
    return os.fsdecode(r.stdout) if r.returncode == 0 else ""


def parse_args(argv):
    cut = argv.index("--") if "--" in argv else len(argv)
    p = OnceParser(prog="area_test.py", description=__doc__, epilog=HOW, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["run"])
    p.add_argument("--files", nargs="+")
    for name in ("all", "report", "report-has-no-paths", "report-root", "base"):
        p.add_argument("--" + name)
    for name, kind, default in (("max-case-s", float, None), ("deadline", float, 30.0), ("repeat", int, 1), ("seed", int, None)):
        p.add_argument("--" + name, type=kind, default=default)
    p.add_argument("--load", action="store_true")
    a = p.parse_args(argv[:cut])
    a.command = argv[cut + 1:]
    if not a.command or not a.report:
        die("give a command after --" if not a.command else HOW)
    if a.repeat < 1 or a.deadline <= 0 or (a.max_case_s or 0) < 0:
        die("--repeat must be at least 1, --deadline above 0, --max-case-s not negative")
    if bool(a.files) == (a.all is not None) or (a.all is not None and not a.all.strip()):
        die("no target: name the test files with --files, or run everything on purpose with --all \"<reason>\"")
    here, top = (os.path.realpath(d) for d in (a.report_root or ".", git("rev-parse", "--show-toplevel").rstrip("\n")))
    for f in a.files or []:
        if not os.path.isfile(f) or not TEST_NAME.search(os.path.relpath(os.path.realpath(f), top)):
            die(f"not an existing test file (test, spec or e2e in its path): {f}")
    a.wanted, a.changed = {os.path.realpath(f) for f in a.files or []}, set()
    if os.path.isdir(a.report) or os.path.realpath(a.report) in a.wanted or git("ls-files", "--", a.report):
        die(f"--report is deleted before the run, and this is a folder, a test or a tracked file: {a.report}")
    a.roots = [here, *(str(d) for d in pathlib.Path(here).parents if d.is_relative_to(top) and not a.report_root)]
    if a.base:
        mb = git("merge-base", a.base, "HEAD").strip() or die(f"--base {a.base}: no merge-base with HEAD")
        names = git("-C", top, "diff", "--name-only", "-z", mb)
        names += git("-C", top, "ls-files", "-z", "--others", "--exclude-standard")
        a.changed = {os.path.realpath(os.path.join(top, n)) for n in names.split("\0") if n}
    prof = os.path.join(top, ".agent", "profile.md")
    text = open(prof, encoding="utf-8").read() if os.path.isfile(prof) else ""
    m = re.search(r"^limits:[ \t]*\n(?:[ \t].*\n)*?[ \t]+test_case_max_s:\s*(\d+(?:\.\d+)?)", text, re.M)
    a.limit, a.why = (float(m[1]), f"limits.test_case_max_s of {prof}") if m else (5.0, "default")
    if a.max_case_s is not None:
        a.limit, a.why = a.max_case_s, "--max-case-s"
    return a


def spawn(code, *args, env=None):
    """A small watcher of this process, in its own process group."""
    return subprocess.Popen([sys.executable, "-I", "-c", code, str(os.getpid()), *args], env=env, start_new_session=True)


def resolve(loc, roots):
    """The real file that a location of the report names (path or pytest module); None: no file, or two of them."""
    parts = loc.split(".") if "/" not in loc else []
    names = [loc] + ["/".join(parts[:n]) + ".py" for n in range(len(parts), 0, -1)]
    found = [next((os.path.join(r, n) for n in names if os.path.isfile(os.path.join(r, n))), None) for r in roots]
    found = {os.path.realpath(f) for f in found if f}
    return found.pop() if len(found) == 1 else None


def read_report(path):
    """(cases, failures): case = (location, name, seconds, status)."""
    raw = open(path, "rb").read()
    if b"\x00" in raw:
        raise ValueError("report refused: not UTF-8")
    cases, fails = [], []
    if raw.lstrip()[:1] == b"{":
        data = json.loads(raw)
        if data.get("success") is False or data.get("numFailedTestSuites"):
            fails.append("the report says success=false or a failed suite")
        for s in data.get("testResults") or []:
            loc = str(s.get("name", ""))
            if not s.get("assertionResults") and s.get("status") == "failed":
                fails.append(f"suite did not run: {loc}")
            for t in s.get("assertionResults") or []:
                st = {"passed": "passed", "failed": "failed"}.get(t.get("status"), "skipped")
                cases.append((loc, str(t.get("fullName") or t.get("title")), float(t.get("duration") or 0) / 1000, st))
        return cases, fails
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
        raise ValueError("report refused: XML with a DOCTYPE or an entity")

    def walk(el, file):
        for c in el:
            f = c.get("file") or file
            if c.tag == "testsuite":
                if int(c.get("errors") or 0) and not list(c.iter("testcase")):
                    fails.append(f"suite did not run: {c.get('name')}")
                walk(c, f)
            elif c.tag == "testcase":
                loc = f or c.get("classname") or c.get("name") or ""
                tags = {x.tag for x in c}
                st = "failed" if tags & {"failure", "error"} else "skipped" if "skipped" in tags else "passed"
                cases.append((loc, c.get("name") or "?", float(c.get("time") or 0), st))
    root = ET.fromstring(raw)
    walk(root if root.tag == "testsuites" else [root], None)
    return cases, fails


def check(a, cases, fails):
    problems, warnings, status = list(fails), [], [c[3] for c in cases]
    if set(status) <= {"skipped"}:
        problems.append("no test ran: the report has no executed case")
    if "failed" in status:
        problems.append(f"{status.count('failed')} case(s) failed")
    where = {c[0]: resolve(c[0], a.roots) for c in cases}
    ran, unknown = set(where.values()) - {None}, sorted(l for l, f in where.items() if not f)
    if a.report_has_no_paths and not ran:
        warnings.append(f"which files ran was not checked ({a.report_has_no_paths})")
    elif a.files:
        problems += [f"not checked: {os.path.relpath(f)} is not in the report" for f in sorted(a.wanted - ran)]
        extra = sorted(os.path.relpath(f) for f in ran - a.wanted)
        problems += [f"ran without being asked: {', '.join(extra[:3])} ({len(extra)} in all; name them in --files, or limit"
                     " the runner: jest --runTestsByPath; vitest, where a path is a filter, --dir <folder> or --exclude '<glob>')"] if extra else []
        if unknown and not a.report_has_no_paths:
            problems.append(f"{len(unknown)} location(s) of the report name no file, or two (--report-root <dir> says where"
                            f" they start; a runner with no paths: --report-has-no-paths): {', '.join(unknown[:3])}")
    for loc, name, secs, _ in sorted((c for c in cases if c[2] > a.limit), key=lambda c: -c[2]):
        owner = {where[loc]} if where[loc] else a.wanted or {f for f in a.changed if TEST_NAME.search(os.path.relpath(f))}
        line = f"{name} took {secs:.2f}s, ceiling {a.limit:g}s ({a.why}) in {loc or '?'}"
        state = f"in a file created or changed since {a.base}" if owner & a.changed else "(old file)" if a.base else "(no --base)"
        (problems if owner & a.changed else warnings).append(f"slow case {state}: {line}")
    return warnings, problems


def one_round(a, seed):
    """Exit code of the round: 0, 1 (red) or 2 (green command with no report: nothing proves it)."""
    env = dict(os.environ)
    if seed is not None:
        env["AREA_TEST_SEED"] = env["PYTHONHASHSEED"] = str(seed)
    with contextlib.suppress(FileNotFoundError):
        os.remove(a.report)
    problems, warnings, procs = [], [], []
    try:
        for _ in range((os.cpu_count() or 1) if a.load else 0):
            procs.append(spawn(LOAD, str(a.deadline * 60), f"area-test-load-{os.getpid()}"))
        procs.append(spawn(GUARD, *a.command, *(a.files or []), env=env))
        rc = procs[-1].wait(timeout=a.deadline * 60)
    except subprocess.TimeoutExpired:
        rc = "124 (deadline)"
    finally:
        for p in procs:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    problems += [f"command exit {rc}"] if rc else []
    if os.path.isfile(a.report):
        try:
            warnings, found = check(a, *read_report(a.report))
            problems += found
        except (ValueError, TypeError, AttributeError, ET.ParseError, RecursionError, OSError) as e:
            problems.append(f"report unreadable: {e}")
    else:
        warnings.append(f"report not found: {a.report}; {HOW}")
    for line in [f"warning: {w}" for w in warnings] + [f"FAIL: {p}" for p in problems]:
        print("area_test:", line)
    return 1 if problems else 0 if os.path.isfile(a.report) else 2


def main(argv):
    a = parse_args(argv)
    if a.all:
        print(f"area_test: running everything on purpose: {a.all}")
    base = int.from_bytes(os.urandom(3), "big") if a.seed is None else a.seed
    for n in range(1, a.repeat + 1):
        seed = base + n if a.repeat > 1 or a.seed is not None else None
        rc = one_round(a, seed)
        if rc:
            print(f"area_test: round {n} of {a.repeat} failed" + ("" if seed is None else f", seed {seed}. Replay: AREA_TEST_SEED={seed}"))
            return rc
    print(f"area_test: OK: {a.repeat}/{a.repeat} rounds passed" if a.repeat > 1 else "area_test: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
