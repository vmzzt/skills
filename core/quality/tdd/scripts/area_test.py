#!/usr/bin/env python3
"""Gate of an area test run: refuses a command with no target, never lets a false green pass, lists slow
cases, and repeats the run under load to catch a test that flips.

  area_test.py run [--max-case-s N] [--deadline MIN] [--repeat N] [--load] [--seed S] [--base REF]
                   [--all "<reason>"] --report <junit.xml|jest.json> -- <command> <files...>

Exit 0: the run is green and the report proves it. Exit 1: the command failed, or a green could be false
(a suite did not run, no test ran, the report is missing or older than this run), or a new or changed case is
over the ceiling, or a round of --repeat failed. Exit 2: usage error, or a command that names no target.

Target: at least one argument of the command is an existing file, a folder below the working directory, or a
test filter (-k, -t, --grep, --testNamePattern, --filter...). Running everything needs --all "<reason>".
Ceiling per case: --max-case-s, else `limits.test_case_max_s` of .agent/profile.md, else a quarter of the
deadline the executor gives per case (jest and vitest 5 s, mocha 2 s, others 20 s; --case-deadline-s sets it).
A case in a file that is new or changed against the base fails the run; an old one only warns.
--repeat N [--load] runs the gate N times (a busy machine with --load) through flaky.sh, stops at the first
failure and prints its round and seed. Each round has AREA_TEST_SEED in its environment: a test that uses
randomness reads it, so the round can be replayed.
The report is data from outside: XML with a DOCTYPE or an entity is refused, never parsed.
"""
import json
import os
import random
import re
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_REPORT_BYTES = 64 * 1024 * 1024
CLOCK_SLACK_NS = 50_000_000  # file times are coarse: a report written just after the start is not old
FILTER_FLAGS = {"-k", "-t", "-g", "--grep", "--testNamePattern", "--test-name-pattern", "--filter", "-run"}
VALUE_FLAGS = FILTER_FLAGS | {"-m", "-p", "-c", "-o", "-n", "--config", "--reporter", "--test-reporter",
                              "--test-reporter-destination", "--outputFile", "--rootdir", "--timeout",
                              "--testTimeout", "--maxWorkers", "--ignore", "--deselect", "--junitxml",
                              "--json", "--shard", "-j"}
LAUNCHERS = {"npm", "npx", "yarn", "pnpm", "bun"}
LAUNCHER_WORDS = {"run", "test", "exec", "x"}
EXECUTOR_DEADLINE_S = {"jest": 5.0, "vitest": 5.0, "mocha": 2.0}
DEFAULT_DEADLINE_S = 20.0


def die(msg, code=2):
    print(f"area_test: {msg}", file=sys.stderr)
    sys.exit(code)


def number(text, name, minimum, integer=False):
    try:
        value = int(text) if integer else float(text)
    except ValueError:
        die(f"{name} must be a number: {text}")
    if value != value or value < minimum:
        die(f"{name} must be at least {minimum}: {text}")
    return value


def parse_args(argv):
    if "--" not in argv:
        die("missing '-- <command> <files...>'")
    cut = argv.index("--")
    head, command = argv[:cut], argv[cut + 1:]
    if not head or head[0] != "run":
        die("usage: area_test.py run [options] --report <file> -- <command> <files...>")
    o = {"max_case_s": None, "deadline": 30.0, "repeat": 1, "load": False, "seed": None, "base": None,
         "all": None, "report": None, "case_deadline_s": None, "profile": None, "once": False}
    keys = {"--max-case-s": "max_case_s", "--deadline": "deadline", "--repeat": "repeat", "--seed": "seed",
            "--base": "base", "--all": "all", "--report": "report", "--case-deadline-s": "case_deadline_s",
            "--profile": "profile"}
    i = 1
    while i < len(head):
        a = head[i]
        flag, eq, val = a.partition("=")
        if flag in keys:
            if not eq:
                i += 1
                if i >= len(head):
                    die(f"missing value for {flag}")
                val = head[i]
            o[keys[flag]] = val
        elif a == "--load":
            o["load"] = True
        elif a == "--once":
            o["once"] = True
        else:
            die(f"unknown option: {a}")
        i += 1
    if not o["report"]:
        die("--report is required")
    if not command:
        die("missing command after --")
    o["max_case_s"] = None if o["max_case_s"] is None else number(o["max_case_s"], "--max-case-s", 0)
    o["case_deadline_s"] = None if o["case_deadline_s"] is None else number(o["case_deadline_s"], "--case-deadline-s", 0.001)
    o["deadline"] = number(o["deadline"], "--deadline", 0.01)
    o["repeat"] = number(o["repeat"], "--repeat", 1, integer=True)
    o["seed"] = None if o["seed"] is None else number(o["seed"], "--seed", 0, integer=True)
    if o["all"] is not None and not o["all"].strip():
        die("--all needs a reason")
    return o, command


