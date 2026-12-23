#!/usr/bin/env python3
"""How many reviewers an R3 diff needs: one that covers the three seats (compact) or three.

Usage: review_seats.py --repo WORKTREE --base REF [--head REF]

Compact is a closed list of what may change, on the commits since the merge base:
  * a time limit: the number of a plain `timeout` or `deadline` key, positive before and after;
  * the text of a log call, one plain literal for another, with every argument as it was;
  * a whole-line comment that no tool obeys, outside any string or block that could give it a meaning;
  * a document (.md, .rst) that no agent obeys, and a type declaration (.d.ts, .pyi).
At most 60 changed code lines, added plus removed. Every other line and file is three seats: a workflow, a lockfile, a
test, an unknown language, a moved file, a new mode, and any path that fast-lane/scripts/risk_scan.py marks. In doubt, three.
A stack is measured whole: when the base is not on an integration branch, the count starts at the nearest one.
Prints one `needs three seats: <path>:<line>` per reason, never the text of the line: it may hold a secret.
review_record.py runs the same measure at R3.
Exit 0 compact; 1 three seats; 2 not measured (uncommitted work, empty diff, bad ref, no integration branch): three seats.
"""
import argparse
import io
import json
import os
import re
import subprocess
import sys
import tokenize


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


LIMIT = 60
SEATS = 3  # Spec, Guard, Security
TRUNKS = ("main", "master", "dev", "develop", "trunk", "before")  # `before`: the base of snapshot_repo.py
TEST = re.compile(r"(^|/)(tests?|__tests__)/|(^|/)test_[^/]*\.py$|_test\.(py|go)$|\.(test|spec)\.[^/]+$|Tests\.cs$", re.I)
TYPES = re.compile(r"\.d\.[cm]?ts$|\.pyi$")
PROSE = re.compile(r"\.(md|rst)$", re.I)
OBEYED = re.compile(r"(^|/)(CLAUDE|AGENTS|GEMINI|SKILL)(\.\w+)*\.md$|(^|/)(prompts?|skills|agents|commands|rules|references|\.[^/]+)/", re.I)
CI = re.compile(r"^\.github/|(^|/)action\.ya?ml$|\.gitlab-ci|azure-pipelines|(^|/)\.circleci/|bitbucket-pipelines|(^|/)\.drone\.ya?ml$"
                r"|(^|/)\.buildkite/")
COMMENT = {**dict.fromkeys("py sh bash yaml yml toml".split(), "#"),
           **dict.fromkeys("js jsx ts tsx mjs cjs mts cts cs rs go java kt swift c h cc cpp hpp".split(), "//"), "json": None}
# a comment that a compiler, a linter or a runner reads is code
DIRECTIVE = re.compile(r"[@!]|\w:\w|\*/.|noqa|nosec|nosem|\w+:\s*ignore|lint|pragma|pyright|mypy|ruff|coding[:=]|istanbul|prettier|shellcheck"
                       r"|sourcemap|syntax\s*=|reference|\+build|#include|clang|format|\b(disable|enable|ignore|allow|skip)", re.I)
# what may open a string or a block of several lines: from there on, a comment may be data
OPENS = re.compile(r"\"\"\"|\'\'\'|`|<<|@\"|\"@|r#*\"|/\*(?!.*\*/)|[|>][-+\d]*\s*$|\\$")
WAIT = r"(?:(?:default|max|request|connect|connection|read|write|http|client|server|socket|job|step|test|query|poll)[_-]?)*(?:timeout|deadline)" \
       r"(?:[_-]?(?:ms|millis|milliseconds|s|secs?|seconds?|mins?|minutes?))?"
TIME = re.compile(r"(\s*(?:(?:export|const|let|var|final|static|readonly|private|public|int|long|double|float)\s+)*([\"']?)" + WAIT +
                  r"\2\s*(?::=|=|:)\s*[\"']?)(\d[\d_]*(?:\.\d+)?)((?:ms|s|m|h)?[\"']?\s*[,;]?\s*)", re.I)
LOG = re.compile(r"(\s*(?:(?:self|this)\.)?_?(?:log|logger|logging|console)\.(?:log|trace|debug|info|warn|warning|error|exception|fatal|critical"
                 r"|Log(?:Trace|Debug|Information|Warning|Error|Critical))\()(\"[^\"\\{}$%`]*\"|'[^'\\{}$%`]*')(\s*[,)].*)")
SIGNALS = {"T3": "stored data", "T4": "login, permission or secret", "T5": "money", "T6": "personal data",
           "T7": "infrastructure, CI or agent instructions", "T8": "dependency", "T13": "stored data"}


