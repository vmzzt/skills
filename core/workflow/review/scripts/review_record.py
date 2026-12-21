#!/usr/bin/env python3
"""Record a review verdict bound to a diff hash, and check it before shipping.

Usage:
  review_record.py <dir> record --hash H --verdict block|merge-with-fixes|merge --round 1|2 --risk R0..R3
                                [--reviewers "r1,r2"] [--note TEXT] [--owner-ok "dd/mm hh:mm"]
                                [--repo R --base B [--head REF] [--except GLOB]... | --patch-id ID]
  review_record.py <dir> check --hash H [--repo R --base B [--head REF] [--patch-id ID]]

`record --repo --base` computes the patch id of the committed change and stores it, so nobody copies an id;
each `--except` (tests, docs, lint config; one glob per option) also stores the id of the code without
those paths. It exits 2 when the tree has uncommitted work (edited, staged, or new and not ignored: the
patch would not be what was reviewed) or when <dir> is inside that worktree and not ignored (the new file
would change the diff hash).
`check` exits 0 only when the latest record for H has verdict merge, and R3 records carry the owner
OK. Merge-with-fixes means the code will change: the fixed delta gets round 2, recorded with its own hash. Any other hash means the code changed after the review: exit 1.
After a rebase the hash changes, the patch does not: `check --repo --base` computes the current patch id
itself and finds the record by it. A `--patch-id` given there must equal the current one, so a stored id
typed by hand never validates changed code (exit 1; exit 2 without `--repo` and `--base`). The patch holds
commits only: with uncommitted work in the tree a record is found by its hash, never by the patch (exit 1).
`--head` must be the commit checked out in `--repo` (exit 2). `check` exits 3 when the patch differs from
the reviewed one only in its `--except` paths: the verdict stands for the code, review that delta and record it.
`record --round 3` is refused (exit 3).
"""
import argparse
import datetime as dt
import json
import os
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

FILE = "reviews.jsonl"


def git(repo, *args, stdin=None):
    """stdout in bytes: text mode turns CRLF into LF before patch-id sees it, and fails outside UTF-8."""
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, input=stdin)
    if r.returncode != 0:
        err = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError(f"git {args[0]} failed: {err[-1] if err else 'unknown error'}")
    return r.stdout


def current_patch_id(repo, base, head, excepts=()):
    """Same id as ship-wave patch_id_check.py (a skill must work alone, so the few lines are repeated)."""
    try:
        same = git(repo, "rev-parse", "--verify", f"{head}^{{commit}}") == git(repo, "rev-parse", "--verify", "HEAD^{commit}")
    except ValueError as e:
        raise ValueError(f"--head {head}: {e}")
    if not same:
        raise ValueError(f"--head {head} is not the commit checked out in {repo}: check out the code that ships")
    mb = git(repo, "merge-base", base, head).decode("ascii").strip()
    # no textconv and no `ignore` of .gitmodules: the branch never decides what the id sees
    diff = git(repo, "diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=none", "--binary", mb, head,
               "--", ".", *[f":(exclude,glob){g}" for g in excepts])
    if not diff.strip():
        if excepts:
            return ""  # the whole patch is in the excepted paths: there is no code id to compare
        raise ValueError("empty patch: nothing between the merge base and head")
    return git(repo, "patch-id", "--verbatim", stdin=diff).split()[0].decode("ascii")


def uncommitted(repo):
    """True when the tree holds work (edited, staged, or new and not ignored) that no patch has."""
    return bool(git(repo, "status", "--porcelain", "--untracked-files=normal", "--ignore-submodules=none"))


def changes_the_hash(repo, folder):
    """True when a records file in `folder` would be part of the code state of the reviewed worktree."""
    def under(path, top):
        return os.path.commonpath([path, top]) == top
    top = os.path.realpath(os.fsdecode(git(repo, "rev-parse", "--show-toplevel").rstrip(b"\r\n")))
    path = os.path.realpath(os.path.join(folder, FILE))
    common = os.path.realpath(os.path.join(repo, os.fsdecode(git(repo, "rev-parse", "--git-common-dir").rstrip(b"\r\n"))))
    if not under(path, top) or under(path, common):
        return False
    r = subprocess.run(["git", "-C", repo, "check-ignore", "-q", path], capture_output=True)
    return r.returncode != 0


