#!/usr/bin/env python3
"""Gate of an area test run. The agent names the files; the script guesses nothing.
  area_test.py run --files <test file>... --report <junit.xml|jest.json> [--base REF] [--max-case-s N]
                   [--deadline MIN] [--repeat N] [--load] [--seed S] -- <command>
  --all "<reason>" runs everything; --no-report "<why>" replaces --report (target and exit code only);
  --report-has-no-paths "<why>" is for a runner that writes no file path.

The files go to the end of <command>. No --files and no --all: exit 2. Exit 1: the command failed, no test ran,
a suite did not run, a file is not in the report by its relative path, the report is missing (it is deleted
before the run), a case over the ceiling (--max-case-s, else limits.test_case_max_s of .agent/profile.md, else
5 s) is in a file created or changed since the merge-base of --base (without --base it only warns), or a round
failed. --repeat N runs N rounds (--load: one busy process per core), stops at the first failure and prints its
seed (AREA_TEST_SEED = --seed + round). Nothing outlives the script. XML with a DOCTYPE or an entity is refused.
"""
import argparse
import contextlib
import ctypes
import json
import os
import re
import signal
import subprocess
import sys
import xml.etree.ElementTree as ET

TEST_NAME = re.compile(r"(^|[/._-])(tests?|specs?|e2e)([/._-]|$)|__tests__", re.I)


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


