#!/usr/bin/env python3
"""Receipt of one build: what was built, from which commit, with which hash; checked on the target.

Usage:
  install_receipt.py build  --artifact FILE --commit SHA --version V --out RECEIPT.json
  install_receipt.py verify --receipt RECEIPT.json --sha256 HEX     # hash computed on the target
  install_receipt.py check  --receipt RECEIPT.json --installed TEXT # output of the version command

build:  writes the receipt (build id = <version>+<short commit>, sha256, size, commit, UTC time).
        Refuses to overwrite an existing receipt: a rebuild is a new build id.
verify: exit 0 when the hash read on the target equals the receipt; 1 otherwise.
check:  exit 0 when the installed version text contains the version or the short commit; 1 otherwise.
Exit 2 on a usage error (missing file, bad input).
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys


def fail(msg):
    print(f"install_receipt: {msg}", file=sys.stderr)
    return 2


def load(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None if not isinstance(e, OSError) else e


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--artifact", required=True)
    b.add_argument("--commit", required=True)
    b.add_argument("--version", required=True)
    b.add_argument("--out", required=True)
    v = sub.add_parser("verify")
    v.add_argument("--receipt", required=True)
    v.add_argument("--sha256", required=True)
    c = sub.add_parser("check")
    c.add_argument("--receipt", required=True)
    c.add_argument("--installed", required=True)
    a = p.parse_args(argv)

    if a.cmd == "build":
        if not os.path.isfile(a.artifact):
            return fail(f"artifact not found: {a.artifact}")
        if not re.fullmatch(r"[0-9a-f]{7,40}", a.commit):
            return fail("--commit needs a hex SHA (git rev-parse HEAD)")
        if os.path.exists(a.out):
            return fail(f"receipt exists: {a.out} (a rebuild is a new build id)")
        h = hashlib.sha256()
        with open(a.artifact, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        receipt = {
            "build_id": f"{a.version}+{a.commit[:7]}",
            "version": a.version,
            "commit": a.commit,
            "artifact": os.path.basename(a.artifact),
            "size": os.path.getsize(a.artifact),
            "sha256": h.hexdigest(),
            "built_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(receipt, f, indent=2)
            f.write("\n")
        print(f"build_id={receipt['build_id']} sha256={receipt['sha256']}")
        return 0

    r = load(a.receipt)
    if not isinstance(r, dict) or "sha256" not in r:
        return fail(f"cannot read receipt: {a.receipt}")
    if a.cmd == "verify":
        got = a.sha256.strip().split()[0].lower() if a.sha256.strip() else ""
        if not re.fullmatch(r"[0-9a-f]{64}", got):
            return fail("--sha256 needs 64 hex characters")
        if got == r["sha256"]:
            print(f"hash ok for {r['build_id']}")
            return 0
        print(f"HASH MISMATCH for {r['build_id']}: receipt {r['sha256']}, target {got}")
        return 1
    text = a.installed
    short = r["commit"][:7]
    if r["version"] in text or short in text:
        print(f"installed matches {r['build_id']}")
        return 0
    print(f"INSTALLED VERSION DIFFERS: expected {r['version']} or {short}, target says: {text.strip()[:200]}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
