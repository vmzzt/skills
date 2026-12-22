#!/usr/bin/env python3
"""Collect the quality metrics of a working tree into one normalized JSON for the ratchet gate.

Measured here (no tool needed):
  module size: non-blank lines per source file under --root with the given extensions.
Read from tool reports (each optional; a metric not given is simply absent):
  --run-lizard     runs `lizard --csv` itself on exactly the measured modules (lizard on PATH, else
                   exit 2): cyclomatic complexity (CCN) per function; every measured module gets its
                   max_ccn, 0 for a module lizard read and found no function in. An extension of
                   --ext that lizard has no reader for (.mts, .svelte, .sh...) is exit 2
  --lizard FILE    a `lizard --csv` report made elsewhere: every line is a function row (a broken line
                   is exit 2); an empty report is exit 2 unless --no-functions says the tree has no
                   function (then max_ccn 0). The report does not say which files it read, so a module
                   with no row gets no max_ccn (not measured), never 0; prefer --run-lizard
  --coverage FILE  line coverage from lcov (`LF:`/`LH:`) or Cobertura / coverage.py XML (`line-rate`),
                   and branch coverage when the report counts branches (lcov `BRF:` above 0 with
                   `BRH:`, XML `branch-rate` with `branches-valid` above 0); a report without branch data leaves
                   branch_coverage_pct absent (run the coverage tool with branches on)
  --jscpd FILE     `jscpd --reporters json` report: duplicated lines percentage
  --warnings N     count of linter warnings (the adapter says how to count them)

Usage:
  metrics.py --root DIR --ext .py[,.pyi] [--exclude dir,dir] [--run-lizard | --lizard F [--no-functions]]
             [--coverage F] [--jscpd F]
             [--warnings N] [--max-ccn 10] [--max-lines 300] [--out metrics.json]
Prints the summary; writes JSON to --out (stdout when absent). The JSON records its scope (root, ext,
exclude) so the ratchet can tell a deleted file from one the measurement left out.
Exit 0 on success, 2 on usage error (missing file, unreadable report).
"""
import argparse
import csv
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET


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

SKIP = {".git", "node_modules", "target", "bin", "obj", "dist", "build", ".venv", "venv", "__pycache__",
        ".quality", "coverage", ".next", "vendor"}


def die(msg):
    print(f"metrics.py: {msg}", file=sys.stderr)
    sys.exit(2)


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError as e:
        die(f"cannot read {path}: {e.strerror}")


def module_sizes(root, exts, exclude):
    sizes = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP and d not in exclude)
        for f in sorted(filenames):
            if os.path.splitext(f)[1] in exts:
                p = os.path.join(dirpath, f)
                rel = os.path.relpath(p, root).replace(os.sep, "/")
                sizes[rel] = sum(1 for line in read(p).splitlines() if line.strip())
    return sizes


def no_reader(exe, exts):
    """Extensions lizard has no language reader for. Asked of lizard itself: walking a folder, it lists
    only the files it has a reader for (a file passed by name is read as C instead)."""
    import tempfile
    with tempfile.TemporaryDirectory(prefix="lizard-probe-") as d:
        names = {}
        for i, e in enumerate(exts, 1):
            names[e] = f"probe{i}{e}"
            with open(os.path.join(d, names[e]), "w") as f:
                f.write("\n" * i)          # distinct bytes: lizard skips duplicate files by hash
        try:
            r = subprocess.run([exe, d], capture_output=True, text=True)
        except OSError as e:
            die(f"--run-lizard: cannot run lizard: {e.strerror}")
        if r.returncode != 0:
            die(f"--run-lizard: lizard exited {r.returncode} on the extension probe: {r.stderr.strip()[:200]}")
        read = {line.rstrip().rsplit(os.sep, 1)[-1] for line in r.stdout.splitlines()}
        return [e for e in exts if names[e] not in read]


