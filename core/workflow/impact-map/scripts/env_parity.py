#!/usr/bin/env python3
"""env_parity.py: every environment variable the diff starts reading must exist in every environment.

Usage: env_parity.py <repo> <base-ref> --env NAME=PATH [--env NAME=PATH ...] [--ignore VAR ...]

Reads the added lines of `git diff <merge-base>..HEAD`, collects variable names read through common
APIs (process.env, os.environ, os.getenv, getenv, env::var, GetEnvironmentVariable, config get),
and searches each name as a whole word in every PATH (file or directory, read recursively).
PATH may live in another repository (the deploy or config repo). Exit 0: every name found in every
environment. Exit 1: a name is missing somewhere (table printed). Exit 2: usage error.
"""
import argparse, os, re, subprocess, sys

PATTERNS = [
    r"process\.env\.([A-Z][A-Z0-9_]+)", r"process\.env\[['\"]([A-Z][A-Z0-9_]+)['\"]\]",
    r"os\.environ\[['\"]([A-Z][A-Z0-9_]+)['\"]\]", r"os\.environ\.get\(\s*['\"]([A-Z][A-Z0-9_]+)['\"]",
    r"os\.getenv\(\s*['\"]([A-Z][A-Z0-9_]+)['\"]", r"\bgetenv\(\s*['\"]([A-Z][A-Z0-9_]+)['\"]",
    r"env::var\(\s*\"([A-Z][A-Z0-9_]+)\"", r"GetEnvironmentVariable\(\s*\"([A-Z][A-Z0-9_]+)\"",
    r"config(?:Service)?\.get(?:<[^>]*>)?\(\s*['\"]([A-Z][A-Z0-9_]+)['\"]",
]
RX = [re.compile(p) for p in PATTERNS]


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if r.returncode:
        print(f"env_parity: git {' '.join(args)} failed: {r.stderr.strip()}", file=sys.stderr)
        sys.exit(2)
    return r.stdout


def names_in_diff(repo, base):
    mb = git(repo, "merge-base", base, "HEAD").strip()
    diff = git(repo, "diff", "-U0", f"{mb}..HEAD")
    found = set()
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            for rx in RX:
                found.update(rx.findall(line))
    return found


def text_of(path):
    if os.path.isfile(path):
        paths = [path]
    else:
        paths = [os.path.join(d, f) for d, _, fs in os.walk(path) if "/.git" not in d for f in fs]
    out = []
    for p in paths:
        try:
            with open(p, errors="ignore") as fh:
                out.append(fh.read())
        except OSError:
            pass
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo"); ap.add_argument("base")
    ap.add_argument("--env", action="append", default=[], metavar="NAME=PATH")
    ap.add_argument("--ignore", action="append", default=[])
    a = ap.parse_args()
    if not os.path.isdir(a.repo):
        ap.error(f"repository not found: {a.repo}")
    envs = []
    for e in a.env:
        if "=" not in e:
            ap.error(f"--env needs NAME=PATH, got {e!r}")
        n, p = e.split("=", 1)
        if not os.path.exists(p):
            ap.error(f"path not found for {n}: {p}")
        envs.append((n, text_of(p)))
    if not envs:
        ap.error("at least one --env NAME=PATH")
    names = sorted(names_in_diff(a.repo, a.base) - set(a.ignore))
    if not names:
        print("no new environment variable read in the diff"); return 0
    missing = 0
    print("| variable | " + " | ".join(n for n, _ in envs) + " |")
    for v in names:
        row = []
        for _, txt in envs:
            ok = re.search(rf"(?<![A-Z0-9_]){re.escape(v)}(?![A-Z0-9_])", txt) is not None
            missing += not ok
            row.append("ok" if ok else "MISSING")
        print(f"| {v} | " + " | ".join(row) + " |")
    print(f"missing={missing}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
