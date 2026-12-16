#!/usr/bin/env python3
"""check_plan.py builds the dependency graph from one task per id (CONTRACT section 4: ids T1, T2, ...
are unique). A repeated task heading or a repeated field inside a task is a problem, so a second
`T1` can never hide the first one's cycle or fields."""
import os
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "check_plan.py")
TMP = tempfile.mkdtemp(prefix="plan-")
fails = []


def task(tid, title, depends, extra=""):
    return (f"### {tid}: {title}\nFiles: app.py\nCommand: app --version\nDone when: prints 1.2\nHours: 1\n"
            f"Owner: app\nDepends on: {depends}\n{extra}")


def run(text):
    p = os.path.join(TMP, "plan.md")
    with open(p, "w") as f:
        f.write(text)
    r = subprocess.run([sys.executable, "-I", SCRIPT, p], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({detail.strip()[:300]})"))
    if not ok:
        fails.append(name)


code, out = run(task("T1", "first", "T1"))
check("control: a self dependency is a cycle", code == 1 and "cycle" in out, out)
code, out = run(task("T1", "first", "T1") + "\n" + task("T1", "second", ""))
check("a repeated task id is refused", code == 1 and "T1" in out and "duplicate" in out, out)
code, out = run(task("T1", "first", "", "Hours: 9\n"))
check("a repeated field inside a task is refused", code == 1 and "Hours" in out and "duplicate" in out, out)
code, out = run(task("T1", "first", "") + "\n" + task("T2", "second", "T1"))
check("control: two distinct tasks pass", code == 0, out)
sys.exit(1 if fails else 0)
