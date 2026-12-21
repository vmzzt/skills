#!/usr/bin/env python3
"""Check that a client-sim packet holds only what a real user would have.

Allowed: build.txt, brief.md, accounts.txt, features.txt (touched feature-map entries, `id: user words`), journeys/*.json, design/* (images, pdf, html export),
fixtures/* (sample input files). Refused: .git, source code, diffs, matrix or spec files, secrets.
build.txt must be a readable file with `key: value` lines, each key once: target (URL, absolute path or
host name), build_id (the release-install receipt id of that version), version (what the running build
reports) and exactly one of probe_cmd or probe_url (how run_journey.py --build reads it); optional
artifact (absolute path of the file the target runs) and sha256 (its hash in the receipt), together.
--receipt is the release-install receipt of the build: build_id and version must be the receipt's, and
sha256 one of the receipt's payload files, or its artifact when the receipt has no payload. A target that is an absolute path must
exist (the packet is checked where the journeys run).

Usage: check_packet.py <packet-dir> --receipt <receipt.json>
Exit 0 when clean, 1 otherwise, 2 on a usage error.
"""
if __name__ == "__main__" and __import__("sys").argv[1:2] in (["-h"], ["--help"]):
    print(__doc__)
    raise SystemExit(0)
import json
import os
import re
import sys

ALLOWED_TOP = {"build.txt", "brief.md", "accounts.txt", "features.txt", "journeys", "design", "fixtures"}
DESIGN_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".svg", ".html"}
SOURCE_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".rs", ".cs", ".go", ".java", ".kt",
              ".swift", ".rb", ".php", ".c", ".cpp", ".h", ".vue", ".svelte", ".sql", ".patch", ".diff"}
SECRET_RE = re.compile(r"(api[_-]?key|secret|passw(or)?d|token|bearer)\s*[:=]\s*\S{6,}|-----BEGIN [A-Z ]*PRIVATE KEY", re.I)
LEAK_NAMES = re.compile(r"(requisitos|requirements|matrix|spec|diff|review)", re.I)


BUILD_KEYS = ("target", "build_id", "version")
PROBE_KEYS = ("probe_cmd", "probe_url")
DIGEST_KEYS = ("artifact", "sha256")
TARGET_RE = re.compile(r"[a-z][a-z0-9+.-]*://\S+|/\S*|[A-Za-z0-9][A-Za-z0-9._:-]*")


def read_build(path, receipt):
    """Problems of build.txt (empty list when it names one target, one build of the receipt and one probe)."""
    if not os.path.isfile(path):
        return ["build.txt is not a regular file"]
    try:
        text = open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError) as e:
        return [f"build.txt unreadable ({e})"]
    fields, problems = {}, []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            problems.append(f"build.txt:{n}: not a 'key: value' line")
            continue
        k, v = (x.strip() for x in line.split(":", 1))
        if k not in BUILD_KEYS + PROBE_KEYS + DIGEST_KEYS:
            problems.append(f"build.txt:{n}: unknown key {k!r}")
        elif k in fields:
            problems.append(f"build.txt:{n}: {k} given twice")
        else:
            fields[k] = v
    problems += [f"build.txt has no {k}:" for k in BUILD_KEYS if not fields.get(k)]
    probes = [k for k in PROBE_KEYS if fields.get(k)]
    if not probes:
        problems.append("build.txt has no probe_cmd: or probe_url: (how the running version is read)")
    elif len(probes) == 2:
        problems.append("build.txt has both probe_cmd and probe_url (one probe reads the build)")
    if fields.get("target") and not TARGET_RE.fullmatch(fields["target"]):
        problems.append(f"build.txt target {fields['target']!r} is not a URL, an absolute path or a host name")
    v, bid = fields.get("version"), fields.get("build_id")
    if v and bid and not re.fullmatch(re.escape(v) + r"\+[0-9a-f]{7,40}\.[0-9a-f]{12}", bid):
        problems.append(f"build.txt build_id {bid!r} is not the receipt id of version {v} "
                        f"(<version>+<short commit>.<12 hex>, release-install)")
    if bid and bid != receipt.get("build_id"):
        problems.append(f"build.txt build_id {bid!r} is not the build id of the receipt ({receipt.get('build_id')})")
    if v and v != receipt.get("version"):
        problems.append(f"build.txt version {v!r} is not the version of the receipt ({receipt.get('version')})")
    t = fields.get("target", "")
    if t.startswith("/") and not os.path.exists(t):
        problems.append(f"build.txt target {t} does not exist here; check the packet where the journeys run")
    if bool(fields.get("artifact")) != bool(fields.get("sha256")):
        problems.append("build.txt artifact and sha256 go together")
    elif fields.get("sha256"):
        payload = set((receipt.get("payload") or {}).values())
        known = payload or {receipt.get("sha256")}
        if not fields["artifact"].startswith("/"):
            problems.append("build.txt artifact is not an absolute path on the target")
        if fields["sha256"] not in known:
            problems.append("build.txt sha256 is not " + ("a payload file of the receipt (the package hash does not "
                            "name the installed file)" if payload else "the artifact of the receipt"))
    return problems


def main(argv=None):
    argv = argv or sys.argv[1:]
    if len(argv) != 3 or argv[1] != "--receipt" or not os.path.isdir(argv[0]):
        print("usage: check_packet.py <packet-dir> --receipt <receipt.json>", file=sys.stderr)
        return 2
    root = argv[0]
    try:
        receipt = json.load(open(argv[2], encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"check_packet: cannot read receipt {argv[2]}: {e}", file=sys.stderr)
        return 2
    if not isinstance(receipt, dict) or not isinstance(receipt.get("build_id"), str):
        print(f"check_packet: {argv[2]} is not a release-install receipt (no build_id)", file=sys.stderr)
        return 2
    problems = []
    for name in os.listdir(root):
        if name not in ALLOWED_TOP:
            problems.append(f"unexpected entry at top level: {name}")
    for need in ("build.txt", "journeys"):
        if not os.path.exists(os.path.join(root, need)):
            problems.append(f"missing: {need}")
    if os.path.lexists(os.path.join(root, "build.txt")):
        problems += read_build(os.path.join(root, "build.txt"), receipt)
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