# ---- target of the command -------------------------------------------------------------------------

def command_args(command):
    """The arguments of the test command, without the program, its module switch and a package-manager word."""
    args = list(command[1:])
    prog = os.path.basename(command[0])
    if prog.startswith("python") and len(args) >= 2 and args[0] == "-m":
        args = args[2:]
    elif prog in LAUNCHERS:
        while args and args[0] in LAUNCHER_WORDS:
            args = args[1:]
    return args


def targets(command):
    """(files, folders, filters) the command points at."""
    files, folders, filters = [], [], []
    cwd = os.path.realpath(os.getcwd())
    args, i = command_args(command), 0
    while i < len(args):
        a = args[i]
        i += 1
        if a.startswith("-"):
            flag, eq, val = a.partition("=")
            if flag in VALUE_FLAGS and not eq and i < len(args):
                val, i = args[i], i + 1
            if flag in FILTER_FLAGS and val.strip():
                filters.append(val)
            continue
        path = os.path.realpath(a.partition("::")[0])
        if os.path.isfile(path):
            files.append(path)
        elif os.path.isdir(path) and cwd != path and not cwd.startswith(path + os.sep):
            folders.append(path)
    return files, folders, filters


# ---- profile, git ----------------------------------------------------------------------------------

def profile_limit(explicit, key):
    path = explicit
    if not path:
        d = os.path.realpath(os.getcwd())
        while True:
            cand = os.path.join(d, ".agent", "profile.md")
            if os.path.isfile(cand):
                path = cand
                break
            if os.path.dirname(d) == d:
                return None, None
            d = os.path.dirname(d)
    if not os.path.isfile(path):
        die(f"profile not found: {path}")
    section, in_section = "limits", False
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if re.match(r"^[A-Za-z_]+:", line):
                one = re.match(r"^limits:\s*\{(.*)\}", line)
                if one:
                    m = re.search(r"(?:^|,)\s*" + key + r"\s*:\s*([0-9.]+)", one.group(1))
                    if m:
                        return float(m.group(1)), path
                in_section = line.startswith(section + ":")
                continue
            m = re.match(r"^\s+" + key + r":\s*([0-9.]+)\s*(#.*)?$", line)
            if in_section and m:
                return float(m.group(1)), path
    return None, None


def git(*args):
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    return r.returncode, r.stdout


def changed_files(base_opt):
    """(set of absolute paths changed against the base, base name) or (None, reason): None means unknown."""
    rc, top = git("rev-parse", "--show-toplevel")
    if rc != 0:
        return None, "not a git repository"
    top = top.strip()
    base = None
    for cand in ([base_opt] if base_opt else ["origin/main", "origin/master", "main", "master", "HEAD"]):
        if git("rev-parse", "--verify", "-q", cand + "^{commit}")[0] == 0:
            base = cand
            break
    if base is None:
        return None, f"base not found: {base_opt}"
    rc1, diff = git("diff", "--name-only", base)
    rc2, new = git("ls-files", "--others", "--exclude-standard")
    if rc1 != 0 or rc2 != 0:
        return None, "git diff failed"
    return {os.path.realpath(os.path.join(top, p)) for p in (diff + new).splitlines() if p}, base