def run_lizard(root, modules):
    """`lizard --csv` on exactly the measured modules (absolute paths); its output is the report."""
    exe = shutil.which("lizard")
    if not exe:
        spec = importlib.util.spec_from_file_location("cognitive", os.path.join(os.path.dirname(os.path.abspath(__file__)), "cognitive.py"))
        cognitive = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cognitive)
        extensions = {os.path.splitext(m)[1] for m in modules}
        languages = sorted({cognitive.LANGUAGES.get(e, e) for e in extensions}) or ["complexity"]
        die(f"not measured: {', '.join(languages)}, --run-lizard needs lizard on PATH (pip install lizard at the version "
            "the project pins); max_ccn has no value")
    files = [os.path.abspath(os.path.join(root, m)) for m in sorted(modules)]
    if not files:
        return ""
    unread = no_reader(exe, sorted({os.path.splitext(m)[1] for m in modules}))
    if unread:
        die(f"--run-lizard: lizard has no reader for {', '.join(unread)} (given a file by name it reads it "
            "as C and finds no function, so max_ccn would be 0 unmeasured); leave the extension out of --ext "
            "or measure those modules with a tool that reads them")
    try:
        r = subprocess.run([exe, "--csv", *files], capture_output=True, text=True)
    except OSError as e:
        die(f"--run-lizard: cannot run lizard: {e.strerror}")
    if r.returncode != 0:
        die(f"--run-lizard: lizard exited {r.returncode}: {r.stderr.strip()[:200]}")
    return r.stdout


def lizard(path, root, no_functions=False, text=None, ran_here=False):
    """Return {file: max CCN} and the list of CCN values, from `lizard --csv`.
    Relative paths in the report are read from the current folder (run lizard from the same place)."""
    per_file, values = {}, []
    for no, row in enumerate(csv.reader((read(path) if text is None else text).splitlines()), 1):
        if not any(c.strip() for c in row) or (no == 1 and len(row) > 1 and row[1].strip() == "CCN"):
            continue  # blank line or the header
        if len(row) < 8 or not row[1].strip().isdigit() or not row[6].strip():
            die(f"{path}: line {no} is not a lizard --csv function row; a partial report is no measurement")
        ccn, file = int(row[1]), row[6]
        rel = os.path.relpath(os.path.abspath(file), os.path.abspath(root)).replace(os.sep, "/")
        per_file[rel] = max(per_file.get(rel, 0), ccn)
        values.append(ccn)
    if ran_here:  # lizard ran here on every module: no row is no function
        return per_file, values
    if not values and not no_functions:  # an empty report is no measurement, never "max CCN 0"
        die(f"{path}: no function row (lizard --csv expected); for a tree with no function pass --no-functions")
    if values and no_functions:
        die(f"{path}: --no-functions, but the report has {len(values)} function row(s)")
    return per_file, values


def rate(path, name, text):
    """A Cobertura rate is a finite number from 0 to 1; NaN, inf or 1.5 is a broken report."""
    try:
        v = float(text)
    except ValueError:
        die(f"{path}: line-rate or branch-rate is not a number")
    if not math.isfinite(v) or not 0 <= v <= 1:
        die(f"{path}: {name}={text!r} is not a number from 0 to 1")
    return round(v * 100, 2)


def coverage(path):
    """Return (line coverage percent, branch coverage percent or None when the report has no branches)."""
    text = read(path)
    if text.lstrip().startswith("<"):
        try:
            root = ET.fromstring(text)
        except ET.ParseError as e:
            die(f"{path}: not valid XML ({e})")
        rate_text = root.get("line-rate")
        if rate_text is None:
            die(f"{path}: no line-rate attribute on the root (Cobertura or coverage.py XML expected)")
        branch, valid = root.get("branch-rate"), (root.get("branches-valid") or "").strip()
        line_pct = rate(path, "line-rate", rate_text)
        # measured only when the report counts its branches: a bare branch-rate="0" is "not measured"
        has_branches = branch is not None and valid.isdigit() and int(valid) > 0
        return line_pct, (rate(path, "branch-rate", branch) if has_branches else None)
    found = sum(int(m) for m in re.findall(r"^LF:(\d+)", text, re.M))
    hit = sum(int(m) for m in re.findall(r"^LH:(\d+)", text, re.M))
    if not found:
        die(f"{path}: no LF/LH lines (lcov expected) and not XML")
    bad = hit > found
    bfound = sum(int(m) for m in re.findall(r"^BRF:(\d+)", text, re.M))
    bhit = sum(int(m) for m in re.findall(r"^BRH:(\d+)", text, re.M))
    if bad or bhit > bfound:
        die(f"{path}: more lines or branches hit than found (LH over LF or BRH over BRF)")
    return round(100.0 * hit / found, 2), (round(100.0 * bhit / bfound, 2) if bfound else None)