def git(repo, *args):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C")
    r = subprocess.run(["git", "-C", repo, "-c", "core.quotepath=off", *args], capture_output=True, env=env)
    if r.returncode != 0:
        err = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError(f"git {args[0]} failed: {err[-1] if err else 'unknown error'}")
    return r.stdout.decode("utf-8", "surrogateescape")


def paths(repo, *args):
    return [p for p in git(repo, *args, "-z").split("\0") if p]


def is_test(path):
    return bool(TEST.search(path))


def ancestor(repo, a, b):
    return subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", a, b], capture_output=True).returncode == 0


def start(repo, base, head):
    """(commit the count starts at, True when the base is itself an open branch: a stack)."""
    git(repo, "rev-parse", "--verify", "--end-of-options", base + "^{commit}")
    refs = git(repo, "for-each-ref", "--format=%(refname)", "refs/remotes/origin/HEAD",
               *[f"refs/{where}/{name}" for name in TRUNKS for where in ("remotes/origin", "heads")]).split()
    if any(ancestor(repo, base, r) for r in refs):
        return git(repo, "merge-base", base, head).strip(), False
    found = [git(repo, "merge-base", r, head).strip() for r in refs if not ancestor(repo, head, r)]
    if not found:
        raise ValueError(f"{base} is on no integration branch ({', '.join(TRUNKS[:-1])}, origin/HEAD): the size of a stack is unknown")
    return min(found, key=lambda c: int(git(repo, "rev-list", "--count", f"{c}..{head}"))), True


def changed_files(repo, merge_base, head):
    """(status, path, True when the mode is a plain file that did not change) of each changed file."""
    raw = iter(git(repo, "diff", "--raw", "--no-renames", "--no-abbrev", "-z", merge_base, head).split("\0")[:-1])
    files = []
    for entry in raw:
        old, new, _, _, status = entry[1:].split(" ")
        files.append((status, next(raw), {old, new} - {"000000"} == {"100644"} or old == new == "100755"))
    return files


def content(repo, commit, path):
    return git(repo, "show", f"{commit}:{path}").split("\n")


def comments(ext, lines):
    """Line numbers of the whole-line comments that surely are comments, and that no tool obeys."""
    mark = COMMENT[ext]
    if ext == "py":
        try:
            tokens = tokenize.generate_tokens(io.StringIO("\n".join(lines)).readline)
            plain = {t.start[0] for t in tokens if t.type == tokenize.COMMENT and not t.line[:t.start[1]].strip()}
        except (tokenize.TokenError, SyntaxError):
            return set()
    else:
        code = [i for i, s in enumerate(lines, 1) if (OPENS.search(s) or s.count("'") % 2 or s.count('"') % 2) and not (mark and s.strip().startswith(mark) and not s.endswith("\\"))
                and not block_end(lines, i)]
        plain = set(range(1, min(code, default=len(lines)) + (not code)))
    found = {n for n in plain if mark and lines[n - 1].strip().startswith(mark) and not DIRECTIVE.search(lines[n - 1])}
    if mark == "//":
        for n in sorted(plain):
            end = block_end(lines, n)
            if end:
                found |= set(range(n, end + 1))
    return found


def block_end(lines, n):
    """Last line of a /* */ that starts line n, is alone on its lines and closes; 0 when line n is not one."""
    if not lines[n - 1].strip().startswith("/*"):
        return 0
    for i in range(n, len(lines) + 1):
        s = lines[i - 1].strip()
        if DIRECTIVE.search(s.replace("*/", "")) or (i > n and not s.startswith("*")):
            return 0
        if "*/" in s:
            return i if s.endswith("*/") and s.count("*/") == 1 else 0
    return 0


def same_but(old, new):
    """True when only the number of a time limit, or the text of a log literal, differs."""
    a, b = TIME.fullmatch(old), TIME.fullmatch(new)
    if a and b:
        return a[1] == b[1] and min(float(a[3]), float(b[3])) > 0
    a, b = LOG.fullmatch(old), LOG.fullmatch(new)
    return bool(a and b and (a[1], a[2][0], a[3]) == (b[1], b[2][0], b[3]))


