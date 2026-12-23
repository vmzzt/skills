#!/usr/bin/env python3
"""Record a review verdict bound to a diff hash, and check it before shipping.

Usage:
  review_record.py <dir> record --hash H --verdict block|merge-with-fixes|merge --round 1|2 --risk R0..R3
                                [--reviewers "r1,r2"] [--note TEXT] [--owner-ok "dd/mm hh:mm"]
                                [--repo R --base B [--head REF] [--except GLOB]... | --patch-id ID]
                                [--holds critical|regression|data|fix-failed] [--follow-up "Important|Optional: ITEM - OWNER"]...
                                [--confirms HASH]
  review_record.py <dir> check --hash H [--repo R --base B [--head REF] [--patch-id ID]]

`record --repo --base` computes the patch id of the committed change and stores it, so nobody copies an id;
each `--except` (tests, docs, lint config; one glob per option) also stores the id of the code without
those paths. Its one use is exit 3 of `check`: the delta to read is only in them. It never lowers the number of reviewers. It exits 2 when the tree has uncommitted work (edited, staged, or new and not ignored: the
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

What the rules of review do not allow is not recorded (exit 3, with the way out):
  * R3 with no --repo and --base, or with fewer than three different --reviewers, in every round.
  * a --follow-up that does not start with `Important: ` or `Optional: `. A Critical holds the merge (round 2: --holds critical).
  * round 1 with verdict merge and an `Important: ` follow-up: it is fixed in this PR, or it blocks (review Step 3).
  * round 2 with no round 1 in <dir>.
  * round 2 with a verdict that holds the merge and no --holds: critical, regression (breaks what worked), data (loses or
    exposes data), fix-failed (the fix asked for does not fix). The rest merges with one --follow-up per item.
  * --confirms HASH, the last step of round 2, by a reviewer who is not in the round 2 record that held.
  * --round 3.
This script writes nothing in the repository: with <dir> outside it, `.git` stays as it was.
"""
import argparse
import datetime as dt
import json
import os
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
        setattr(namespace, self.dest, values)


