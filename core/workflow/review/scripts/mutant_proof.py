#!/usr/bin/env python3
"""Prove that a change of tests or type declarations alone, made after a verdict, needs no new reviewer.

Usage: mutant_proof.py --repo WORKTREE --base REF --since REVIEWED_COMMIT --mutants FILE

FILE is a JSON list, one object per changed test, written by the author:
  {"test": "tests/test_limits.py::test_equal_is_not_over",   the changed test
   "file": "src/limits.py", "find": "total > limit", "replace": "total >= limit",   the mutant (find occurs once)
   "run": ["python3", "tests/test_limits.py", "T.test_equal_is_not_over"],   one program, no shell
   "covers": "tests/rows.json", "timeout": 600}   optional: the changed fixture this test reads; seconds
A list with no object ([]) closes a delta of type declarations (.d.ts, .pyi) only.

It closes when, since the reviewed commit (a rebase brings nothing of the base into the delta):
  * every changed file is a test or a type declaration; no test is removed, skipped or focused, and no file has
    fewer assertions than the reviewer read;
  * each changed test passes as it is, and fails, by name, with its mutant in the production file. A file that no
    longer loads or builds (syntax, import, name, type error) is red for another reason and proves nothing.
The mutant is written in the worktree and taken out at once, also after a deadline or a signal. It runs the tests:
our own work only, never a third-party PR. review_record.py runs this proof when it records with --mutants.
Exit 0 closes; 1 goes to a reviewer; 2 usage error.
"""
import argparse
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys


class Once(argparse.Action):
    """An option given twice is a usage error, never a silent "the last one wins"."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, "_seen_" + self.dest, False):
            parser.error(f"{option_string} given more than once; pass one value")
        if isinstance(values, float) and (values != values or values in (float("inf"), float("-inf"))):
            parser.error(f"{option_string} must be a finite number, got {values}")
        setattr(namespace, "_seen_" + self.dest, True)
        setattr(namespace, self.dest, values)


class OnceParser(argparse.ArgumentParser):
    """ArgumentParser whose value options (action store) each accept one occurrence."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(os.path.dirname(os.path.abspath(__file__)), name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


seats = sibling("review_seats")
git, paths = seats.git, seats.paths
TIMEOUT = 600
TYPES = re.compile(r"\.d\.[cm]?ts$|\.pyi$")
NAMED = re.compile(r"""^\s*(?:async\s+)?def\s+(test\w*)"""
                   r"""|\b(?:it|test|specify)(?:\.\w+)*\s*(?:\(.*?\)\s*)?\(\s*(?:"([^"]+)"|'([^']+)'|`([^`]+)`)"""
                   r"""|^func\s+(Test\w+)""")
LEAD = re.compile(r"^\s*(@\w|#\[|\[[A-Z]\w*)")
MARKED = re.compile(r"^\s*(\[(Fact|Theory|Test|TestMethod|TestCase|DataTestMethod)\b|@(Test|ParameterizedTest|RepeatedTest)\b|#\[(\w+::)*test\b)")
METHOD = re.compile(r"(\w+)\s*(?:<[^>]*>)?\s*\(")
WEAKER = re.compile(r"pytest\.mark\.(skip|xfail)|pytest\.(skip|xfail)\(|unittest\.skip|\.skipTest\(|\b(it|test|describe)\.(skip|only|todo)\b"
                    r"|\b[xf](it|describe)\(|@Disabled\b|\[(Ignore|Skip)\b|\bSkip\s*=\s*\"|\bt\.Skip(f|Now)?\(|#\[ignore")
ASSERTION = re.compile(r"assert|\bexpect\w*\s*\(|\.should\b|\bverify\w*\(|\brequire\.", re.I)
FAILED = re.compile(r"FAIL|[Ff]ailed|✕|✖|✗|×|●|not ok|^\s*\d+\) |^rspec ")
OTHER_REASON = re.compile(r"SyntaxError|IndentationError|ImportError|ModuleNotFoundError|NameError|AttributeError|TypeError|ReferenceError"
                          r"|Cannot find module|cannot find symbol|error (?:TS|CS)\d+|error\[E\d+\]|could not compile|[Bb]uild (?:FAILED|failed)"
                          r"|ERROR collecting|collected 0 items|[Nn]o tests (?:ran|found|to run)")