def read_file(repo, merge_base, head, path):
    """(changed code lines, places that need three seats) of one changed file of a known language."""
    ext = path.rsplit(".", 1)[-1].lower()
    sides = [content(repo, c, path) for c in (merge_base, head)]
    free = [comments(ext, lines) for lines in sides]
    count, places = 0, []
    diff = git(repo, "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "-U0", merge_base, head, "--", f":(literal){path}")
    hunks = re.findall(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))?", diff, re.M)
    for h in hunks:
        rows = []
        for lines, plain, at, n in ((sides[0], free[0], h[0], h[1]), (sides[1], free[1], h[2], h[3])):
            numbers = range(int(at), int(at) + int(n or 1))
            rows.append([(i, lines[i - 1]) for i in numbers if i not in plain])
        count += len(rows[0]) + len(rows[1])
        if len(rows[0]) != len(rows[1]) or not all(same_but(a, b) for (_, a), (_, b) in zip(*rows)):
            places.append(f"{path}:{(rows[1] or [(h[2], '')])[0][0]}: a line that is not on the closed list")
    return count, places or ([] if hunks else [f"{path}: its change cannot be read"])


def judge(repo, merge_base, head, status, path, plain):
    """(changed code lines, reasons) of one changed file."""
    if not plain:
        return 0, [f"{path}: link, submodule, executable file or new mode"]
    if git(repo, "diff", "--numstat", "--no-renames", merge_base, head, "--", f":(literal){path}").startswith("-"):
        return 0, [f"{path}: binary"]
    if TYPES.search(path) or PROSE.search(path) and not OBEYED.search(path):
        return 0, []
    if status != "M" or CI.search(path) or is_test(path) or path.rsplit(".", 1)[-1].lower() not in COMMENT:
        return 0, [f"{path}: a file that is not on the closed list"]
    return read_file(repo, merge_base, head, path)


def scan(repo, base, head):
    """Reasons that fast-lane's router gives by path or by a destructive statement."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "fast-lane", "scripts", "risk_scan.py")
    if not os.path.isfile(script):
        return ["the paths were not judged: fast-lane/scripts/risk_scan.py is not beside this skill"]
    r = subprocess.run([sys.executable, "-I", script, "--repo", repo, "--base", base, "--head", head], capture_output=True, text=True)
    try:
        out = json.loads(r.stdout)
        if r.returncode == 2 or "signals" not in out:
            raise ValueError(out.get("error", "no signals"))
    except ValueError as e:
        return [f"the paths were not judged: risk_scan.py: {e}"]
    found = [f"{re.split('[:;] confirm', s['evidence'])[0]}: {SIGNALS[s['trigger']]} (risk_scan {s['trigger']})"
             for s in out["signals"] if s["trigger"] in SIGNALS]
    return found + ([f"risk_scan.py is incomplete: {w}" for w in out["warnings"]] if out["incomplete"] else [])


def measure(repo, base, head="HEAD"):
    """{lines, stack, blocks}; ValueError when there is nothing to count or the tree is not committed."""
    if git(repo, "status", "--porcelain", "--untracked-files=normal", "--ignore-submodules=none"):
        raise ValueError("uncommitted work in the tree: commit it locally (no push), then count")
    first, stack = start(repo, base, head)
    files = changed_files(repo, first, head)
    if not files:
        raise ValueError("empty diff: nothing committed between the merge base and the head")
    read = [judge(repo, first, head, *f) for f in files]
    total = sum(n for n, _ in read)
    size = [f"{total} changed code lines, more than {LIMIT}"] if total > LIMIT else []
    return {"lines": total, "stack": f"stack: counted from {first[:12]}, not from {base}" if stack else "",
            "blocks": size + [b for _, found in read for b in found] + scan(repo, first, head)}


def compact(m):
    """The reason to write in the record when one reviewer may cover the three seats, else an empty string."""
    return "" if m["blocks"] else (f"compact: {m['lines']} changed code lines, at most {LIMIT}; only time limits, log text, comments, "
                                   "documents or type declarations")


def shown(m, most=20):
    """The reasons to print: the first ones, and how many are left."""
    b = m["blocks"]
    return [m["stack"]] * bool(m["stack"]) + [f"needs three seats: {x}" for x in b[:most]] + [f"and {len(b) - most} more"] * (len(b) > most)


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repo", required=True)
    p.add_argument("--base", required=True)
    p.add_argument("--head", default="HEAD")
    a = p.parse_args(argv)
    try:
        m = measure(a.repo, a.base, a.head)
    except (ValueError, OSError) as e:
        print(f"review_seats: not measured, so {SEATS} seats: {e}", file=sys.stderr)
        return 2
    why = compact(m)
    print("\n".join(shown(m) + [f"seats: 1 ({why})" if why else f"seats: {SEATS} (Spec, Guard, Security)"]))
    return 0 if why else 1


if __name__ == "__main__":
    sys.exit(main())
