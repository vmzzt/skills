#!/usr/bin/env python3
"""check_spec.py, rules of spec-bdd Step 2 and Step 4: every scenario names its test (path::name and
layer) and its finish line (`FLn step m` or `none: reason`), technical scenarios too; every section
has content, an empty one says "None" or "not applicable" with one line why."""
import json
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
# the step count is counted, never only declared (finish-line template: "Steps: <n> (the numbered steps
# of the script)"): a numbered list under the FL heading, or the steps of a journey JSON script


def run_own_fl(fl_text, ref, files=()):
    d = tempfile.mkdtemp(prefix="spec-fl-")
    for name, body in files:
        with open(os.path.join(d, name), "w", encoding="utf-8") as f:
            f.write(body)
    fl = os.path.join(d, "finish-line.md")
    with open(fl, "w", encoding="utf-8") as f:
        f.write(fl_text)
    p = os.path.join(d, "spec.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write(re.sub(r"Finish line: FL1[^\n]*", "Finish line: " + ref, SPEC))
    r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--matrix", os.path.join(WALK, "requirements.md"),
                        "--finish-line", fl], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


FL_ONE = "## FL1: save\n- Steps: 900\n1. Save the note.\n"
code, out = run_own_fl(FL_ONE, "FL1 step 900")
check("'Steps: 900' over 1 numbered step is refused", code == 1 and "counted" in out, out)
FL_TWO = "## FL1: save\n- Steps: 2\n1. Save the note.\n2. Read it back.\n"
code, out = run_own_fl(FL_TWO, "FL1 step 2")
check("step 2 of 2 numbered steps passes", code == 0, out)
code, out = run_own_fl(FL_TWO, "FL1 step 3")
check("step 3 of 2 numbered steps is refused", code == 1 and "step 3" in out, out)
journey = json.dumps({"name": "j", "steps": [{"do": "http"}, {"do": "http"}, {"do": "http"}]})
FL_JSON = "## FL1: api\n- Steps: 3\n- Script: `journey.json` (driver: api)\n"
code, out = run_own_fl(FL_JSON, "FL1 step 3", [("journey.json", journey)])
check("steps counted from a journey JSON script pass", code == 0, out)
code, out = run_own_fl(FL_JSON.replace("Steps: 3", "Steps: 4"), "FL1 step 4", [("journey.json", journey)])
check("'Steps: 4' over a journey of 3 steps is refused", code == 1 and "counted" in out, out)
FL_TS = "## FL1: ui\n- Steps: 4\n- Script: `e2e/save.spec.ts` (driver: playwright)\n"
code, out = run_own_fl(FL_TS, "FL1 step 2")
check("steps that cannot be counted are refused (list them under the heading)", code == 1
      and "numbered list" in out, out)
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