def declared(lines):
    """(first line, name) of each test of a file; its decorators or attributes belong to it."""
    lead, marked = None, False
    for n, line in enumerate(lines, 1):
        named = NAMED.search(line)
        if named:
            yield lead or n, next(g for g in named.groups() if g)
            lead, marked = None, False
        elif LEAD.match(line):
            lead, marked = lead or n, marked or bool(MARKED.match(line))
        elif marked and METHOD.search(line):
            yield lead, METHOD.search(line).group(1)
            lead, marked = None, False
        elif re.match(r"\s*(def|class|func|fn)\b", line):
            lead = None


def patch(repo, merge_base, commit, name):
    text = git(repo, "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "--binary", merge_base, commit,
               "--", f":(literal){name}")
    return re.sub(r"^(index |@@ ).*$", "", text, flags=re.M)


def delta(repo, base, since, head):
    """Files whose patch against its own merge base differs between the reviewed commit and the head."""
    sides = [(git(repo, "merge-base", base, c).strip(), c) for c in (since, head)]
    names = {n for mb, c in sides for n in paths(repo, "diff", "--name-only", "--no-renames", mb, c)}
    return sorted(n for n in names if patch(repo, *sides[0], n) != patch(repo, *sides[1], n))


def content(repo, commit, name):
    """Lines of the file at the commit; None when it is not there."""
    return git(repo, "show", f"{commit}:{name}").split("\n") if git(repo, "ls-tree", commit, "--", f":(literal){name}") else None


def changed_tests(repo, since, head, name):
    """(problems, names of the changed tests; None stands for code they share) of one file under a test path."""
    new, old = content(repo, head, name), content(repo, since, name)
    if new is None:
        return [f"{name}: test file removed"], set()
    tests = list(declared(new))
    problems = [f"{name}::{n}: test removed or renamed" for _, n in declared(old or []) if n not in {t for _, t in tests}]
    diff = git(repo, "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "-U0", since, head, "--", f":(literal){name}")
    touched, asserted = set(), 0
    for hunk in re.split(r"^(?=@@ -)", diff, flags=re.M)[1:]:
        start, count = (int(x or 1) for x in re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))?", hunk).groups())
        body = hunk.split("\n")[1:]
        if any(WEAKER.search(x[1:]) for x in body if x.startswith("+")):
            problems.append(f"{name}:{start}: a skip or a focus was added")
        asserted += sum({"+": 1, "-": -1}.get(x[:1], 0) for x in body if ASSERTION.search(x))
        # a hunk that only removes lines touches the test around the line above it, blank or not
        lines = [n for n in range(start, start + count) if new[n - 1].strip()] if count else [start]
        touched |= {next((t for at, t in reversed(tests) if at <= n), None) for n in lines}
    if asserted < 0:
        problems.append(f"{name}: {-asserted} assertion(s) fewer than the reviewer read")
    return problems, touched or {None}


def load(repo, path):
    """The mutants of the file, each checked: a mistake in the list is a usage error."""
    with open(path, encoding="utf-8") as f:
        try:
            data = json.load(f)
        except ValueError as e:
            raise ValueError(f"{path} is not JSON: {e}")
    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a list of mutants")
    tracked = set(paths(repo, "ls-files"))
    for i, m in enumerate(data, 1):
        if not isinstance(m, dict) or not all(isinstance(m.get(k), str) for k in ("test", "file", "find", "replace")) or "::" not in m["test"]:
            raise ValueError(f"mutant {i}: needs test (path::name), file, find and replace, as text")
        if not isinstance(m.get("run"), list) or not m["run"] or not all(isinstance(x, str) for x in m["run"]):
            raise ValueError(f"mutant {i}: run is a list, one program and its arguments")
        if not isinstance(m.get("timeout", 1), (int, float)) or m.get("timeout", 1) <= 0 or not isinstance(m.get("covers", ""), str):
            raise ValueError(f"mutant {i}: timeout is a number of seconds above 0, covers is the path of a changed fixture")
        full = os.path.join(repo, m["file"])
        if m["file"] not in tracked or os.path.islink(full) or seats.kind(m["file"]) or TYPES.search(m["file"]):
            raise ValueError(f"mutant {i}: {m['file']} is not a tracked production file of this repository")
        if m["find"] == m["replace"]:
            raise ValueError(f"mutant {i}: replace is the same text as find")
        with open(full, "rb") as f:
            n = f.read().count(m["find"].encode("utf-8")) if m["find"] else 0
        if n != 1:
            raise ValueError(f"mutant {i}: find must occur once in {m['file']}, it occurs {n} times")
    return data


