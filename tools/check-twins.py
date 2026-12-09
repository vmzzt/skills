#!/usr/bin/env python3
"""Prove that the copied files of the repository are identical (sha256).

A skill must work when installed alone, so a script two skills both run, the glossary and the matrix
template are copied, not shared. Each pair below must hold the same bytes; the first file is the
source of truth.

Usage: tools/check-twins.py [--list]
Exit 0 when every pair is identical, 1 when a copy drifted or a file is missing, 2 on usage error.
"""
import argparse
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAIRS = (
    ("core/workflow/review/scripts/diff_hash.sh", "core/workflow/ship/scripts/diff_hash.sh"),
    ("core/workflow/ship/scripts/pr_drift.sh", "core/workflow/deliver-task/scripts/pr_drift.sh"),
    ("core/workflow/impact-map/scripts/env_parity.py", "core/workflow/ship/scripts/env_parity.py"),
    ("docs/GLOSSARY.md", "core/workflow/deliver-task/references/glossary.md"),
    ("templates/requirements-matrix.md", "core/workflow/deliver-task/references/matrix-template.md"),
)


def sha(rel):
    with open(os.path.join(ROOT, rel), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="list the pairs and exit")
    a = ap.parse_args(argv)
    if a.list:
        for x, y in PAIRS:
            print(f"{x} == {y}")
        return 0
    failed = 0
    for src, copy in PAIRS:
        try:
            hs, hc = sha(src), sha(copy)
        except OSError as e:
            print(f"FAIL {e.filename}: {e.strerror}")
            failed += 1
            continue
        if hs == hc:
            print(f"ok   {copy} == {src} ({hs[:12]})")
        else:
            print(f"FAIL {copy} differs from {src} (sha256 {hc[:12]} vs {hs[:12]}); copy the source over it")
            failed += 1
    print(f"check-twins: {len(PAIRS)} pairs, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