class OnceParser(argparse.ArgumentParser):
    """ArgumentParser whose value options (action store) each accept one occurrence."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)

FILE = "reviews.jsonl"
SEATS = 3  # Spec, Guard, Security (review Step 1, R3)
HOLDS = {"regression": "breaks what worked", "data": "loses or exposes data", "fix-failed": "the fix asked for does not fix",
         "critical": "a Critical confirmed with its scenario, inside or outside the delta"}
# a closed list: how a follow-up starts. Nothing is searched in its text
FOLLOW_UP = ("Important: ", "Optional: ")


def git(repo, *args, stdin=None):
    """stdout in bytes: text mode turns CRLF into LF before patch-id sees it, and fails outside UTF-8."""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")  # `git status` would refresh .git/index
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, input=stdin, env=env)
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
    return patch_id(repo, base, head, excepts)


def patch_id(repo, base, head, excepts=()):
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


def seats_of(names):
    """(refusal, seats) at R3: three different reviewers, in every round and whatever the --except paths."""
    if len(names) >= SEATS:
        return "", str(len(names))
    return f"R3 needs {SEATS} different --reviewers (Spec, Guard, Security), {len(names)} named", ""


def confirmed(a, names, records):
    """(refusal, seats) of the last step of round 2: who asked for the fix confirms that it went in."""
    held = [x for x in records if x["hash"] == a.confirms or (len(a.confirms) >= 12 and x["hash"].startswith(a.confirms))]
    if not held or held[-1]["round"] != 2 or held[-1]["verdict"] == "merge":
        return f"--confirms {a.confirms[:12]}: no round 2 record with that hash holds the merge", ""
    asked = held[-1].get("reviewers", [])
    if not names or not set(names) <= set(asked):
        return f"the fix is confirmed by who asked for it: {', '.join(asked) or 'that record names no reviewer'}", ""
    seats = held[-1].get("seats", "")
    return "", f"{seats}, fix confirmed by {', '.join(names)}" if seats else ""


def order(a, records):
    """The refusal of a round out of the table of review Step 3, or ""."""
    if a.round == 1 and a.verdict == "merge" and any(x.strip().startswith("Important: ") for x in a.follow_up):
        return ("round 1 does not merge with an Important open: --verdict merge-with-fixes (fixed in this PR, then round 2), "
                "or --verdict block when it has no fix plan")
    if a.round == 2 and not any(x["round"] == 1 for x in records):
        return (f"no round 1 in {a.dir}: round 2 reads the delta of a review. Give the folder that holds round 1, or record "
                "this one as --round 1")
    return ""


def rules(a, records):
    """(refusal, extra fields of the entry). A refusal is a rule of review that this record would break."""
    names = sorted({x.strip() for x in a.reviewers.split(",") if x.strip()})
    if a.risk == "R3" and not a.repo:
        return ("R3 is recorded only on the measured diff: commit the work and add --repo <worktree> --base <base-ref> "
                "(review_packet.sh prints the whole line)"), {}
    if not all(x.strip().startswith(FOLLOW_UP) for x in a.follow_up):
        return ('a --follow-up starts with its severity: "Important: <item> - <owner>" or "Optional: <item> - <owner>". '
                "A Critical is never one: --verdict block, and in round 2 --holds critical"), {}
    refusal = order(a, records)
    if refusal:
        return refusal, {}
    if a.round == 2 and a.verdict != "merge" and not a.holds:
        return ("round 2 holds a merge only with --holds " + ", ".join(f"{k} ({v})" for k, v in HOLDS.items())
                + '. Anything else: --verdict merge and --follow-up "Optional: <item> - <owner>"'), {}
    extra = {k: v for k, v in (("holds", a.holds), ("follow_ups", a.follow_up), ("confirms", a.confirms)) if v}
    refusal, seats = "", ""
    if a.confirms:
        refusal, seats = confirmed(a, names, records)
    if not refusal and not seats and a.risk == "R3":
        refusal, seats = seats_of(names)
    return refusal, dict(extra, seats=seats) if seats else extra


def usage(p, a):
    if a.holds and (a.round != 2 or a.verdict == "merge"):
        p.error("--holds is the reason of a round 2 whose verdict holds the merge")
    if a.confirms and a.round != 2:
        p.error("--confirms is the last step of round 2")
    if any(not re.fullmatch(r"(?!(\w+:)?\s*- )\S.* - \S.*", x.strip()) for x in a.follow_up):
        p.error('--follow-up needs its owner: "Optional: <item> - <owner>"')


def write(a, records, code_id):
    """Append the record, or say which rule refuses it. The exit code of `record`."""
    if a.round == 3:
        print("third round refused: the fix of round 2 is confirmed by who asked for it (--round 2 --confirms <hash>)")
        return 3
    try:
        refusal, extra = rules(a, records)
    except (ValueError, OSError) as e:
        print(f"review_record: {e}", file=sys.stderr)
        return 2
    if refusal:
        print(refusal)
        return 3
    entry = {"at": dt.datetime.now().isoformat(timespec="seconds"), "hash": a.hash,
             "verdict": a.verdict, "round": a.round, "risk": a.risk,
             "reviewers": [x for x in a.reviewers.split(",") if x], "note": a.note,
             "owner_ok": a.owner_ok, "patch_id": a.patch_id}
    if code_id:
        entry.update(code_id=code_id, excepts=a.excepts)
    entry.update(extra)
    try:
        os.makedirs(a.dir, exist_ok=True)
        with open(os.path.join(a.dir, FILE), "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"review_record: cannot write: {e.strerror or e}", file=sys.stderr)
        return 2
    print(f"recorded: round {a.round} {a.verdict} for {a.hash[:12]}")
    return 0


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
    r.add_argument("--holds", choices=sorted(HOLDS))
    r.add_argument("--follow-up", action="append", default=[], metavar="'Optional: ITEM - OWNER'")
    r.add_argument("--confirms", default="", metavar="HASH")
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
        usage(p, a)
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
    records = read(a.dir)

    if a.cmd == "record":
        return write(a, records, code_id)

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
    print(f"review valid: round {last['round']} {last['verdict']} {last['risk']} for {a.hash[:12]}"
          + (f"; seats: {last['seats']}" if last.get("seats") else ""))
    for item in last.get("follow_ups", []):
        print(f"follow-up: {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
