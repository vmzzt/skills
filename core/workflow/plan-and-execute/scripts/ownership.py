#!/usr/bin/env python3
"""Check file ownership of a parallel round against the changes in a worktree.

owners.txt format, one agent per line (blank lines and # comments ignored):
    <agent> <glob> [<glob> ...]
Globs are matched against repo-relative paths with fnmatch ("src/invites/*", "tests/**").

Checks:
  1. owners.txt itself: the same literal glob owned by two agents.
  2. Each changed file (diff <base>...HEAD plus uncommitted and untracked) has exactly one owner. A
     rename counts as two files: the one that left and the one that came.
  3. With --by <agent>=<branch>, files changed on that branch are all owned by that agent; the
     uncommitted and untracked files count too when the worktree has that branch checked out. Without
     --by the last line says that who changed each file was not checked.

Usage:
  ownership.py owners.txt --worktree <path> --base <ref> [--by agent=branch ...] [--json]
  ownership.py owners.txt --files a.ts b.ts            # check an explicit list
Exit 0 clean, 1 problems, 2 usage or git error, or no changed file to read (not covered, never clean).
"""
import argparse
import fnmatch
import json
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
        super().__init__(*args, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)


def load_owners(path):
    owners, seen, problems = [], {}, []
    for n, line in enumerate(open(path, encoding="utf-8"), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            problems.append(f"owners.txt:{n}: expected '<agent> <glob> ...'")
            continue
        agent, globs = parts[0], parts[1:]
        for g in globs:
            if g in seen and seen[g] != agent:
                problems.append(f"glob '{g}' owned by both {seen[g]} and {agent}")
            seen[g] = agent
        owners.append((agent, globs))
    return owners, problems


def match(path, glob):
    return fnmatch.fnmatch(path, glob) or (glob.endswith("/**") and path.startswith(glob[:-3] + "/"))


def owners_of(path, owners):
    return sorted({a for a, globs in owners if any(match(path, g) for g in globs)})


def git(wt, *args):
    r = subprocess.run(["git", "-C", wt, *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return [l for l in r.stdout.split("\0") if l]


def changed_files(wt, base, head="HEAD", include_worktree=True):
    files = set(git(wt, "diff", "-z", "--no-renames", "--name-only", f"{base}...{head}"))
    if include_worktree:
        files |= set(git(wt, "diff", "-z", "--no-renames", "--name-only", "HEAD"))
        files |= set(git(wt, "ls-files", "-z", "--others", "--exclude-standard"))
    return sorted(files)


def checked_out(wt):
    """The branch the worktree has checked out, or None (detached HEAD)."""
    r = subprocess.run(["git", "-C", wt, "symbolic-ref", "-q", "--short", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() or None


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("owners")
    p.add_argument("--worktree")
    p.add_argument("--base")
    p.add_argument("--files", nargs="*")
    p.add_argument("--by", action="append", default=[], help="agent=branch")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        owners, problems = load_owners(a.owners)
    except (OSError, UnicodeDecodeError) as e:
        print(f"error: {a.owners}: {e}", file=sys.stderr)
        return 2
    try:
        if a.files is not None:
            files = sorted(set(a.files))
        elif a.worktree and a.base:
            files = changed_files(a.worktree, a.base)
        else:
            print("error: give --files or --worktree with --base", file=sys.stderr)
            return 2
        fronts = []
        for spec in a.by:
            if "=" not in spec or not (a.worktree and a.base):
                print("error: --by needs agent=branch and --worktree/--base", file=sys.stderr)
                return 2
            agent, branch = spec.split("=", 1)
            by_files = changed_files(a.worktree, a.base, branch, include_worktree=branch == checked_out(a.worktree))
            if not by_files:
                print(f"not covered: {branch} changes no file since {a.base}", file=sys.stderr)
                return 2
            fronts.append((agent, branch, by_files))
        # the worktree may be the conductor's, still at the base: the files of each branch count too
        files = sorted(set(files).union(*(f for _, _, f in fronts)))
        if not files:
            print("not covered: no changed file to check (is --base the merge base of this front?)", file=sys.stderr)
            return 2
        rows = []
        for f in files:
            o = owners_of(f, owners)
            rows.append({"file": f, "owners": o})
            if not o:
                problems.append(f"{f}: no owner")
            elif len(o) > 1:
                problems.append(f"{f}: several owners {', '.join(o)}")
        for agent, branch, by_files in fronts:
            for f in by_files:
                if agent not in owners_of(f, owners):
                    problems.append(f"{f}: changed on {branch} by {agent}, who does not own it")
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps({"files": rows, "problems": problems}, indent=2))
    else:
        for r in rows:
            print(f"{r['file']:60s} {', '.join(r['owners']) or '-'}")
        for pr in problems:
            print(f"PROBLEM: {pr}")
        ok = "OK" if a.by else "OK: one owner per file; who changed each file not checked (pass --by <agent>=<branch>)"
        print(ok if not problems else f"{len(problems)} problem(s)")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
