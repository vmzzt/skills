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

# two proposals that supersede the same record: after the first is accepted, the second no longer
# supersedes a decision in force; accepting it would leave two accepted records for one decision
d2 = tempfile.mkdtemp(prefix="adr2-")
a1 = subprocess.run(["bash", SCRIPT, d2, "cache policy"], capture_output=True, text=True).stdout.strip()
subprocess.run(["bash", SCRIPT, d2, "--accept", "1"], capture_output=True, text=True)
p2 = subprocess.run(["bash", SCRIPT, d2, "cache in redis", "--supersedes", "1"], capture_output=True, text=True).stdout.strip()
p3 = subprocess.run(["bash", SCRIPT, d2, "cache in memory", "--supersedes", "1"], capture_output=True, text=True).stdout.strip()
r2 = subprocess.run(["bash", SCRIPT, d2, "--accept", "2"], capture_output=True, text=True)
check("first successor is accepted", r2.returncode == 0 and status(p2) == "accepted", r2.stdout + r2.stderr)
r3 = subprocess.run(["bash", SCRIPT, d2, "--accept", "3"], capture_output=True, text=True)
check("second successor of a record already superseded is refused", r3.returncode == 1
      and "superseded" in r3.stderr, r3.stdout + r3.stderr)
check("the refused successor stays proposed and the first stays in force",
      status(p3) == "proposed" and status(p2) == "accepted" and status(a1) == "superseded by ADR-002",
      f"{status(p3)} {status(p2)} {status(a1)}")
check("index keeps one accepted record for the decision",
      open(os.path.join(d2, "INDEX.md")).read().count("| accepted |") == 1, open(os.path.join(d2, "INDEX.md")).read())
raise SystemExit(1 if fails else 0)
