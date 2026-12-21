#!/usr/bin/env python3
"""install_receipt.py: the build id names one artifact (release-install step 1: "a rebuild is a new build
id"; client-sim Go: a pass counts only on the build id that ships) and the read back proves the version
by equality, never by a substring (release-install step 5)."""
import json
import os
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "install_receipt.py")
TMP = tempfile.mkdtemp(prefix="receipt-")
fails = []


def run(*args):
    return subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({detail})"))
    if not ok:
        fails.append(name)


def build(content, name):
    art = os.path.join(TMP, name + ".bin")
    with open(art, "w") as f:
        f.write(content)
    out = os.path.join(TMP, name + ".json")
    r = run("build", "--artifact", art, "--commit", "1234567890abcdef", "--version", "1.2.3", "--out", out)
    return r, out


ra, a = build("bytes A\n", "a")
rb, b = build("bytes B\n", "b")
ida = json.load(open(a))["build_id"] if ra.returncode == 0 else None
idb = json.load(open(b))["build_id"] if rb.returncode == 0 else None
check("two artifacts of the same commit and version get two build ids", ida and idb and ida != idb, f"{ida} {idb}")
r = json.load(open(a)) if ra.returncode == 0 else {}
check("the build id carries the artifact digest", r and r["sha256"][:12] in r["build_id"], r.get("build_id"))

# read back: equality of a version token, never a substring
c = run("check", "--receipt", a, "--installed", "app 11.2.30", "--sha256", r.get("sha256", ""))
check("installed 11.2.30 does not match receipt 1.2.3", c.returncode == 1, c.stdout + c.stderr)
c = run("check", "--receipt", a, "--installed", "app 1.2.3.1", "--sha256", r.get("sha256", ""))
check("installed 1.2.3.1 does not match receipt 1.2.3", c.returncode == 1, c.stdout + c.stderr)
sha_a = r.get("sha256", "")
sha_b = json.load(open(b))["sha256"] if rb.returncode == 0 else ""
c = run("check", "--receipt", a, "--installed", "app 1.2.3 (1234567)", "--sha256", sha_a)
check("installed 1.2.3 with the hash of artifact A matches receipt A", c.returncode == 0, c.stdout + c.stderr)
c = run("check", "--receipt", a, "--installed", "app version v1.2.3", "--sha256", sha_a)
check("installed v1.2.3 matches receipt 1.2.3", c.returncode == 0, c.stdout + c.stderr)

# the same version text never identifies which artifact is active (step 5 reads the build)
c = run("check", "--receipt", a, "--installed", "app 1.2.3 (1234567)")
check("version and commit alone do not identify artifact A (B has the same)", c.returncode == 1
      and "does not identify" in c.stdout, c.stdout + c.stderr)
c = run("check", "--receipt", a, "--installed", "app 1.2.3 (1234567)", "--sha256", sha_b)
check("same version on the target with the hash of artifact B fails receipt A", c.returncode == 1, c.stdout + c.stderr)
c = run("check", "--receipt", a, "--installed", "app 1.2.3 build " + (ida or "x"))
check("an output that prints the build id identifies the artifact", c.returncode == 0, c.stdout + c.stderr)

# the version is read from one canonical field, never from any token of a diagnostic text
diag = "installed: 1.1.0\nupdate available: 1.2.3"
c = run("check", "--receipt", a, "--installed", diag, "--sha256", sha_a)
check("a diagnostic naming 1.2.3 on another line than the installed 1.1.0 fails", c.returncode == 1,
      c.stdout + c.stderr)
c = run("check", "--receipt", a, "--installed", "app 1.1.0 (needs 1.2.3)", "--sha256", sha_a)
check("two versions on one line are ambiguous and fail", c.returncode == 1, c.stdout + c.stderr)
c = run("check", "--receipt", a, "--installed", "name: app\nversion: 1.2.3\nnote: was 1.1.0", "--sha256", sha_a)
check("a 'version:' line is the canonical field", c.returncode == 0, c.stdout + c.stderr)
c = run("check", "--receipt", a, "--installed", '{"name": "app", "version": "1.2.3", "min": "1.0.0"}', "--sha256", sha_a)
check("a JSON object with version is the canonical field", c.returncode == 0, c.stdout + c.stderr)
c = run("check", "--receipt", a, "--installed", "build 9912345678")
check("a longer number holding the short commit does not match", c.returncode == 1, c.stdout + c.stderr)

