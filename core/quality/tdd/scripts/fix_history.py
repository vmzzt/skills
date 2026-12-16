#!/usr/bin/env python3
"""List commits that look like bug fixes of the given paths: the first step of mutation from the bug
history (tdd references/historical-mutation.md). A candidate list for a person or an agent to read,
never a verdict.

Score of a commit message (case insensitive, whole words):
  +1 per fault word found: fix, fixes, fixed, bug, crash, overflow, underflow, off-by-one,
     off by one, race, deadlock, leak, null, nil, regression, wrong, incorrect, broken, hang,
     corrupt, cve, boundary, uninitialized, double
  +1 when the subject has the Conventional Commits type fix (`fix:` or `fix(<scope>):`)
  -2 once when the subject has a non-fix type (docs, test, ci, build, chore, style, refactor, perf)
  -2 per noise word found in the subject: typo, lint, formatting, rename, bump, revert, wip
A commit is kept when its score reaches --min-score, it is not a merge, it touches at least one of
--paths and it changes at most --max-lines lines in total, counting every file of the commit (big
commits are rarely one fix). A path that matches no tracked file is reported on stderr. A repository
with no commit prints "0 candidate(s), no history" and exits 0.

Usage:
  fix_history.py --paths a.py,src/b/ [--repo .] [--since 2024-01-01] [--min-score 2]
                 [--max-lines 80] [--limit 20] [--json]
Prints one row per candidate, best score first (newest first on a tie): sha date score lines | matched words | subject.
Exit 0 on success (also with no candidate), 2 on usage error (not a git repository, bad option).
"""
import argparse
import json
import re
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
        setattr(namespace, self.dest, values if self.nargs != 0 else True)


class OnceParser(argparse.ArgumentParser):
    """Every option accepts one occurrence, including aliases for help."""

    def __init__(self, *args, **kwargs):
        add_help = kwargs.pop("add_help", True)
        super().__init__(*args, add_help=False, allow_abbrev=False, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)
        if add_help:
            self.add_argument("-h", "--help", action=Once, nargs=0, help="show this help message and exit")

    def parse_args(self, args=None, namespace=None):
        # Required arguments apply to a run, but still validate all supplied options for help.
        required = [action for action in self._actions if action.required]
        for action in required:
            action.required = False
        try:
            parsed = super().parse_args(args, namespace)
        finally:
            for action in required:
                action.required = True
        if getattr(parsed, "help", False):
            self.print_help()
            self.exit()
        missing = [action.option_strings[0] for action in required if getattr(parsed, action.dest) is None]
        if missing:
            self.error(f"required arguments: {', '.join(missing)}")
        return parsed

FAULT = ["fix", "fixes", "fixed", "bug", "crash", "overflow", "underflow", "off-by-one", "off by one",
         "race", "deadlock", "leak", "null", "nil", "regression", "wrong", "incorrect", "broken", "hang",
         "corrupt", "cve", "boundary", "uninitialized", "double"]
NOISE = ["typo", "lint", "formatting", "rename", "bump", "revert", "wip"]
TYPE = re.compile(r"^\s*([a-z]+)(\([^)]*\))?!?:")
NON_FIX_TYPES = {"docs", "test", "ci", "build", "chore", "style", "refactor", "perf"}
SEP = "\x1e"


def die(msg):
    print(f"fix_history.py: {msg}", file=sys.stderr)
    sys.exit(2)


def words(text, vocab):
    low = text.lower()
    return [w for w in vocab if re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", low)]


def score(subject, body):
    hits = words(subject + "\n" + body, FAULT)
    noise = words(subject, NOISE)
    m = TYPE.match(subject.lower())
    bonus = 0
    if m and m.group(1) == "fix":
        bonus = 1
    elif m and m.group(1) in NON_FIX_TYPES:
        noise.append(m.group(1) + ":")
    return len(hits) + bonus - 2 * len(noise), hits, noise


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if r.returncode != 0:
        die(r.stderr.strip().splitlines()[0] if r.stderr.strip() else f"git {args[0]} failed")
    return r.stdout


def main():
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--paths", required=True, help="comma list of files or folders")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--since")
    ap.add_argument("--min-score", type=float, default=2)
    ap.add_argument("--max-lines", type=int, default=80)
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--json", action=Once, nargs=0)
    a = ap.parse_args()
    paths = [p.strip() for p in a.paths.split(",") if p.strip()]
    if not paths:
        die("--paths is empty")
    if a.max_lines < 1 or a.limit < 1:
        die("--max-lines and --limit must be 1 or more")
    if git(a.repo, "rev-parse", "--is-inside-work-tree").strip() != "true":
        die(f"{a.repo} is not a git work tree")
    if subprocess.run(["git", "-C", a.repo, "rev-parse", "-q", "--verify", "HEAD"],
                      capture_output=True).returncode != 0:
        print(f"fix_history: 0 candidate(s), no history in {a.repo}; skip mutation from the bug history")
        return 0
    for p in paths:
        if not git(a.repo, "log", "-1", "--format=%H", "--", p).strip():
            print(f"fix_history.py: warning: no commit touches {p} (check the path)", file=sys.stderr)
    args = ["log", "--no-merges", "--full-diff", "--numstat", f"--format={SEP}%H%x1f%ad%x1f%s%x1f%b%x1f", "--date=short"]
    if a.since:
        args.append(f"--since={a.since}")
    out = git(a.repo, *args, "--", *paths)
    rows = []
    for chunk in out.split(SEP)[1:]:
        parts = chunk.split("\x1f")
        if len(parts) < 5:
            continue
        sha, date, subject, body, stat = parts[0], parts[1], parts[2], parts[3], parts[4]
        lines, files = 0, []
        for ln in stat.strip().splitlines():
            f = ln.split("\t")
            if len(f) == 3:
                lines += sum(int(x) for x in f[:2] if x.isdigit())
                files.append(f[2])
        s, hits, noise = score(subject, body)
        if s < a.min_score or lines > a.max_lines:
            continue
        rows.append({"sha": sha, "date": date, "score": s, "lines": lines, "files": files,
                     "matched": hits, "noise": noise, "subject": subject})
    rows.sort(key=lambda r: r["date"], reverse=True)
    rows.sort(key=lambda r: -r["score"])                 # best score first, newest first on a tie
    rows = rows[:a.limit]
    if a.json:
        print(json.dumps(rows, indent=2))
        return 0
    for r in rows:
        print(f"{r['sha'][:12]} {r['date']} score={r['score']:g} lines={r['lines']} | "
              f"{','.join(r['matched'])}{' -' + ','.join(r['noise']) if r['noise'] else ''} | {r['subject']}")
    print(f"fix_history: {len(rows)} candidate(s) for {', '.join(paths)}; read each commit before using it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
