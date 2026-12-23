#!/usr/bin/env python3
"""Prove that the copied files of the repository are identical (sha256).

A skill must work when installed alone, so a script two skills both run, the glossary and the matrix
template are copied, not shared. Each pair below must hold the same bytes; the first file is the
source of truth. PARTS lists the pairs that share only some top-level functions or constants.

Usage: tools/check-twins.py [--list]
Exit 0 when every pair is identical, 1 when a copy drifted or a file is missing, 2 on usage error.
"""
import argparse
import ast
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
PARTS = (  # the rule of a written request: check_brief.py and check_matrix.py give the same answer to the same text
    ("core/workflow/task-intake/scripts/check_brief.py", "core/workflow/deliver-task/scripts/check_matrix.py",
     ("VAGUE", "CHECKED", "quoted", "text_digest", "plain", "cell_errors")),
    ("core/workflow/task-intake/tests/test_request_origin.py", "core/workflow/deliver-task/tests/test_written_request.py",
     ("SIX",)),
)


def sha(rel):
    with open(os.path.join(ROOT, rel), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def part(rel, name):
    """Source text of one top-level function or constant; None when the file does not define it once."""
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        text = f.read()
    found = [n for n in ast.parse(text).body if getattr(n, "name", None) == name
             or isinstance(n, ast.Assign) and any(getattr(t, "id", None) == name for t in n.targets)]
    return ast.get_source_segment(text, found[0]) if len(found) == 1 else None


def part_drifts():
    """'copy: name' of every shared definition that differs or is missing."""
    return [f"{copy}: {name} differs from {src}" for src, copy, names in PARTS for name in names
            if part(src, name) is None or part(src, name) != part(copy, name)]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="list the pairs and exit")
    a = ap.parse_args(argv)
    if a.list:
        for x, y in PAIRS:
            print(f"{x} == {y}")
        for x, y, names in PARTS:
            print(f"{x} == {y}: {', '.join(names)}")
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
    drifts = part_drifts()
    failed += len(drifts)
    for d in drifts:
        print(f"FAIL {d}; copy the definition over it")
    print(f"check-twins: {len(PAIRS)} pairs, {sum(len(p[2]) for p in PARTS)} shared definitions, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