# one observation, two fields: a field that contradicts the receipt fails, whatever else the text holds
c = run("check", "--receipt", a, "--installed", "version: 1.2.3\nexpected build: " + (ida or "x"), "--sha256", sha_b)
check("the id of A on an 'expected' line with the hash of B fails receipt A", c.returncode == 1, c.stdout + c.stderr)
c = run("check", "--receipt", a, "--installed", "version: 1.2.3\nexpected build: " + (ida or "x"))
check("the id of A on a line that is not the build field does not identify A", c.returncode == 1, c.stdout + c.stderr)
c = run("check", "--receipt", a, "--installed", "version: 11.2.30\nexpected build: " + (ida or "x"), "--sha256", sha_a)
check("installed 11.2.30 with the id of A on another line fails receipt 1.2.3", c.returncode == 1, c.stdout + c.stderr)
c = run("check", "--receipt", a, "--installed", "version: 1.2.3\nbuild: " + (ida or "x"))
check("a 'build:' line with the id of A identifies A", c.returncode == 0, c.stdout + c.stderr)

# a package (zip, msi) is not the file the product runs: the receipt names both digests
import hashlib, zipfile
binary = os.path.join(TMP, "app")
open(binary, "wb").write(b"\x7fELF the binary")
pkg = os.path.join(TMP, "app.zip")
with zipfile.ZipFile(pkg, "w") as z:
    z.write(binary, "app")
outp = os.path.join(TMP, "pkg.json")
rp = run("build", "--artifact", pkg, "--commit", "1234567890abcdef", "--version", "1.2.3", "--out", outp,
         "--payload", binary)
check("build records the package and its payload", rp.returncode == 0 and
      json.load(open(outp)).get("payload", {}).get("app") == hashlib.sha256(open(binary, "rb").read()).hexdigest(),
      rp.stdout + rp.stderr)
sha_bin = hashlib.sha256(open(binary, "rb").read()).hexdigest()
c = run("check", "--receipt", outp, "--installed", "app 1.2.3", "--sha256", sha_bin)
check("the hash of the installed binary matches the payload of the package receipt", c.returncode == 0,
      c.stdout + c.stderr)
c = run("check", "--receipt", outp, "--installed", "app 1.2.3", "--sha256", sha_b)
check("another hash matches neither the package nor its payload", c.returncode == 1, c.stdout + c.stderr)
# the hash of the package proves the copy (Step 3), never what was installed (Step 5): the receipt names
# the payload, so the package hash is refused, also when the output states the build id
sha_pkg = hashlib.sha256(open(pkg, "rb").read()).hexdigest()
for said in ("app 1.2.3", "app 1.2.3 build " + json.load(open(outp))["build_id"]):
    c = run("check", "--receipt", outp, "--installed", said, "--sha256", sha_pkg)
    check(f"the package hash is no proof of install when the receipt has a payload ({said[:9]}...)",
          c.returncode == 1 and "package" in c.stdout, c.stdout + c.stderr)
c = run("verify", "--receipt", outp, "--sha256", sha_pkg)
check("control: the package hash still verifies the copy on the target", c.returncode == 0, c.stdout + c.stderr)

# a payload is a file the package installs: it must be a member of the package, with the same bytes
# (release-install Step 1: "a package holds the file the product runs"); an outside file never enters
import io, tarfile
old_bin = os.path.join(TMP, "app-old")
open(old_bin, "wb").write(b"\x7fELF the OLD binary")


def receipt_of(art, payload, name):
    out = os.path.join(TMP, name + ".json")
    return run("build", "--artifact", art, "--commit", "1234567890abcdef", "--version", "1.2.3", "--out", out,
               "--payload", payload)


rz = receipt_of(pkg, old_bin, "zip-outside")
check("zip: a payload that is not a member of the package is refused", rz.returncode == 2
      and "not inside" in rz.stderr, rz.stdout + rz.stderr)
