#!/usr/bin/env python3
"""Check that a client-sim packet holds only what a real user would have.

Allowed: build.txt, brief.md, accounts.txt, journeys/*.json, design/* (images, pdf, html export),
fixtures/* (sample input files). Refused: .git, source code, diffs, matrix or spec files, secrets.
build.txt must be a readable file with `key: value` lines: target, build_id, version (what the running
build reports) and probe_cmd or probe_url (how run_journey.py --build reads it).

Usage: check_packet.py <packet-dir>
Exit 0 when clean, 1 otherwise.
"""
if __name__ == "__main__" and __import__("sys").argv[1:2] in (["-h"], ["--help"]):
    print(__doc__)
    raise SystemExit(0)
import json
import os
import re
import sys

ALLOWED_TOP = {"build.txt", "brief.md", "accounts.txt", "journeys", "design", "fixtures"}
DESIGN_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".svg", ".html"}
SOURCE_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".rs", ".cs", ".go", ".java", ".kt",
              ".swift", ".rb", ".php", ".c", ".cpp", ".h", ".vue", ".svelte", ".sql", ".patch", ".diff"}
SECRET_RE = re.compile(r"(api[_-]?key|secret|passw(or)?d|token|bearer)\s*[:=]\s*\S{6,}|-----BEGIN [A-Z ]*PRIVATE KEY", re.I)
LEAK_NAMES = re.compile(r"(requisitos|requirements|matrix|spec|diff|review)", re.I)


BUILD_KEYS = ("target", "build_id", "version")


def read_build(path):
    """Fields of build.txt, or a list of problems."""
    if not os.path.isfile(path):
        return ["build.txt is not a regular file"]
    try:
        text = open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError) as e:
        return [f"build.txt unreadable ({e})"]
    fields = {}
    for line in text.splitlines():
        if ":" in line and not line.lstrip().startswith("#"):
            k, v = line.split(":", 1)
            fields[k.strip()] = v.strip()
    problems = [f"build.txt has no {k}:" for k in BUILD_KEYS if not fields.get(k)]
    if not (fields.get("probe_cmd") or fields.get("probe_url")):
        problems.append("build.txt has no probe_cmd: or probe_url: (how the running version is read)")
    return problems


def main(argv=None):
    argv = argv or sys.argv[1:]
    if len(argv) != 1 or not os.path.isdir(argv[0]):
        print("usage: check_packet.py <packet-dir>", file=sys.stderr)
        return 2
    root = argv[0]
    problems = []
    for name in os.listdir(root):
        if name not in ALLOWED_TOP:
            problems.append(f"unexpected entry at top level: {name}")
    for need in ("build.txt", "journeys"):
        if not os.path.exists(os.path.join(root, need)):
            problems.append(f"missing: {need}")
    if os.path.lexists(os.path.join(root, "build.txt")):
        problems += read_build(os.path.join(root, "build.txt"))
    for dirpath, dirnames, filenames in os.walk(root):
        if ".git" in dirnames:
            problems.append(f"git metadata inside packet: {os.path.join(dirpath, '.git')}")
            dirnames.remove(".git")
        for fn in filenames:
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, root)
            ext = os.path.splitext(fn)[1].lower()
            top = rel.split(os.sep)[0]
            if ext in SOURCE_EXT and top != "fixtures":
                problems.append(f"source or diff file: {rel}")
            if top == "journeys" and ext != ".json":
                problems.append(f"journey not .json: {rel}")
            if top == "design" and ext not in DESIGN_EXT:
                problems.append(f"design file of unexpected type: {rel}")
            if LEAK_NAMES.search(fn) and top != "fixtures":
                problems.append(f"name suggests internal artifact: {rel}")
            if ext in {".json", ".txt", ".md", ".html"} or fn in ALLOWED_TOP:
                try:
                    text = open(path, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                if SECRET_RE.search(text):
                    problems.append(f"possible secret value in {rel} (use ${{ENV:NAME}})")
    j = os.path.join(root, "journeys")
    if os.path.isdir(j) and not [f for f in os.listdir(j) if f.endswith(".json")]:
        problems.append("journeys/ has no .json journey")
    if os.path.isdir(j):
        for f in sorted(os.listdir(j)):
            if not f.endswith(".json"):
                continue
            try:
                steps = json.load(open(os.path.join(j, f), encoding="utf-8")).get("steps")
            except (OSError, ValueError, AttributeError) as e:
                problems.append(f"journeys/{f}: not valid JSON ({e})")
                continue
            if not isinstance(steps, list) or not steps:
                problems.append(f"journeys/{f}: no steps; a journey without steps passes vacuously")
    if problems:
        print("packet NOT clean:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("packet clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
