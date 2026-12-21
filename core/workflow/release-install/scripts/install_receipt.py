#!/usr/bin/env python3
"""Receipt of one build: what was built, from which commit, with which hash; checked on the target.

Usage:
  install_receipt.py build  --artifact FILE --commit SHA --version V --out RECEIPT.json [--payload FILE ...]
  install_receipt.py verify --receipt RECEIPT.json --sha256 HEX     # hash computed on the target
  install_receipt.py check  --receipt RECEIPT.json --installed TEXT [--sha256 HEX]
                                         # output of the version command, hash of the installed artifact

build:  writes the receipt (build id = <version>+<short commit>.<first 12 hex of the sha256>, sha256,
        size, commit, UTC time). Two artifacts never share a build id. Refuses to overwrite an
        existing receipt: a rebuild is a new build id. --payload (once per file): a file the package
        (zip, msi, deb) installs and the product runs; its sha256 goes in "payload", so the hash of the
        installed file is checked against the receipt (a package and the binary it holds never share a hash).
        Each payload must be a member of the package with the same bytes: zip, tar (any compression),
        deb (its data.tar) are opened here; msi and exe installers by the first of msiextract, 7z (also
        7zz, 7za; reads MSI and NSIS) or innoextract (Inno Setup) on PATH. A payload not inside, or a
        package no extractor lists, is exit 2.
verify: exit 0 when the hash read on the target equals the receipt; 1 otherwise.
check:  exit 0 when the output names this artifact: its build field ("build_id" or "build" of a JSON
        object, one "build:" line, or a token of a one-line output) is the build id, or its canonical
        version EQUALS the receipt version (a leading "v" allowed) AND --sha256 (hash of the installed
        file, read on the target after the install) equals a payload file of the receipt, or the
        artifact when the receipt has no payload (the hash of a package never proves an install). Any field that contradicts the receipt (another canonical version, another hash) fails,
        whatever else the output holds. The canonical version is the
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


class CannotList(Exception):
    pass


def _tar_hashes(fileobj):
    import tarfile
    out = set()
    try:
        with tarfile.open(fileobj=fileobj, mode="r:*") as t:
            for m in t:
                if m.isfile():
                    out.add(hashlib.sha256(t.extractfile(m).read()).hexdigest())
    except (tarfile.TarError, OSError, EOFError, ValueError) as e:
        raise CannotList(f"tar member unreadable: {e}")
    return out


def member_hashes(path):
    """sha256 of every file the package holds, read from the package itself (never a side file)."""
    import io
    import shutil
    import subprocess
    import tarfile
    import tempfile
    import zipfile
    with open(path, "rb") as f:
        head = f.read(8)
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            return {hashlib.sha256(z.read(i)).hexdigest() for i in z.infolist() if not i.is_dir()}
    if head == b"!<arch>\n":  # deb: an ar archive whose data.tar.* holds the installed files
        data = open(path, "rb").read()
        pos, out, seen = 8, set(), False
        while pos + 60 <= len(data):
            name = data[pos:pos + 16].decode("ascii", "replace").strip().rstrip("/")
            try:
                size = int(data[pos + 48:pos + 58].decode("ascii").strip())
            except ValueError:
                raise CannotList("malformed ar header")
            body = data[pos + 60:pos + 60 + size]
            if name.startswith("data.tar"):
                out |= _tar_hashes(io.BytesIO(body))
                seen = True
            pos += 60 + size + (size % 2)
        if not seen:
            raise CannotList("ar archive without data.tar")
        return out
    if tarfile.is_tarfile(path):
        with open(path, "rb") as f:
            return _tar_hashes(f)
    # msi (OLE header) and exe installers (MZ: NSIS, Inno Setup): the first extractor installed that
    # reads the package; every file it writes is a member
    extractors = []
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        extractors.append(("msiextract", lambda d: ["msiextract", "-C", d, path]))
    if head.startswith((b"\xd0\xcf\x11\xe0", b"MZ")):
        extractors += [(x, lambda d, x=x: [x, "x", "-y", "-o" + d, path]) for x in ("7z", "7zz", "7za")]
    if head.startswith(b"MZ"):
        extractors.append(("innoextract", lambda d: ["innoextract", "-s", "-d", d, path]))
    for exe, cmd in extractors:
        if not shutil.which(exe):
            continue
        with tempfile.TemporaryDirectory(prefix="receipt-pkg-") as d:
            r = subprocess.run(cmd(d), capture_output=True)
            got = {hashlib.sha256(open(os.path.join(w, n), "rb").read()).hexdigest()
                   for w, _, ns in os.walk(d) for n in ns}
            if r.returncode == 0 and got:
                return got
    raise CannotList("not a zip, tar or deb, and no msiextract, 7z or innoextract on PATH read it")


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


BUILD_LINE = re.compile(r"^\s*build(?:[ _-]?id)?\s*[:=]\s*(\S+)\s*$", re.I)


def build_field(text):
    """The build id the output states as its own field: "build_id" or "build" of a JSON object, one
    "build:" (or "build_id:") line, or any token of a one-line output. A line that only mentions an id
    (an expectation, a diagnostic) is not that field."""
    text = text.strip()
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if isinstance(obj, dict):
        return {str(obj[k]) for k in ("build_id", "build") if isinstance(obj.get(k), str)}
    lines = [l for l in text.splitlines() if l.strip()]
    found = {m.group(1) for m in map(BUILD_LINE.match, lines) if m}
    if found or len(lines) != 1:
        return found
    return tokens(lines[0])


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
    b.add_argument("--payload", action="append", default=[],
                   help="a file the package installs and the product runs (repeat per file)")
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
        payload = {}
        for f_ in a.payload:
            if not os.path.isfile(f_):
                return fail(f"payload file not found: {f_}")
            name = os.path.basename(f_)
            if name in payload:
                return fail(f"two payload files named {name}; give each installed file once")
            with open(f_, "rb") as fh:
                payload[name] = hashlib.sha256(fh.read()).hexdigest()
        if payload:
            try:
                members = member_hashes(a.artifact)
            except CannotList as e:
                return fail(f"cannot list the members of {a.artifact} ({e}); a payload is checked "
                            "against the package, never trusted as given. Install an extractor, or build "
                            "the receipt without --payload: Step 5 then checks the build id the product prints")
            outside = sorted(n for n, d in payload.items() if d not in members)
            if outside:
                return fail(f"payload not inside {os.path.basename(a.artifact)} with the same bytes: "
                            f"{', '.join(outside)}; pass the file the package installs")
        receipt = {
            "build_id": build_id(a.version, a.commit, h.hexdigest()),
            "version": a.version,
            "commit": a.commit,
            "artifact": os.path.basename(a.artifact),
            "size": os.path.getsize(a.artifact),
            "sha256": h.hexdigest(),
            "built_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        if payload:
            receipt["payload"] = payload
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
    payload = r.get("payload") or {}
    if not isinstance(payload, dict) or not all(isinstance(v, str) for v in payload.values()):
        return fail(f"receipt payload must map file names to sha256: {a.receipt}")
    sha = (a.sha256 or "").strip().split()[0].lower() if (a.sha256 or "").strip() else ""
    if a.sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", sha):
        return fail("--sha256 needs 64 hex characters")
    # every field of the one observation must agree with the receipt; one that contradicts it fails,
    # whatever else the text holds
    got, why = canonical_version(text)
    by_id = r["build_id"] in build_field(text)
    if got is not None and got not in (r["version"], "v" + r["version"], r["build_id"]):
        print(f"INSTALLED VERSION DIFFERS: expected {r['version']}, target says {got}")
        return 1
    known = {v: k for k, v in payload.items()} or {
        r["sha256"]: r["artifact"] if isinstance(r.get("artifact"), str) else "artifact"}
    if payload and sha == r["sha256"] and sha not in known:
        print(f"PACKAGE HASH: {sha[:12]} is the package of {r['build_id']}, which says nothing about what was "
              f"installed; read the hash of the installed file ({', '.join(sorted(payload))}) on the target")
        return 1
    if sha and sha not in known:
        print(f"INSTALLED ARTIFACT DIFFERS: the installed hash {sha[:12]} is neither the artifact "
              f"{r['sha256'][:12]} of {r['build_id']} nor a payload file of its receipt")
        return 1
    if by_id:
        print(f"installed matches {r['build_id']} (the output states the build id"
              + (f"; hash of {known[sha]})" if sha else ")"))
        return 0
    if got is None:
        print(f"INSTALLED VERSION DIFFERS: no canonical version in the output ({why}): {text.strip()[:200]}")
        return 1
    if not sha:
        print(f"VERSION {got} does not identify the artifact: two builds of one version share it; pass "
              f"--sha256 of the installed artifact read on the target, or make the product print the build id")
        return 1
    print(f"installed matches {r['build_id']} (version {got} and hash of {known[sha]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
