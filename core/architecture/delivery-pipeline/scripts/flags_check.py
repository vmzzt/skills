#!/usr/bin/env python3
"""Validate a feature flag registry (deterministic).

Usage: flags_check.py FLAGS.json --envs production,staging [--today YYYY-MM-DD] [--code-dir DIR]
FLAGS.json: {"flags": [{"name": "new-checkout", "type": "release|ops|experiment|permission",
  "owner": "team-or-role", "created": "2026-11-01", "remove_by": "2027-01-15",
  "default": {"production": false, "staging": true}}]}
One policy for every type (delivery-pipeline step 5): name and owner are non-blank text; created and
remove_by are dates; default is a non-empty object of environment to true or false, naming each
environment of --envs (required, given once: the gate never runs on a shorter list). Fails (exit 1) when: a field is missing or blank; type unknown; default
empty or not boolean; remove_by is before created; a flag is past remove_by (release and experiment:
remove it; ops and permission: the owner renews the date or removes it); with --code-dir, a
registered flag is not referenced in code (stale).
Exit 2 on bad input (not JSON, no "flags" list, an entry that is not an object, a --code-dir that is not
a folder or holds no source file: a flag is never called dead by a search that read nothing).
"""
import argparse
import datetime as dt
import json
import pathlib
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

REQUIRED = ("name", "type", "owner", "created", "remove_by", "default")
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
    p = OnceParser()
    p.add_argument("registry")
    p.add_argument("--today")
    p.add_argument("--code-dir")
    p.add_argument("--envs", required=True,
                   help="environments of the profile every default must name, comma separated (once)")
    a = p.parse_args()
    envs = [e.strip() for e in a.envs.split(",") if e.strip()]
    if not envs:
        print("bad input: --envs needs the environments of the profile (for example production,staging)",
              file=sys.stderr)
        return 2
    today = date(a.today) if a.today else dt.date.today()
    if today is None:
        print(f"bad input: --today {a.today} is not YYYY-MM-DD", file=sys.stderr)
        return 2
    try:
        with open(a.registry, encoding="utf-8") as f:
            flags = json.load(f)["flags"]
    except (OSError, KeyError, TypeError, ValueError) as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2
    if not isinstance(flags, list) or not all(isinstance(fl, dict) for fl in flags):
        print("bad input: \"flags\" must be a list of objects", file=sys.stderr)
        return 2
    corpus = None
    if a.code_dir is not None:
        sources = [f for f in pathlib.Path(a.code_dir).rglob("*")
                   if f.is_file() and f.suffix in CODE_EXT and "node_modules" not in f.parts]
        if not sources:
            print(f"bad input: no source file read in --code-dir {a.code_dir}", file=sys.stderr)
            return 2
        corpus = "\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in sources)
    errors = 0
    for fl in flags:
        name = fl.get("name") if isinstance(fl.get("name"), str) and fl.get("name").strip() else "<no name>"
        missing = [k for k in REQUIRED if k not in fl]
        if missing:
            print(f"{name}: missing fields {missing}")
            errors += 1
        blank = [k for k in ("name", "owner") if k in fl and not (isinstance(fl[k], str) and fl[k].strip())]
        if blank:
            print(f"{name}: blank {', '.join(blank)}")
            errors += 1
        default = fl.get("default")
        if "default" in fl:
            if not isinstance(default, dict) or not default:
                print(f"{name}: default must name each environment with true or false")
                errors += 1
            else:
                odd = [k for k, v in default.items() if not isinstance(v, bool)]
                if odd:
                    print(f"{name}: default not true or false in {', '.join(odd)}")
                    errors += 1
                absent = [e for e in envs if e not in default]
                if absent:
                    print(f"{name}: no default for {', '.join(absent)}")
                    errors += 1
        ftype = fl.get("type") if isinstance(fl.get("type"), str) else repr(fl.get("type"))
        if "type" in fl and ftype not in TYPES:
            print(f"{name}: unknown type {ftype}")
            errors += 1
        created = date(fl["created"]) if "created" in fl else None
        if "created" in fl and created is None:
            print(f"{name}: created is not YYYY-MM-DD: {fl['created']}")
            errors += 1
        rb = fl.get("remove_by")
        if "remove_by" in fl and not rb:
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
                if rbd < today:
                    act = ("remove flag and dead path" if ftype in NEEDS_REMOVAL
                           else "the owner renews the date or removes the flag")
                    print(f"{name}: EXPIRED since {rb} (owner {fl.get('owner', '<no owner>')}): {act}")
                    errors += 1
        if corpus is not None and name != "<no name>" and name not in corpus:
            print(f"{name}: not referenced in code: delete from registry")
            errors += 1
    print(f"flags_check: {len(flags)} flags, {errors} problems")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