def jscpd(path):
    try:
        data = json.loads(read(path))
        return round(float(data["statistics"]["total"]["percentage"]), 2)
    except (ValueError, KeyError, TypeError) as e:
        die(f"{path}: not a jscpd JSON report ({e.__class__.__name__})")


def main():
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True)
    ap.add_argument("--ext", required=True, help="comma list of extensions, for example .py or .ts,.tsx")
    ap.add_argument("--exclude", default="", help="comma list of folder names to skip")
    ap.add_argument("--lizard")
    ap.add_argument("--run-lizard", action="store_true",
                    help="run lizard --csv on exactly the measured modules (the only way a module with no "
                         "function row is measured as 0)")
    ap.add_argument("--no-functions", action="store_true",
                    help="the lizard report is empty because the tree has no function: max_ccn 0")
    ap.add_argument("--coverage")
    ap.add_argument("--jscpd")
    ap.add_argument("--warnings", type=int)
    ap.add_argument("--max-ccn", type=int, default=10)
    ap.add_argument("--max-lines", type=int, default=300)
    ap.add_argument("--out")
    a = ap.parse_args()
    if not os.path.isdir(a.root):
        die(f"--root {a.root} is not a folder")
    if a.warnings is not None and a.warnings < 0:
        die("--warnings must be 0 or more")
    if a.run_lizard and a.lizard:
        die("--run-lizard and --lizard: pass one")
    if a.no_functions and not a.lizard:
        die("--no-functions needs --lizard (the empty report of the run that found no function)")
    exts = {e if e.startswith(".") else "." + e for e in a.ext.split(",") if e}
    excludes = {x for x in a.exclude.split(",") if x}
    sizes = module_sizes(a.root, exts, excludes)
    modules = {f: {"lines": n} for f, n in sizes.items()}
    m = {"max_module_lines": max(sizes.values(), default=0),
         "modules_over_lines": sum(1 for n in sizes.values() if n > a.max_lines)}
    if a.lizard or a.run_lizard:
        if a.run_lizard:
            per_file, values = lizard("lizard --csv", a.root, text=run_lizard(a.root, sizes), ran_here=True)
        else:
            per_file, values = lizard(a.lizard, a.root, a.no_functions)
        m["max_ccn"] = max(values, default=0)
        m["functions_over_ccn"] = sum(1 for v in values if v > a.max_ccn)
        for f, c in per_file.items():
            modules.setdefault(f, {})["max_ccn"] = c
        # lizard read every measured module only when this script ran it: there a module with no function
        # row has no function (0). A report made elsewhere may have skipped a module: no row, no value.
        if a.run_lizard or a.no_functions:
            for f in sizes:
                modules[f].setdefault("max_ccn", 0)
    if a.coverage:
        m["coverage_pct"], branch = coverage(a.coverage)
        if branch is not None:
            m["branch_coverage_pct"] = branch
    if a.jscpd:
        m["duplication_pct"] = jscpd(a.jscpd)
    if a.warnings is not None:
        m["warnings"] = a.warnings
    scope = {"root": a.root, "ext": sorted(exts), "exclude": sorted(excludes)}
    out = {"schema": 1, "scope": scope, "limits": {"ccn": a.max_ccn, "module_lines": a.max_lines}, "metrics": m,
           "modules": modules}
    text = json.dumps(out, indent=2, sort_keys=True) + "\n"
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"files={len(sizes)} " + " ".join(f"{k}={v}" for k, v in sorted(m.items())))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