# ---- reports ---------------------------------------------------------------------------------------

class Report:
    def __init__(self, fmt):
        self.fmt = fmt
        self.cases = []        # dicts: name, where, time_s, status (passed|failed|skipped)
        self.not_run = []      # suites that did not run
        self.locations = []    # strings that tell which files the report covers
        self.started_ms = None


def read_junit(raw):
    head = raw[:4096] + raw[-4096:]
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", raw, re.I) or re.search(rb"<!\s*(DOCTYPE|ENTITY)", head, re.I):
        raise ValueError("report refused: XML with a DOCTYPE or an entity (external data is never expanded)")
    root = ET.fromstring(raw)
    rep = Report("junit")

    def walk(el, suite_file):
        for child in el:
            if child.tag == "testsuite":
                f = child.get("file") or suite_file
                rep.locations += [child.get("name") or "", f or ""]
                if child.get("tests") in ("0", None) and int(child.get("errors") or 0) > 0 and not list(child.iter("testcase")):
                    rep.not_run.append(child.get("name") or "?")
                walk(child, f)
            elif child.tag == "testcase":
                where = " ".join(x for x in (child.get("file") or suite_file, child.get("classname")) if x)
                tags = {c.tag for c in child}
                status = "failed" if tags & {"failure", "error"} else "skipped" if "skipped" in tags else "passed"
                try:
                    t = float(child.get("time") or 0)
                except ValueError:
                    t = 0.0
                rep.cases.append({"name": child.get("name") or "?", "where": where, "time_s": t, "status": status})
                rep.locations.append(where)
    walk(ET.ElementTree(root).getroot() if root.tag != "testsuite" else ET.fromstring(b"<r/>"), None)
    if root.tag == "testsuite":
        holder = ET.Element("testsuites")
        holder.append(root)
        walk(holder, None)
    return rep


def read_jest(data):
    if not isinstance(data, dict) or not isinstance(data.get("testResults"), list):
        raise ValueError("report refused: JSON without testResults (not a Jest report)")
    rep = Report("jest")
    start = data.get("startTime")
    rep.started_ms = start if isinstance(start, (int, float)) else None
    for suite in data["testResults"]:
        if not isinstance(suite, dict):
            continue
        name = str(suite.get("name") or "")
        rep.locations.append(name)
        results = suite.get("assertionResults") or []
        if not results and suite.get("status") == "failed":
            rep.not_run.append(name or "?")
        for a in results:
            st = a.get("status")
            dur = a.get("duration")
            rep.cases.append({"name": str(a.get("fullName") or a.get("title") or "?"), "where": name,
                              "time_s": float(dur) / 1000 if isinstance(dur, (int, float)) else 0.0,
                              "status": "passed" if st == "passed" else "failed" if st == "failed" else "skipped"})
    return rep


def load_report(path, start_ns):
    if not os.path.isfile(path):
        return None, [f"report not found: {path}"]
    st = os.stat(path)
    if st.st_mtime_ns < start_ns - CLOCK_SLACK_NS:
        return None, [f"report is older than this run (a report of an earlier round): {path}"]
    if st.st_size > MAX_REPORT_BYTES:
        return None, [f"report refused: {st.st_size} bytes is over the cap"]
    with open(path, "rb") as f:
        raw = f.read()
    try:
        if raw.lstrip()[:1] == b"{":
            rep = read_jest(json.loads(raw))
            if rep.started_ms is not None and rep.started_ms < start_ns / 1e6 - 2000:
                return None, [f"report is older than this run (startTime inside it): {path}"]
        else:
            rep = read_junit(raw)
    except (ValueError, ET.ParseError) as e:
        return None, [f"report unreadable: {e}"]
    return rep, []


# ---- checks ----------------------------------------------------------------------------------------

def dotted(text):
    return re.sub(r"[/\\.]+", ".", text).strip(".")