def parse_args(argv):
    cut = argv.index("--") if "--" in argv else len(argv)
    p = OnceParser(prog="area_test.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["run"])
    p.add_argument("--files", nargs="+")
    for name in ("all", "report", "no-report", "report-has-no-paths", "base"):
        p.add_argument("--" + name)
    p.add_argument("--max-case-s", type=float)
    p.add_argument("--deadline", type=float, default=30.0)
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--seed", type=int)
    p.add_argument("--load", action="store_true")
    a = p.parse_args(argv[:cut])
    a.command = argv[cut + 1:]
    if not a.command or bool(a.report) == bool(a.no_report):
        die("give a command after --, and one of --report <file> or --no-report \"<why>\"")
    if a.repeat < 1 or a.deadline <= 0 or (a.max_case_s or 0) < 0:
        die("--repeat must be at least 1, --deadline above 0, --max-case-s not negative")
    if bool(a.files) == (a.all is not None) or (a.all is not None and not a.all.strip()):
        die("no target: name the test files with --files, or run everything on purpose with --all \"<reason>\"")
    for f in a.files or []:
        if not os.path.isfile(f) or not TEST_NAME.search(f):
            die(f"not an existing test file (test, spec or e2e in its path): {f}")
    return a


def spawn(cmd, env=None):
    """Own process group, killed by the kernel when this script dies (PR_SET_PDEATHSIG, Linux)."""
    return subprocess.Popen(cmd, env=env, start_new_session=True,
                            preexec_fn=lambda: ctypes.CDLL(None).prctl(1, signal.SIGKILL))


def reap(p):
    with contextlib.suppress(ProcessLookupError):
        os.killpg(p.pid, signal.SIGKILL)
    p.wait()


def run_command(cmd, minutes, env):
    p = spawn(cmd, env)
    try:
        return p.wait(timeout=minutes * 60)
    except subprocess.TimeoutExpired:
        return 124
    finally:
        reap(p)


def in_loc(rel, loc):
    """True when the report location names the relative path (a path, or a pytest module name)."""
    loc = loc.replace("\\", "/")
    if loc == rel or loc.endswith("/" + rel):
        return True
    mod = re.sub(r"[/.]+", ".", os.path.splitext(rel)[0])
    return loc == mod or loc.startswith(mod + ".") or loc.endswith("." + mod)


def read_report(path):
    """(cases, locations, failures): case = (location, name, seconds, status)."""
    raw = open(path, "rb").read()
    if b"\x00" in raw:
        raise ValueError("report refused: not UTF-8")
    cases, locs, fails = [], set(), []
    if raw.lstrip()[:1] == b"{":
        data = json.loads(raw)
        if data.get("success") is False or data.get("numFailedTestSuites"):
            fails.append("the report says success=false or a failed suite")
        for s in data.get("testResults") or []:
            loc = str(s.get("name", ""))
            locs.add(loc)
            if not s.get("assertionResults") and s.get("status") == "failed":
                fails.append(f"suite did not run: {loc}")
            for t in s.get("assertionResults") or []:
                st = {"passed": "passed", "failed": "failed"}.get(t.get("status"), "skipped")
                cases.append((loc, str(t.get("fullName") or t.get("title")), float(t.get("duration") or 0) / 1000, st))
        return cases, locs, fails
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
        raise ValueError("report refused: XML with a DOCTYPE or an entity")

    def walk(el, file):
        for c in el:
            f = c.get("file") or file
            if c.tag == "testsuite":
                locs.add(f or "")
                if int(c.get("errors") or 0) and not list(c.iter("testcase")):
                    fails.append(f"suite did not run: {c.get('name')}")
                walk(c, f)
            elif c.tag == "testcase":
                loc = f or c.get("classname") or ""
                locs.add(loc)
                tags = {x.tag for x in c}
                st = "failed" if tags & {"failure", "error"} else "skipped" if "skipped" in tags else "passed"
                cases.append((loc, c.get("name") or "?", float(c.get("time") or 0), st))
    root = ET.fromstring(raw)
    walk(root if root.tag == "testsuites" else [root], None)
    return cases, locs, fails


def ceiling(a):
    if a.max_case_s is not None:
        return a.max_case_s, "--max-case-s"
    prof = os.path.join(git("rev-parse", "--show-toplevel").strip() or os.getcwd(), ".agent", "profile.md")
    if os.path.isfile(prof):
        m = re.search(r"^limits:\s*\n(?:[ \t]+.*\n)*?[ \t]+test_case_max_s:\s*([0-9.]+)", open(prof, encoding="utf-8").read(), re.M)
        if m:
            return float(m.group(1)), f"limits.test_case_max_s of {prof}"
    return 5.0, "default"


def git(*args):
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def changed_since(base):
    """Absolute paths created or changed since the merge-base of base and HEAD (None: git cannot say)."""
    top, mb = git("rev-parse", "--show-toplevel").strip(), git("merge-base", base, "HEAD").strip()
    names = git("diff", "--name-only", mb).split() + git("ls-files", "--others", "--exclude-standard").split()
    return {os.path.realpath(os.path.join(top, n)) for n in names} if top and mb else None


def check(a, cases, locs, fails, files):
    problems, warnings = list(fails), []
    if all(c[3] == "skipped" for c in cases):
        problems.append("no test ran: the report has no executed case")
    if any(c[3] == "failed" for c in cases):
        problems.append(f"{sum(c[3] == 'failed' for c in cases)} case(s) failed")
    rels = [(f, os.path.relpath(f).replace("\\", "/")) for f in files]
    problems += [f"not checked: {rel} is not in the report by its path (a runner with no paths: --report-has-no-paths)"
                 for _, rel in rels if a.report_has_no_paths is None and not any(in_loc(rel, l) for l in locs)]
    limit, why = ceiling(a)
    changed = changed_since(a.base) if a.base else None
    if a.base and changed is None:
        die(f"--base {a.base}: no merge-base with HEAD")
    for loc, name, secs, _ in sorted((c for c in cases if c[2] > limit), key=lambda c: -c[2]):
        owner = [f for f, rel in rels if in_loc(rel, loc)] or files
        line = f"{name} took {secs:.2f}s, ceiling {limit:g}s ({why}) in {loc or '?'}"
        if a.base and any(os.path.realpath(f) in changed for f in owner):
            problems.append(f"slow case in a file created or changed since {a.base}: {line}")
        else:
            warnings.append(f"slow case ({'old file' if a.base else 'no --base'}): {line}")
    return problems, warnings


def one_round(a, files, seed):
    env = dict(os.environ)
    if seed is not None:
        env["AREA_TEST_SEED"] = env["PYTHONHASHSEED"] = str(seed)
    if a.report and os.path.exists(a.report):
        os.remove(a.report)
    rc = run_command(a.command + (a.files or []), a.deadline, env)
    problems, warnings = [], []
    if rc:
        problems.append(f"command exit {rc}" + (" (deadline)" if rc == 124 else ""))
    if a.no_report:
        print(f"area_test: no report ({a.no_report}): only the target and the exit code were checked")
    elif not os.path.isfile(a.report):
        problems.append(f"report not found: {a.report}")
    else:
        try:
            more, warnings = check(a, *read_report(a.report), files)
            problems += more
        except (ValueError, ET.ParseError, RecursionError, OSError) as e:
            problems.append(f"report unreadable: {e}")
    for line in [f"warning: {w}" for w in warnings] + [f"FAIL: {p}" for p in problems]:
        print("area_test:", line)
    return problems


def main(argv):
    a = parse_args(argv)
    files = [os.path.abspath(f) for f in (a.files or [])]
    if a.all:
        print(f"area_test: running everything on purpose: {a.all}")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    load = []
    try:
        if a.load:
            load = [spawn([sys.executable, "-c", "while 1: pass", f"area-test-load-{os.getpid()}"]) for _ in range(os.cpu_count() or 1)]
            print(f"area_test: load: {len(load)} busy processes (one per core)")
        base = int.from_bytes(os.urandom(3), "big") if a.seed is None else a.seed
        for n in range(1, a.repeat + 1):
            seed = base + n if a.repeat > 1 or a.seed is not None else None
            if one_round(a, files, seed):
                print(f"area_test: round {n} of {a.repeat} failed, seed {seed}; stopped. Replay: AREA_TEST_SEED={seed}") \
                    if a.repeat > 1 else None
                return 1
        print(f"area_test: OK: {a.repeat}/{a.repeat} rounds passed" if a.repeat > 1 else "area_test: OK")
        return 0
    finally:
        for p in load:
            reap(p)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
