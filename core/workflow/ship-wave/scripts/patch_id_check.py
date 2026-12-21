#!/usr/bin/env python3
"""Bind a verdict (review, client-sim) to the patch, not to a SHA.

Usage:
  patch_id_check.py id <repo> <base> [<head>] [--except GLOB]...
  patch_id_check.py check <repo> <base> [<head>] --patch-id ID [--code-id ID] [--except GLOB]...

`id` prints the `git patch-id --verbatim` of the change `merge-base(base, head)..head` (head defaults to
HEAD; white space and line ends count, so an indentation or CRLF change moves the id) and, when `--except`
is given, a second id of the same change without those paths (tests, docs, lint config; one
glob per `--except`, quoted: 'tests/**'). Record both in the verdict.
`check` compares the current ids with the recorded ones. Exit 0: same patch, the verdict stands (a
rebase moves SHAs, not the patch). Exit 3: the patch differs only in the excepted paths; the verdict
stands for the code, the delta needs fresh checks. Exit 1: the patch changed, the verdict is stale.
Exit 2: usage error (bad repo or ref, empty patch).
The patch holds commits only. When head is the checked-out commit, uncommitted work in the tree (edited,
staged, or new and not ignored) is refused: `check` exits 1, `id` exits 2. Commit it, or ignore or remove it.
"""
import argparse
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


class Usage(Exception):
    pass


def git(repo, *args, stdin=None):
    """stdout in bytes: text mode turns CRLF into LF before patch-id sees it, and fails outside UTF-8."""
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, input=stdin)
    if r.returncode != 0:
        err = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Usage(f"git {args[0]} failed: {err[-1] if err else 'unknown error'}")
    return r.stdout


def uncommitted(repo, head):
    """True when head is the checked-out commit and the tree holds work that no commit, so no patch, has."""
    if git(repo, "rev-parse", "--verify", f"{head}^{{commit}}") != git(repo, "rev-parse", "--verify", "HEAD^{commit}"):
        return False
    return bool(git(repo, "status", "--porcelain", "--untracked-files=normal", "--ignore-submodules=none"))


def patch_id(repo, base, head, excepts):
    mb = git(repo, "merge-base", base, head).decode("ascii").strip()
    spec = ["--", "."] + [f":(exclude,glob){g}" for g in excepts]
    # no textconv and no `ignore` of .gitmodules: the branch never decides what the id sees
    diff = git(repo, "diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=none", "--binary", mb, head, *spec)
    if not diff.strip():
        raise Usage("empty patch: nothing between the merge base and head" +
                    (" outside the excepted paths" if excepts else ""))
    out = git(repo, "patch-id", "--verbatim", stdin=diff).split()
    return out[0].decode("ascii")


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("id", "check"):
        s = sub.add_parser(name)
        s.add_argument("repo")
        s.add_argument("base")
        s.add_argument("head", nargs="?", default="HEAD")
        s.add_argument("--except", dest="excepts", action="append", default=[], metavar="GLOB",
                       help="one glob, quoted; repeat the option for another: [--except GLOB]...")
        if name == "check":
            s.add_argument("--patch-id", required=True)
            s.add_argument("--code-id")
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        full = patch_id(a.repo, a.base, a.head, [])
        code = patch_id(a.repo, a.base, a.head, a.excepts) if a.excepts else full
        dirty = uncommitted(a.repo, a.head)
    except (Usage, OSError) as e:
        print(f"patch_id_check: {e}", file=sys.stderr)
        return 2
    if dirty:
        print(f"{'patch_id_check' if a.cmd == 'id' else 'stale verdict'}: uncommitted work in the tree is in no patch; "
              "commit it (or ignore or remove it), then run again", file=sys.stderr if a.cmd == "id" else sys.stdout)
        return 2 if a.cmd == "id" else 1
    if a.cmd == "id":
        print(full, code)
        return 0
    if full == a.patch_id:
        print(f"same patch ({full[:12]}): the verdict stands")
        return 0
    if a.code_id and a.excepts and code == a.code_id:
        print(f"patch differs only in excepted paths ({', '.join(a.excepts)}): the verdict stands for the code; "
              "fresh checks on the delta")
        return 3
    print(f"stale verdict: recorded patch {a.patch_id[:12]}, current {full[:12]}; the change needs fresh checks")
    return 1


if __name__ == "__main__":
    sys.exit(main())
