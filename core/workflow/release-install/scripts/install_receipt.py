#!/usr/bin/env python3
"""Receipt of one build: what was built, from which commit, with which hash; checked on the target.

Usage:
  install_receipt.py build  --artifact FILE --commit SHA --version V --out RECEIPT.json
  install_receipt.py verify --receipt RECEIPT.json --sha256 HEX     # hash computed on the target
  install_receipt.py check  --receipt RECEIPT.json --installed TEXT [--sha256 HEX]
                                         # output of the version command, hash of the installed artifact

build:  writes the receipt (build id = <version>+<short commit>.<first 12 hex of the sha256>, sha256,
        size, commit, UTC time). Two artifacts never share a build id. Refuses to overwrite an
        existing receipt: a rebuild is a new build id.
verify: exit 0 when the hash read on the target equals the receipt; 1 otherwise.
check:  exit 0 when the output names this artifact: it prints the build id, or its canonical version
        EQUALS the receipt version (a leading "v" allowed) AND --sha256 (hash of the installed artifact,
        read on the target after the install) equals the receipt. The canonical version is the
        "version" key of a JSON object, else the one "version: X" (or "version=X") line, else the one
        version-shaped token of a one-line output; two candidates are ambiguous and fail. A version
        alone never identifies the artifact (two builds of one commit share it). "11.2.30" never
        matches "1.2.3".
Exit 2 on a usage error (missing file, bad input, a receipt whose build id does not carry its digest).
"""
import argparse
import datetime as dt
import hashlib
import json
import os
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


def fail(msg):
    print(f"install_receipt: {msg}", file=sys.stderr)
    return 2


def load(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None if not isinstance(e, OSError) else e


def build_id(version, commit, digest):
    return f"{version}+{commit[:7]}.{digest[:12]}"


VERSION_SHAPE = re.compile(r"v?\d+(?:\.\d+)+(?:[-+][0-9A-Za-z.+-]*[0-9A-Za-z])?")
VERSION_LINE = re.compile(r"^\s*version\s*[:=]\s*(\S+)\s*$", re.I)


def canonical_version(text):
    """(version, None) from the one canonical field of a version output, or (None, reason)."""
    text = text.strip()
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if isinstance(obj, dict):
        v = obj.get("version")
        return (v, None) if isinstance(v, str) and v else (None, "JSON output without a \"version\" string")
    lines = [l for l in text.splitlines() if l.strip()]
    found = [m.group(1) for m in map(VERSION_LINE.match, lines) if m]
    if len(found) == 1:
        return found[0], None
    if len(found) > 1:
        return None, f"{len(found)} 'version:' lines (ambiguous)"
    if len(lines) != 1:
        return None, "no 'version:' line and more than one line of output (which one is installed?)"
    cands = {m.group(0) for m in VERSION_SHAPE.finditer(lines[0])}
    if len(cands) != 1:
        return None, f"{len(cands)} version-shaped values on the line (need exactly one)"
    return cands.pop(), None


def tokens(text):
    """Version-like tokens of a version command output, split on anything but [A-Za-z0-9._+-]."""
    out = set()
    for t in re.split(r"[^A-Za-z0-9._+-]+", text):
        t = t.strip(".-")
        if t:
            out.add(t)
            out.update(x for x in t.split("+") if x)
    return out


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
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
    c.add_argument("--sha256", help="hash of the installed artifact read on the target after the install")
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
            "build_id": build_id(a.version, a.commit, h.hexdigest()),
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
    if not isinstance(r, dict) or not all(isinstance(r.get(k), str) for k in ("sha256", "build_id", "version", "commit")):
        return fail(f"cannot read receipt: {a.receipt}")
    if r["build_id"] != build_id(r["version"], r["commit"], r["sha256"]):
        return fail(f"receipt build id {r['build_id']} does not carry its digest; rebuild the receipt")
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
    if r["build_id"] in tokens(text):
        print(f"installed matches {r['build_id']} (the output prints the build id)")
        return 0
    got, why = canonical_version(text)
    if got is None:
        print(f"INSTALLED VERSION DIFFERS: no canonical version in the output ({why}): {text.strip()[:200]}")
        return 1
    if got not in (r["version"], "v" + r["version"]):
        print(f"INSTALLED VERSION DIFFERS: expected {r['version']}, target says {got}")
        return 1
    sha = (a.sha256 or "").strip().split()[0].lower() if (a.sha256 or "").strip() else ""
    if a.sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", sha):
        return fail("--sha256 needs 64 hex characters")
    if not sha:
        print(f"VERSION {got} does not identify the artifact: two builds of one version share it; pass "
              f"--sha256 of the installed artifact read on the target, or make the product print the build id")
        return 1
    if sha != r["sha256"]:
        print(f"INSTALLED ARTIFACT DIFFERS: version {got} matches, but the installed hash {sha[:12]} is not "
              f"{r['sha256'][:12]} of {r['build_id']}")
        return 1
    print(f"installed matches {r['build_id']} (version {got} and artifact hash)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