def run(repo, m):
    """(exit code, output) of the test command; the code is None when the deadline stopped it."""
    p = subprocess.Popen(m["run"], cwd=repo, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), start_new_session=True)
    try:
        out = p.communicate(timeout=m.get("timeout", TIMEOUT))[0]
        return p.returncode, out.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return None, ""
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)  # what the test left running dies too
        except ProcessLookupError:
            pass
        p.communicate()


def killed(repo, m):
    """Empty when the test fails by name under the mutant and passes without it, else the reason."""
    limit = m.get("timeout", TIMEOUT)
    code, clean = run(repo, m)
    if code != 0:
        return f"red without the mutant (exit {code})" if code is not None else f"stopped after {limit} s without the mutant"
    full = os.path.join(repo, m["file"])
    with open(full, "rb") as f:
        original = f.read()
    at = os.stat(full)
    try:
        with open(full, "wb") as f:
            f.write(original.replace(m["find"].encode("utf-8"), m["replace"].encode("utf-8")))
        os.utime(full, ns=(at.st_atime_ns, at.st_mtime_ns + 2 * 10**9))  # a cache keyed by time reads the mutant
        code, out = run(repo, m)
    finally:
        with open(full, "wb") as f:
            f.write(original)
        os.utime(full, ns=(at.st_atime_ns, at.st_mtime_ns))
    if code is None:
        return f"stopped after {limit} s under the mutant: a stuck test proves nothing"
    if code == 0:
        return "the mutant survived: the test does not see the change"
    other = next((x for x in OTHER_REASON.findall(out) if x not in clean), None)
    if other:
        return f"red for another reason ({other}), not for the rule"
    name = m["test"].rsplit("::", 1)[1]
    seen = re.compile(".*?".join(re.escape(x) for x in re.split(r"%[sdifjo#]|\$\{[^}]*\}|\$\w+", name)))
    if not any(seen.search(x) and FAILED.search(x) for x in out.splitlines()):
        return "the run failed, but no failing line names this test"
    return ""


def prove(repo, base, since, mutants, head="HEAD"):
    """(reasons to call a reviewer, summary, lines to show). ValueError or OSError: a usage error."""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # the mutant is taken out by `finally`, here and in review_record.py
    if not re.fullmatch(r"[0-9a-f]{7,64}", since) or subprocess.run(
            ["git", "-C", repo, "cat-file", "-e", since + "^{commit}"], capture_output=True).returncode:
        raise ValueError(f"--since {since}: no such commit here (a force push?): the delta goes to a reviewer")
    names = delta(repo, base, since, head)
    if not names:
        raise ValueError(f"nothing changed since {since[:12]}: the verdict already covers this patch")
    entries = load(repo, mutants)
    needs, wanted, types = [], [], [n for n in names if TYPES.search(n)]
    for name in names:
        if name in types:
            continue
        if seats.kind(name) != "test":
            needs.append(f"{name}: not a test nor a type declaration")
            continue
        problems, touched = changed_tests(repo, since, head, name)
        needs += problems
        wanted += [(name, t) for t in sorted(touched, key=str)]
    if needs:
        return needs, "", []
    proven, shown = set(), []
    for m in entries:
        why = killed(repo, m)
        path, name = m["test"].split("::", 1)[0], m["test"].rsplit("::", 1)[1]
        if why:
            needs.append(f"{m['test']}: {why}")
            continue
        proven |= {(path, name), (path, None), (m.get("covers", path), None)}
        shown.append(f"killed: {m['test']} by a mutant of {m['file']}")
    needs += [f"{f}::{t}: changed and no mutant kills it" if t else f"{f}: changed and no mutant covers it"
              for f, t in wanted if (f, t) not in proven and not any(x.startswith(f"{f}::") and x.split(": ")[0].endswith(str(t)) for x in needs)]
    parts = [f"tests only: {len(wanted)} changed, each killed by a named mutant"] * bool(wanted) + \
            [f"types only: {', '.join(types)}"] * bool(types)
    return needs, "; ".join(parts), shown


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--repo", "--base", "--since", "--mutants"):
        p.add_argument(name, required=True)
    a = p.parse_args(argv)
    try:
        needs, summary, shown = prove(a.repo, a.base, a.since, a.mutants)
    except (ValueError, OSError) as e:
        print(f"mutant_proof: {e}", file=sys.stderr)
        return 2
    print("\n".join(shown + [f"needs a reviewer: {x}" for x in needs]) or summary)
    if not needs:
        print(f"closes with no new reviewer: {summary}")
    return 1 if needs else 0


if __name__ == "__main__":
    sys.exit(main())
