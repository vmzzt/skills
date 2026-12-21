#!/usr/bin/env python3
"""friction_candidates.py: repeats only, worst first, same ref counted once, usage errors exit 2."""
import json
import os
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "friction_candidates.py")
TMP = tempfile.mkdtemp(prefix="retro-")
fails = []


def write(name, text):
    p = os.path.join(TMP, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


def run(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({str(detail).strip()[:300]})"))
    if not ok:
        fails.append(name)


def jl(*objs):
    return "\n".join(json.dumps(o) for o in objs) + "\n"


log = write("a.jsonl", jl(
    {"date": "2026-12-01", "key": "fmt-wide", "cost_min": 20, "ref": "r1"},
    {"date": "2026-12-09", "key": "fmt-wide", "cost_min": 30, "ref": "r2"},
    {"date": "2026-12-10", "key": "once", "cost_min": 99, "ref": "r3"},
    {"date": "2026-12-10", "key": "flaky", "cost_min": 5, "ref": "r4"},
    {"date": "2026-12-11", "key": "flaky", "cost_min": 5, "ref": "r5"},
    {"date": "2026-12-12", "key": "flaky", "cost_min": 5, "ref": "r6"},
))
code, out, _ = run(log)
lines = out.splitlines()
check("repeats only, most frequent first", code == 0 and lines[1].startswith("flaky | 3") and lines[2].startswith("fmt-wide | 2 | 2 | 50")
      and "once" not in out, out)

dup = write("dup.jsonl", jl({"date": "2026-12-01", "key": "k", "ref": "same"}, {"date": "2026-12-02", "key": "k", "ref": "same"}))
code, out, _ = run(dup)
check("same key and ref counts once", code == 0 and out.startswith("no repeat"), out)

code, out, _ = run(log, "--since", "2026-12-10")
check("--since drops older lines", code == 0 and "fmt-wide" not in out and "flaky" in out, out)

code, out, _ = run(log, "--min", "3", "--json")
data = json.loads(out)
check("--min 3 --json lists one key", code == 0 and [g["key"] for g in data] == ["flaky"], out)

code, _, err = run(os.path.join(TMP, "missing.jsonl"))
check("missing file exits 2 with a short message", code == 2 and "Traceback" not in err and err.startswith("friction_candidates:"), err)

bad = write("bad.jsonl", "not json\n")
code, _, err = run(bad)
check("bad line exits 2", code == 2 and "Traceback" not in err, err)

notutf = os.path.join(TMP, "notutf.jsonl")
with open(notutf, "wb") as f:
    f.write(b"\xff\xfe")
code, _, err = run(notutf)
check("a file that is not UTF-8 exits 2", code == 2 and "Traceback" not in err and "UTF-8" in err, err)

nokey = write("nokey.jsonl", jl({"date": "2026-12-01"}))
code, _, err = run(nokey)
check("missing key exits 2", code == 2, err)

code, _, err = run(log, "--since", "yesterday")
check("bad --since exits 2", code == 2 and "Traceback" not in err, err)
code, _, err = run(log, "--min", "0")
check("--min 0 exits 2", code == 2, err)
code, _, err = run(log, "--bogus")
check("unknown option exits 2", code == 2, err)

sys.exit(1 if fails else 0)
