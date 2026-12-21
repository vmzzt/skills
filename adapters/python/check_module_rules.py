#!/usr/bin/env python3
"""Complements import-linter with the rules it does not have natively.

EX-1/EX-2: every `ignored_imports` entry (`ignore_imports` before import-linter 2.18) of each [[tool.importlinter.contracts]] (read with the TOML
       parser, so escapes and other string forms count) is a one-line string alone on its line, in
       that same contract, with a trailing comment `# reason: <text>; until: YYYY-MM-DD`, and the date
       is not in the past. A copy in another table or contract covers nothing.
Runtime: Python 3.11 or later (tomllib); on an older Python, the tomli package.
MR-0:    every package under <root>/modules/<name>/ is `api` or `impl` (plus __init__.py), and the
       top level of the root package only has `modules`, `kernel` and the composition root.
EX-3:    unused exceptions are native to import-linter; here, no contract may turn that failure off.

Usage: check_module_rules.py --pyproject pyproject.toml --package-dir src/<root_package>
                             [--root-modules main,app] [--today YYYY-MM-DD]
Exit 0 clean, 1 violations, 2 bad input or not covered (no contract in the file: nothing was read).
"""
import argparse
import datetime as dt
import pathlib
import re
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


try:
    import tomllib
except ImportError:  # Python < 3.11: the same parser ships as the tomli package
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

ENTRY = re.compile(r"""^\s*(?P<tok>"(?:[^"\\]|\\.)*"|'[^']*')\s*,?\s*(?P<note>#.*)?$""")
NOTE = re.compile(r"#\s*reason:\s*(?P<reason>[^;]+\S)\s*;\s*until:\s*(?P<until>\d{4}-\d{2}-\d{2})\s*$")


def toml_entries(data):
    """Every ignored_imports value as import-linter reads it (decoded TOML), contract by contract."""
    out = []
    contracts = data.get("tool", {}).get("importlinter", {}).get("contracts", [])
    for n, c in enumerate(contracts if isinstance(contracts, list) else []):
        for option in ("ignored_imports", "ignore_imports"):
            values = c.get(option, []) if isinstance(c, dict) else []
            out += [(n, v) for v in values if isinstance(v, str)] if isinstance(values, list) else []
    return out


def check_unused_alert(data):
    return [f"EX-3 contract '{c.get('id') or c.get('name')}': {option} must stay \"error\", got {c[option]!r}"
            for c in data["tool"]["importlinter"]["contracts"] if isinstance(c, dict)
            for option in ("unmatched_ignored_imports_alerting", "unmatched_ignore_imports_alerting")
            if str(c.get(option, "error")).lower() != "error"]


HEADER = re.compile(r"^\s*(\[\[?)\s*([^\]]+?)\s*\]\]?\s*(#.*)?$")


def key_path(key):
    """The keys a TOML table header names, decoded by the TOML parser: `"tool".importlinter.contracts`
    and `tool . 'importlinter' . contracts` are the same table as `tool.importlinter.contracts`."""
    try:
        node = tomllib.loads(key + " = 0")
    except tomllib.TOMLDecodeError:
        return None
    path = []
    while isinstance(node, dict) and len(node) == 1:
        k, node = next(iter(node.items()))
        path.append(k)
    return tuple(path)


def check_exceptions(text, today, entries):
    """EX-1/EX-2: each entry import-linter will read (`entries`, from the TOML parser) sits on its own
    line as a one-line string with '# reason: <text>; until: YYYY-MM-DD', and the date is not past."""
    problems, inside, seen = [], False, []
    contract, count = None, 0  # index of the [[tool.importlinter.contracts]] table of the line, or None
    for no, line in enumerate(text.splitlines(), 1):
        header = HEADER.match(line) if not inside else None
        if header:
            contract = None
            if header[1] == "[[" and key_path(header[2]) == ("tool", "importlinter", "contracts"):
                contract, count = count, count + 1
            continue
        opener = re.match(r"^\s*ignored?_imports\s*=\s*\[(?P<rest>.*)$", line)
        if opener and contract is None:
            continue  # an ignored_imports outside a contract is not what import-linter reads
        if opener:
            inside = "]" not in opener["rest"].split("#")[0]
            continue
        if inside and re.match(r"^\s*\]", line):
            inside = False
            continue
        m = ENTRY.match(line) if inside else None
        if not m:
            continue
        try:
            value = tomllib.loads("v = " + m["tok"])["v"]
        except tomllib.TOMLDecodeError:
            continue
        seen.append((contract, value))
        note = NOTE.search(m["note"] or "")
        if not note:
            problems.append(f"EX-1 line {no}: ignored_imports entry needs '# reason: <text>; until: YYYY-MM-DD'")
            continue
        try:
            until = dt.date.fromisoformat(note["until"])
        except ValueError:
            problems.append(f"EX-1 line {no}: until is not a valid date: {note['until']}")
            continue
        if until < today:
            problems.append(f"EX-2 line {no}: exception expired on {note['until']}")
    left = list(seen)
    for contract_value in entries:
        value = contract_value[1]
        if contract_value in left:
            left.remove(contract_value)
        else:
            problems.append(f"EX-1 entry '{value}': write it alone on one line as a one-line string with "
                            "'# reason: <text>; until: YYYY-MM-DD'")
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
    ap = OnceParser()
    ap.add_argument("--pyproject", required=True)
    ap.add_argument("--package-dir", required=True)
    ap.add_argument("--root-modules", default="main")
    ap.add_argument("--today", default=dt.date.today().isoformat())
    a = ap.parse_args()
    try:
        if tomllib is None:
            raise ValueError("needs Python 3.11 or later (tomllib), or on an older Python the tomli "
                             "package (pip install tomli)")
        text = pathlib.Path(a.pyproject).read_text(encoding="utf-8")
        data = tomllib.loads(text)
        if not data.get("tool", {}).get("importlinter", {}).get("contracts"):
            raise ValueError(f"not covered: no [[tool.importlinter.contracts]] in {a.pyproject}")
        pkg = pathlib.Path(a.package_dir)
        today = dt.date.fromisoformat(a.today)
        if not pkg.is_dir():
            raise OSError(f"{pkg} is not a directory")
    except (OSError, ValueError) as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2
    problems = check_unused_alert(data) + check_exceptions(text, today, toml_entries(data)) + check_layout(pkg, [m for m in a.root_modules.split(",") if m])
    for p in problems:
        print(p)
    print(f"FAIL: {len(problems)} problem(s)" if problems else "OK: exceptions dated and layout classified")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
