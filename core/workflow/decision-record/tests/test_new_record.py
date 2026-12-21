#!/usr/bin/env python3
"""new_record.sh: a proposed record never retires the decision in force (decision-record Rules: status
stays `proposed` until the owner or the team closes it). `--supersedes` only links the proposal; the
old record becomes `superseded by ADR-<new>` at `--accept <new>`, in the files and in INDEX.md."""
import json
import os
import re
import shutil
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
# usage errors and records that cannot be linked write nothing (AGENTS.md: a usage error exits 2)
def new(folder, *args, env=None):
    return subprocess.run(["bash", SCRIPT, folder, *args], capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


d3 = tempfile.mkdtemp(prefix="adr3-")
for label, args, want in (("--supersedes that is not a number", ("bad", "--supersedes", "abc"), 2),
                          ("--supersedes of a missing record", ("bad", "--supersedes", "99"), 1),
                          ("a title with a pipe", ("Envelope type: v1 | v2",), 2),
                          ("a title with a line break", ("one\ntwo",), 2)):
    r = new(d3, *args)
    check(f"{label} exits {want}", r.returncode == want, f"{r.returncode} {r.stdout}{r.stderr}")
    check(f"{label} writes nothing", os.listdir(d3) == [], str(os.listdir(d3)))
blocked = os.path.join(d3, "file")
open(blocked, "w").close()
r = new(blocked, "title")
check("a file in place of the folder exits 2", r.returncode == 2 and not r.stdout, r.stdout + r.stderr)

# the title is data: a colon, quotes or a backslash keep the frontmatter valid (a JSON string is YAML)
for title in ("Decisão: usar fila única", 'usar "outbox" em C:\\fila', "índice # único"):
    f = new(d3, title, env={"LC_ALL": "C"}).stdout.strip()
    line = re.search(r"^title: (.*)$", open(f, encoding="utf-8").read(), re.M).group(1)
    try:
        ok = json.loads(line) == title
    except ValueError:
        ok = False
    check(f"frontmatter title round-trips: {title}", ok, line)
    if "Decis" in title:
        check("slug keeps the letters without a UTF-8 locale", f.endswith("-decisao-usar-fila-unica.md"), f)

# parallel branches: one number, two files; nothing is accepted by chance
d4, d5 = tempfile.mkdtemp(prefix="adr4-"), tempfile.mkdtemp(prefix="adr5-")
one = new(d4, "cache no banco").stdout.strip()
two = shutil.copy(new(d5, "fila de email").stdout.strip(), d4)
r = new(d4, "--accept", "1")
check("--accept of a number with two files exits 1 and writes nothing",
      r.returncode == 1 and status(one) == "proposed" and status(two) == "proposed", r.stdout + r.stderr)
r = new(d4, "next", "--supersedes", "1")
check("--supersedes of a number with two files exits 1", r.returncode == 1 and len(os.listdir(d4)) == 3, r.stdout + r.stderr)
os.rename(two, os.path.join(d4, "ADR-1000-fila.md"))
check("a number above 999 is found", new(d4, "--accept", "1000").returncode == 0)
raise SystemExit(1 if fails else 0)