def covers(rep, path, root):
    """True when the report mentions this test file."""
    rel = os.path.relpath(path, root)
    stem = dotted(os.path.splitext(rel)[0])
    base = os.path.splitext(os.path.basename(path))[0]
    for loc in rep.locations:
        d = dotted(os.path.splitext(loc)[0]) if "/" in loc or "\\" in loc else dotted(loc)
        if path in loc or rel in loc or stem in dotted(loc) or ("." + base + ".") in ("." + dotted(loc) + "."):
            return True
        if d.endswith(stem):
            return True
    return False


def ceiling(opts, command, fmt=None):
    if opts["max_case_s"] is not None:
        return opts["max_case_s"], "--max-case-s"
    lim, path = profile_limit(opts["profile"], "test_case_max_s")
    if lim is not None:
        return lim, f"profile limits.test_case_max_s ({path})"
    deadline = opts["case_deadline_s"]
    if deadline is None:
        joined = " ".join(command)
        m = re.search(r"--testTimeout[= ](\d+)", joined)
        if m:
            deadline = int(m.group(1)) / 1000
        else:
            deadline = next((v for k, v in EXECUTOR_DEADLINE_S.items() if k in joined),
                            EXECUTOR_DEADLINE_S["jest"] if fmt == "jest" else DEFAULT_DEADLINE_S)
    return deadline / 4, f"a quarter of the {deadline:g} s deadline per case"


def check_report(rep, opts, command, files, root):
    problems, warnings = [], []
    ran = [c for c in rep.cases if c["status"] != "skipped"]
    if not ran:
        problems.append("no test ran: the report has no executed case")
    for s in rep.not_run:
        problems.append(f"suite did not run: {s}")
    if files and not any(re.search(r"[/\\.]", loc) for loc in rep.locations):
        warnings.append("the report names no file (a bare class name): the check that each file ran was skipped")
    else:
        for f in files:
            if not covers(rep, f, root):
                problems.append(f"did not run: {os.path.relpath(f, root)} is not in the report")
    failed = [c for c in rep.cases if c["status"] == "failed"]
    if failed:
        problems.append(f"{len(failed)} case(s) failed, first: {failed[0]['name']}")
    limit, why = ceiling(opts, command, rep.fmt)
    slow = [c for c in rep.cases if c["time_s"] > limit]
    if slow:
        changed, base = changed_files(opts["base"])
        for c in sorted(slow, key=lambda c: -c["time_s"]):
            is_new = changed is None or any(
                p in c["where"] or dotted(os.path.splitext(os.path.relpath(p, root))[0]) in dotted(c["where"])
                for p in changed)
            line = f"{c['where'] or '?'} :: {c['name']} took {c['time_s']:.2f}s, ceiling {limit:g}s ({why})"
            if is_new:
                problems.append(f"slow case, new or changed: {line}")
            else:
                warnings.append(f"slow case, old (base {base}): {line}")
        if changed is None:
            warnings.append(f"every slow case counts as new or changed: {base}")
    return problems, warnings


# ---- one run ---------------------------------------------------------------------------------------

def run_command(command, deadline_min, env):
    p = subprocess.Popen(command, env=env, start_new_session=True)
    try:
        return p.wait(timeout=deadline_min * 60)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        return 124
    except KeyboardInterrupt:
        os.killpg(p.pid, signal.SIGKILL)
        raise


