#!/usr/bin/env python3
"""Validate a feature flag registry (deterministic).

Usage: flags_check.py FLAGS.json [--today YYYY-MM-DD] [--code-dir DIR]
FLAGS.json: {"flags": [{"name": "new-checkout", "type": "release|ops|experiment|permission",
  "owner": "team-or-role", "created": "2026-11-01", "remove_by": "2027-01-15",
  "default": {"production": false, "staging": true}}]}
Fails (exit 1) when: a required field is missing; type unknown; remove_by missing for release or
experiment; a release or experiment flag is past remove_by; remove_by is before created; with --code-dir, a registered
flag is not referenced in code (stale).
Exit 2 on bad input.
"""
import argparse
import datetime as dt
import json
import pathlib
import sys

REQUIRED = ("name", "type", "owner", "created", "default")
TYPES = {"release", "ops", "experiment", "permission"}
NEEDS_REMOVAL = {"release", "experiment"}
CODE_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".rs", ".cs", ".go", ".java", ".kt", ".rb", ".php", ".vue", ".svelte"}


def date(s):
    """Parse YYYY-MM-DD; None when absent or malformed (reported by the caller)."""
    try:
        return dt.date.fromisoformat(str(s))
    except ValueError:
        return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("registry")
    p.add_argument("--today")
    p.add_argument("--code-dir")
    a = p.parse_args()
    today = date(a.today) if a.today else dt.date.today()
    if today is None:
        print(f"bad input: --today {a.today} is not YYYY-MM-DD", file=sys.stderr)
        return 2
    try:
        flags = json.load(open(a.registry, encoding="utf-8"))["flags"]
    except (OSError, KeyError, TypeError, ValueError) as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2
    corpus = None
    if a.code_dir:
        corpus = "\n".join(
            f.read_text(encoding="utf-8", errors="ignore")
            for f in pathlib.Path(a.code_dir).rglob("*")
            if f.is_file() and f.suffix in CODE_EXT and "node_modules" not in f.parts
        )
    errors = 0
    for fl in flags:
        name = fl.get("name", "<no name>")
        missing = [k for k in REQUIRED if k not in fl]
        if missing:
            print(f"{name}: missing fields {missing}")
            errors += 1
        ftype = fl.get("type")
        if "type" in fl and ftype not in TYPES:
            print(f"{name}: unknown type {ftype}")
            errors += 1
        created = date(fl["created"]) if "created" in fl else None
        if "created" in fl and created is None:
            print(f"{name}: created is not YYYY-MM-DD: {fl['created']}")
            errors += 1
        rb = fl.get("remove_by")
        if ftype in NEEDS_REMOVAL and not rb:
            print(f"{name}: {ftype} flag without remove_by")
            errors += 1
        if rb:
            rbd = date(rb)
            if rbd is None:
                print(f"{name}: remove_by is not YYYY-MM-DD: {rb}")
                errors += 1
            else:
                if created and rbd < created:
                    print(f"{name}: remove_by before created")
                    errors += 1
                if ftype in NEEDS_REMOVAL and rbd < today:
                    print(f"{name}: EXPIRED since {rb} (owner {fl.get('owner', '<no owner>')}): remove flag and dead path")
                    errors += 1
        if corpus is not None and name not in corpus:
            print(f"{name}: not referenced in code: delete from registry")
            errors += 1
    print(f"flags_check: {len(flags)} flags, {errors} problems")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
