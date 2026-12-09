#!/usr/bin/env python3
"""Complements import-linter with the rules it does not have natively.

EX-1/EX-2: every `ignore_imports` entry in pyproject.toml carries a trailing comment
       `# reason: <text>; until: YYYY-MM-DD` and the date is not in the past.
MR-0:    every package under <root>/modules/<name>/ is `api` or `impl` (plus __init__.py), and the
       top level of the root package only has `modules`, `kernel` and the composition root.
(EX-3, unused exceptions, is native: `unmatched_ignore_imports_alerting = "error"`.)

Usage: check_module_rules.py --pyproject pyproject.toml --package-dir src/<root_package>
                             [--root-modules main,app] [--today YYYY-MM-DD]
Exit 0 clean, 1 violations, 2 bad input.
"""
import argparse
import datetime as dt
import pathlib
import re
import sys

ENTRY = re.compile(r"""^\s*(["'])[^"']+->[^"']+\1\s*,?\s*(#.*)?$""")
ANY_ENTRY = re.compile(r"""(["'])[^"']+->[^"']+\1""")
NOTE = re.compile(r"#\s*reason:\s*(?P<reason>[^;]+\S)\s*;\s*until:\s*(?P<until>\d{4}-\d{2}-\d{2})\s*$")


def check_exceptions(text, today):
    """EX-1/EX-2 over every ignore_imports list: one entry per line, each with reason and a future date."""
    problems, inside = [], False
    for no, line in enumerate(text.splitlines(), 1):
        opener = re.match(r"^\s*ignore_imports\s*=\s*\[(?P<rest>.*)$", line)
        if opener:
            rest = opener["rest"]
            if ANY_ENTRY.search(rest):
                problems.append(f"EX-1 line {no}: write one ignore_imports entry per line, each with "
                                "'# reason: <text>; until: YYYY-MM-DD'")
            inside = "]" not in rest.split("#")[0]
            continue
        if inside and re.match(r"^\s*\]", line):
            inside = False
            continue
        if inside and line.lstrip().startswith("#"):
            continue  # a commented-out entry is not an exception
        if inside and ANY_ENTRY.search(line):
            if not ENTRY.match(line):
                problems.append(f"EX-1 line {no}: one entry per line")
                continue
            m = NOTE.search(line)
            if not m:
                problems.append(f"EX-1 line {no}: ignore_imports entry needs '# reason: <text>; until: YYYY-MM-DD'")
                continue
            try:
                until = dt.date.fromisoformat(m["until"])
            except ValueError:
                problems.append(f"EX-1 line {no}: until is not a valid date: {m['until']}")
                continue
            if until < today:
                problems.append(f"EX-2 line {no}: exception expired on {m['until']}")
    return problems


def check_layout(pkg, root_modules):
    problems = []
    allowed_top = {"modules", "kernel", "__init__", "__pycache__", *root_modules}
    for child in sorted(pkg.iterdir()):
        name = child.stem if child.is_file() else child.name
        if child.suffix not in ("", ".py") or name.startswith("."):
            continue
        if name not in allowed_top:
            problems.append(f"MR-0 {pkg.name}.{name}: not modules, kernel or a declared root module")
    mods = pkg / "modules"
    if mods.is_dir():
        for module in sorted(p for p in mods.iterdir() if p.is_dir() and p.name != "__pycache__"):
            for child in sorted(module.iterdir()):
                name = child.stem if child.is_file() else child.name
                if name in ("api", "impl", "__init__", "__pycache__") or child.suffix not in ("", ".py"):
                    continue
                problems.append(f"MR-0 {pkg.name}.modules.{module.name}.{name}: must live under api/ or impl/")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pyproject", required=True)
    ap.add_argument("--package-dir", required=True)
    ap.add_argument("--root-modules", default="main")
    ap.add_argument("--today", default=dt.date.today().isoformat())
    a = ap.parse_args()
    try:
        text = pathlib.Path(a.pyproject).read_text()
        pkg = pathlib.Path(a.package_dir)
        today = dt.date.fromisoformat(a.today)
        if not pkg.is_dir():
            raise OSError(f"{pkg} is not a directory")
    except (OSError, ValueError) as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2
    problems = check_exceptions(text, today) + check_layout(pkg, [m for m in a.root_modules.split(",") if m])
    for p in problems:
        print(p)
    print(f"FAIL: {len(problems)} problem(s)" if problems else "OK: exceptions dated and layout classified")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