def run_once(opts, command):
    files, folders, filters = targets(command)
    root = os.path.realpath(os.getcwd())
    start_ns = time.time_ns()
    env = dict(os.environ)
    if os.environ.get("FLAKY_SEED"):
        env["AREA_TEST_SEED"] = os.environ["FLAKY_SEED"]
        env["PYTHONHASHSEED"] = os.environ["FLAKY_SEED"]
    try:
        rc = run_command(command, opts["deadline"], env)
    except FileNotFoundError:
        die(f"command not found: {command[0]}")
    problems = []
    if rc != 0:
        problems.append(f"command exit {rc}" + (" (deadline)" if rc == 124 else ""))
    rep, bad = load_report(opts["report"], start_ns)
    problems += bad
    warnings = []
    if rep:
        more, warnings = check_report(rep, opts, command, files, root)
        problems += more
    for w in warnings:
        print(f"area_test: warning: {w}")
    for p in problems:
        print(f"area_test: FAIL: {p}")
    if not problems:
        ran = sum(1 for c in rep.cases if c["status"] != "skipped")
        print(f"area_test: OK: {ran} case(s) ran, command exit 0, report fresh ({rep.fmt})")
    return 0 if not problems else 1


# ---- repeat under load -----------------------------------------------------------------------------

class Load:
    def __init__(self, enabled):
        self.procs = []
        if enabled:
            n = max(1, min(os.cpu_count() or 1, 4))
            for _ in range(n):
                self.procs.append(subprocess.Popen([sys.executable, "-c", "while True: pass"],
                                                   start_new_session=True, preexec_fn=lambda: os.nice(10)))
            print(f"area_test: load: {n} busy workers for the whole run")

    def stop(self):
        for p in self.procs:
            p.kill()
        for p in self.procs:
            p.wait()


def run_repeated(opts, command, argv):
    seed = opts["seed"] if opts["seed"] is not None else random.randrange(0, 1_000_000)
    inner = [sys.executable, os.path.abspath(__file__)] + [a for a in argv if a not in ("--load",)]
    # the inner run is one round: same options, no repeat, run once
    cut = inner.index("--")
    head = inner[:cut]
    clean, skip = [], False
    for a in head:
        if skip:
            skip = False
            continue
        if a == "--repeat" or a == "--seed":
            skip = True
            continue
        if a.startswith("--repeat=") or a.startswith("--seed="):
            continue
        clean.append(a)
    inner_cmd = clean + ["--once"] + inner[cut:]
    load = Load(opts["load"])
    try:
        r = subprocess.run(["bash", os.path.join(HERE, "flaky.sh"), "-x", "-n", str(opts["repeat"]),
                            "-t", str(int(opts["deadline"] * 60)), "-s", str(seed), "--", *inner_cmd],
                           capture_output=True, text=True)
    finally:
        load.stop()
    sys.stdout.write(r.stdout)
    sys.stderr.write(r.stderr)
    if r.returncode == 2:
        return 2
    m = re.search(r"run (\d+) failed \(exit (\d+), seed (\d+)\): (\S+)", r.stdout)
    if m:
        rnd, rc, sd, log = m.groups()
        print(f"area_test: FAIL: round {rnd} of {opts['repeat']} failed (exit {rc}), seed {sd}; stopped at the first failure")
        print(f"area_test: replay with AREA_TEST_SEED={sd}; log of the round: {log}")
        try:
            with open(log, encoding="utf-8", errors="replace") as f:
                print("".join(f.readlines()[-30:]), end="")
        except OSError:
            pass
        return 1
    n = re.search(r"(\d+)/(\d+) passed", r.stdout)
    if r.returncode == 0 and n:
        print(f"area_test: OK: {n.group(1)}/{n.group(2)} rounds passed (base seed {seed})")
        return 0
    print("area_test: FAIL: the repeat did not finish cleanly")
    return 1


def main(argv):
    opts, command = parse_args(argv)
    files, folders, filters = targets(command)
    if not (files or folders or filters) and opts["all"] is None:
        die("no target: no argument of the command is an existing test file, a folder, or a test filter.\n"
            "  Name the file, or pass --all \"<reason>\" to run everything on purpose.")
    if opts["all"] is not None and not (files or folders or filters):
        print(f"area_test: running everything on purpose: {opts['all']}")
    if opts["once"] or (opts["repeat"] == 1 and not opts["load"]):
        return run_once(opts, command)
    if opts["repeat"] == 1:
        load = Load(True)
        try:
            return run_once(opts, command)
        finally:
            load.stop()
    return run_repeated(opts, command, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