tgz = os.path.join(TMP, "app.tar.gz")
with tarfile.open(tgz, "w:gz") as t:
    t.add(binary, "usr/bin/app")
check("tar.gz: a payload that is a member passes", receipt_of(tgz, binary, "tgz-in").returncode == 0)
rt = receipt_of(tgz, old_bin, "tgz-outside")
check("tar.gz: a payload that is not a member is refused", rt.returncode == 2, rt.stdout + rt.stderr)


def ar_member(name, data):
    return (f"{name + '/':<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n").encode() + data + (b"\n" if len(data) % 2 else b"")


buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w:gz") as t:
    t.add(binary, "./usr/bin/app")
deb = os.path.join(TMP, "app.deb")
open(deb, "wb").write(b"!<arch>\n" + ar_member("debian-binary", b"2.0\n") + ar_member("data.tar.gz", buf.getvalue()))
check("deb: a payload in data.tar passes", receipt_of(deb, binary, "deb-in").returncode == 0)
rd = receipt_of(deb, old_bin, "deb-outside")
check("deb: a payload outside data.tar is refused", rd.returncode == 2, rd.stdout + rd.stderr)
unknown = os.path.join(TMP, "setup.exe")
open(unknown, "wb").write(b"MZ an installer the script cannot open")
ru = receipt_of(unknown, binary, "exe")
check("a package whose members the script cannot list refuses --payload (exit 2, never trusted)",
      ru.returncode == 2 and "cannot list" in ru.stderr, ru.stdout + ru.stderr)
check("the refusal says the way left: no --payload, Step 5 checks the build id the product prints",
      "build id" in ru.stderr, ru.stderr)

# an .exe installer (NSIS) or an .msi with no msiextract: 7-Zip lists them (release-install Step 1 says
# "installer"). A stand-in 7z on PATH extracts a fixed tree, so the test needs no real installer.
fakebin = os.path.join(TMP, "fakebin")
os.makedirs(fakebin)
inside = os.path.join(TMP, "inside.bin")
with open(os.path.join(fakebin, "7z"), "w") as f:
    f.write(f"""#!/bin/sh
# stand-in for: 7z x -y -o<dir> <package>
[ "$1" = x ] || exit 2
for a in "$@"; do case "$a" in -o*) out="${{a#-o}}";; esac; done
mkdir -p "$out/app" && cp {inside!r} "$out/app/app.exe"
""")
os.chmod(os.path.join(fakebin, "7z"), 0o755)
env7z = dict(os.environ, PATH=fakebin + os.pathsep + os.environ.get("PATH", ""))


def receipt_7z(art, payload, name):
    out = os.path.join(TMP, name + ".json")
    return subprocess.run([sys.executable, "-I", SCRIPT, "build", "--artifact", art, "--commit", "1234567890abcdef",
                           "--version", "1.2.3", "--out", out, "--payload", payload],
                          capture_output=True, text=True, env=env7z)


import shutil
shutil.copy(binary, inside)
for kind, head in (("exe", b"MZ nsis installer"), ("msi", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 msi")):
    pkg_ = os.path.join(TMP, "setup." + kind)
    open(pkg_, "wb").write(head)
    r_in = receipt_7z(pkg_, binary, kind + "-7z-in")
    check(f"{kind}: a payload 7-Zip finds in the installer passes", r_in.returncode == 0, r_in.stdout + r_in.stderr)
    r_out = receipt_7z(pkg_, old_bin, kind + "-7z-out")
    check(f"{kind}: a payload 7-Zip does not find is refused", r_out.returncode == 2 and "not inside" in r_out.stderr,
          r_out.stdout + r_out.stderr)

# a receipt whose build id does not name its digest is refused (edited or older receipt)
bad = dict(r, build_id="1.2.3+1234567")
p = os.path.join(TMP, "bad.json")
json.dump(bad, open(p, "w"))
v = run("verify", "--receipt", p, "--sha256", r.get("sha256", "0" * 64))
check("verify refuses a receipt whose build id does not carry its digest", v.returncode == 2, v.stdout + v.stderr)
sys.exit(1 if fails else 0)