def read(d):
    path = os.path.join(d, FILE)
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            out = [json.loads(line) for line in f if line.strip()]
        if not all(isinstance(x, dict) and {"hash", "verdict", "round", "risk"} <= set(x) for x in out):
            raise ValueError("a line is not a review record")
        return out
    except (OSError, ValueError) as e:
        print(f"review_record: cannot read {path}: {getattr(e, 'strerror', None) or e}", file=sys.stderr)
        raise SystemExit(2)


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dir")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--hash", required=True)
    r.add_argument("--verdict", required=True, choices=["block", "merge-with-fixes", "merge"])
    r.add_argument("--round", required=True, type=int, choices=[1, 2, 3])
    r.add_argument("--risk", required=True, choices=["R0", "R1", "R2", "R3"])
    r.add_argument("--reviewers", default="")
    r.add_argument("--note", default="")
    r.add_argument("--owner-ok", default="")
    r.add_argument("--patch-id", default="")
    r.add_argument("--except", dest="excepts", action="append", default=[], metavar="GLOB")
    c = sub.add_parser("check")
    c.add_argument("--hash", required=True)
    c.add_argument("--patch-id", default="")
    for s in (r, c):
        s.add_argument("--repo", default="")
        s.add_argument("--base", default="")
        s.add_argument("--head", default="HEAD")
    a = p.parse_args(argv)
    if bool(a.repo) != bool(a.base):
        p.error("--repo and --base go together")
    code_id = ""
    if a.cmd == "record":
        if a.excepts and not a.repo:
            p.error("--except needs --repo and --base")
        if a.repo and a.patch_id:
            p.error("--repo and --base compute the patch id; do not pass --patch-id")
        try:
            if a.repo:
                if changes_the_hash(a.repo, a.dir):
                    raise ValueError(f"{a.dir} is inside the reviewed worktree and not ignored: the record would change "
                                     "the diff hash; use a folder outside it, such as <git common dir>/review-records")
                if uncommitted(a.repo):
                    raise ValueError("uncommitted work in the tree: commit it locally (no push) and review that state")
                a.patch_id = current_patch_id(a.repo, a.base, a.head)
                code_id = current_patch_id(a.repo, a.base, a.head, a.excepts) if a.excepts else ""
        except (ValueError, OSError) as e:
            print(f"review_record: {e}", file=sys.stderr)
            return 2
        try:
            os.makedirs(a.dir, exist_ok=True)
        except OSError as e:
            print(f"review_record: cannot create {a.dir}: {e.strerror or e}", file=sys.stderr)
            return 2
    records = read(a.dir)

    if a.cmd == "record":
        if a.round == 3:
            print("third round refused: fix the delta, review round 2 only on the delta")
            return 3
        entry = {"at": dt.datetime.now().isoformat(timespec="seconds"), "hash": a.hash,
                 "verdict": a.verdict, "round": a.round, "risk": a.risk,
                 "reviewers": [x for x in a.reviewers.split(",") if x], "note": a.note,
                 "owner_ok": a.owner_ok, "patch_id": a.patch_id}
        if code_id:
            entry.update(code_id=code_id, excepts=a.excepts)
        try:
            with open(os.path.join(a.dir, FILE), "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as e:
            print(f"review_record: cannot write: {e.strerror or e}", file=sys.stderr)
            return 2
        print(f"recorded: round {a.round} {a.verdict} for {a.hash[:12]}")
        return 0

    if a.patch_id and not a.repo:
        print("review_record: --patch-id on check needs --repo and --base: the current patch is computed, "
              "never taken from the caller", file=sys.stderr)
        return 2
    current, dirty, delta = "", False, []
    if a.repo:
        try:
            current = current_patch_id(a.repo, a.base, a.head)
            dirty = uncommitted(a.repo)
            if not dirty:
                delta = [x for x in records if x.get("code_id") and x.get("excepts")
                         and current_patch_id(a.repo, a.base, a.head, x["excepts"]) == x["code_id"]]
        except (ValueError, OSError) as e:
            print(f"review_record: {e}", file=sys.stderr)
            return 2
        if a.patch_id and current != a.patch_id:
            print(f"patch id {a.patch_id[:12]} is not the current patch ({current[:12]}). Code changed after review.")
            return 1
    mine = [x for x in records if x["hash"] == a.hash]
    only_delta = False
    if not mine and dirty:
        print(f"NO review for current diff {a.hash[:12]}: uncommitted work in the tree is in no reviewed patch; "
              "commit it (or ignore or remove it), then check again")
        return 1
    if not mine and current:
        mine = [x for x in records if x.get("patch_id") == current]
        if mine:
            print(f"hash {a.hash[:12]} is new but the patch {current[:12]} is the one reviewed (rebase)")
        else:
            mine, only_delta = delta, bool(delta)
    if not mine:
        last = records[-1]["hash"][:12] if records else "none"
        print(f"NO review for current diff {a.hash[:12]} (last reviewed: {last}). Code changed after review.")
        return 1
    last = mine[-1]
    if last["verdict"] != "merge":
        print(f"review for {a.hash[:12]} is '{last['verdict']}' (round {last['round']}): not shippable")
        return 1
    if last["risk"] == "R3" and not last.get("owner_ok"):
        print(f"R3 review for {a.hash[:12]} has no owner OK recorded")
        return 1
    if only_delta:
        print(f"review stands for the code only: the patch differs in {', '.join(last['excepts'])}; "
              "review that delta and record it")
        return 3
    print(f"review valid: round {last['round']} {last['verdict']} {last['risk']} for {a.hash[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
