#!/usr/bin/env python3
"""new_record.sh: a proposed record never retires the decision in force (decision-record Rules: status
stays `proposed` until the owner or the team closes it). `--supersedes` only links the proposal; the
old record becomes `superseded by ADR-<new>` at `--accept <new>`, in the files and in INDEX.md."""
import os
import re
import subprocess
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "new_record.sh")
fails = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({detail.strip()[:300]})"))
    if not ok:
        fails.append(name)


def status(path):
    m = re.search(r"^status: (.*)$", open(path).read(), re.M)
    return m.group(1) if m else None


d = tempfile.mkdtemp(prefix="adr-")
r = subprocess.run(["bash", SCRIPT, d, "local mode"], capture_output=True, text=True)
old = r.stdout.strip()
s = open(old).read().replace("status: proposed", "status: accepted")
open(old, "w").write(s)
idx = os.path.join(d, "INDEX.md")
text = open(idx).read().replace("| proposed |", "| accepted |")
open(idx, "w").write(text)

r = subprocess.run(["bash", SCRIPT, d, "remote mode", "--supersedes", "1"], capture_output=True, text=True)
new = r.stdout.strip()
check("proposal is created", r.returncode == 0 and os.path.exists(new), r.stderr)
check("old record stays accepted while the proposal is proposed", status(old) == "accepted", status(old))
check("index keeps the old record accepted", "| local mode | accepted |" in open(idx).read(), open(idx).read())
check("proposal links what it would supersede", "origin: supersedes ADR-001" in open(new).read())

r = subprocess.run(["bash", SCRIPT, d, "--accept", "2"], capture_output=True, text=True)
check("--accept exits 0", r.returncode == 0, r.stdout + r.stderr)
check("after accept the new record is accepted", status(new) == "accepted", status(new))
check("after accept the old record is superseded", status(old) == "superseded by ADR-002", status(old))
text = open(idx).read()
check("after accept the index shows both", "| local mode | superseded by ADR-002 |" in text
      and "| remote mode | accepted |" in text, text)
r = subprocess.run(["bash", SCRIPT, d, "--accept", "9"], capture_output=True, text=True)
check("--accept of a missing record exits 1", r.returncode == 1, r.stdout + r.stderr)
raise SystemExit(1 if fails else 0)
