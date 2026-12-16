#!/usr/bin/env python3
"""check_spec.py, rules of spec-bdd Step 2 and Step 4: every scenario names its test (path::name and
layer) and its finish line (`FLn step m` or `none: reason`), technical scenarios too; every section
has content, an empty one says "None" or "not applicable" with one line why."""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SCRIPT = os.path.join(HERE, "scripts", "check_spec.py")
WALK = os.path.join(ROOT, "profiles", "example", "walkthrough")
SPEC = open(os.path.join(WALK, "spec.md"), encoding="utf-8").read()
TMP = tempfile.mkdtemp(prefix="spec-")
fails = []


def run(text):
    p = os.path.join(TMP, "spec.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--matrix", os.path.join(WALK, "requirements.md")],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def run_fl(text):
    p = os.path.join(TMP, "spec.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--matrix", os.path.join(WALK, "requirements.md"),
                        "--finish-line", os.path.join(WALK, "finish-line.md")], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({detail.strip()[:400]})"))
    if not ok:
        fails.append(name)


code, out = run(SPEC)
check("walkthrough spec passes", code == 0, out)
# S1 is technical (no AC): its test still needs path::name
code, out = run(SPEC.replace("Test: tests/orders/create.spec.ts::creates order and returns 201 (layer: integration)",
                             "Test: (layer: integration)"))
check("technical scenario with only a layer is refused", code == 1 and "S1" in out, out)
code, out = run(SPEC.replace("Finish line: FL1 step 1\n", ""))
check("scenario without a finish line link is refused", code == 1 and "S1" in out and "Finish line" in out, out)
code, out = run(SPEC.replace("Finish line: FL1 step 1", "Finish line: none"))
check("finish line 'none' without reason is refused", code == 1 and "S1" in out, out)
# the finish line names one identifiable step: FLn step m (or steps m and k), never a bare FL id
for bad in ("FL1", "FL1 somewhere", "FL1 step", "FL1 step x"):
    code, out = run(SPEC.replace("Finish line: FL1 step 1", "Finish line: " + bad))
    check(f"finish line '{bad}' without a step number is refused", code == 1 and "S1" in out, out)
code, out = run(SPEC.replace("Finish line: FL1 step 1", "Finish line: FL1 steps 1 and 2"))
check("finish line 'FL1 steps 1 and 2' passes", code == 0, out)
# with the finish line file, the FL id must exist in it
code, out = run_fl(SPEC.replace("Finish line: FL1 step 1", "Finish line: FL7 step 1"))
check("finish line id absent from the finish line file is refused", code == 1 and "FL7" in out, out)
# with the finish line file, the step must exist in that FL (its 'Steps: n' line)
code, out = run_fl(SPEC.replace("Finish line: FL1 step 1", "Finish line: FL1 step 900"))
check("a step the finish line does not have is refused", code == 1 and "step 900" in out, out)
code, out = run_fl(SPEC)
check("steps inside the finish line pass", code == 0, out)
code, out = run_fl(SPEC)
check("walkthrough spec passes with its finish line file", code == 0, out)
body = re.search(r"## Observability\n\n.*?\n\n", SPEC, re.S).group(0)
code, out = run(SPEC.replace(body, "## Observability\n\n"))
check("empty section is refused", code == 1 and "Observability" in out, out)
code, out = run(SPEC.replace(body, "## Observability\n\nNone\n\n"))
check("'None' without why is refused", code == 1 and "Observability" in out, out)
code, out = run(SPEC.replace(body, "## Observability\n\nNone: no new failure path.\n\n"))
check("'None: why' passes", code == 0, out)
sys.exit(1 if fails else 0)
