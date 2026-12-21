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
# a weekday is calendar planning on every day of the week, in both languages (SKILL Step 2.7: never a weekday name)
for day in ("Saturday", "sunday", "sábado", "Sabado", "domingo"):
    code, out = run(task("T1", "first", "") + f"\nLands at: {day} 10:00\n")
    check(f"a plan that names {day} is refused", code == 1 and "calendar-day" in out, out)
code, out = run(task("T1", "first", "").replace("Files: app.py", "Files: src/Domingos/a.py"))
check("control: a folder named Domingos is no weekday", code == 0, out)
# the template the agent copies holds no landing date: a date comes only from the wave layer, never in the plan
TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(SCRIPT)), "references", "plan-template.md")
block = open(TEMPLATE, encoding="utf-8").read().split("```markdown\n", 1)[1].split("\n```", 1)[0]
check("the plan template asks for no landing date", "Lands at" not in block and "<date" not in block, block)
code, out = run(block)
check("control: the plan template passes", code == 0, out)
# a file that is not UTF-8 (a PowerShell redirect) is a usage error, never a traceback
p = os.path.join(TMP, "utf16.md")
open(p, "wb").write(task("T1", "first", "").encode("utf-16"))
good = os.path.join(TMP, "good.md")
open(good, "w").write(task("T1", "first", ""))
for args in ([p], [good, "--spec", p]):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)
    check("a file in another encoding exits 2 with a short message", r.returncode == 2 and "Traceback" not in r.stderr, r.stderr[-200:])
sys.exit(1 if fails else 0)
