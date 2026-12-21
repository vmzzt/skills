#!/usr/bin/env python3
"""Record a review verdict bound to a diff hash, and check it before shipping.

Usage:
  review_record.py <dir> record --hash H --verdict block|merge-with-fixes|merge --round 1|2 --risk R0..R3
                                [--reviewers "r1,r2"] [--note TEXT] [--owner-ok "dd/mm hh:mm"] [--patch-id ID]
  review_record.py <dir> check --hash H [--patch-id ID]

`check` exits 0 only when the latest record for H has verdict merge, and R3 records carry the owner
OK. Merge-with-fixes means the code will change: the fixed delta gets round 2, recorded with its own hash. Any other hash means the code changed after the review: exit 1.
`--patch-id` (from ship-wave `patch_id_check.py id`) binds the verdict to the patch too: after a rebase the
hash changes, the patch does not, and `check --hash NEW --patch-id ID` still finds the record. A changed
patch finds nothing: exit 1. Rounds: a third round is refused (exit 3).
"""
import argparse
import datetime as dt
import json
import os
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


def read(d):
    path = os.path.join(d, FILE)
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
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
    c = sub.add_parser("check")
    c.add_argument("--hash", required=True)
    c.add_argument("--patch-id", default="")
    a = p.parse_args(argv)
    if a.cmd == "record":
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
        try:
            with open(os.path.join(a.dir, FILE), "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as e:
            print(f"review_record: cannot write: {e.strerror or e}", file=sys.stderr)
            return 2
        print(f"recorded: round {a.round} {a.verdict} for {a.hash[:12]}")
        return 0

    mine = [x for x in records if x["hash"] == a.hash]
    if not mine and a.patch_id:
        mine = [x for x in records if x.get("patch_id") == a.patch_id]
        if mine:
            print(f"hash {a.hash[:12]} is new but the patch {a.patch_id[:12]} is the one reviewed (rebase)")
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
    print(f"review valid: round {last['round']} {last['verdict']} {last['risk']} for {a.hash[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
