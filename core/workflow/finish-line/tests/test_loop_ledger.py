#!/usr/bin/env python3
"""loop_ledger.py keeps the ceiling of rounds and cost (PRINCIPLES 1: the loop runs with a ceiling of
rounds and cost). A cost or limit that is not a finite number (nan, inf) is a usage error on the CLI
and a bad ledger when read back (exit 2), never a ceiling that can no longer be reached."""
import json
import os
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "loop_ledger.py")
TMP = tempfile.mkdtemp(prefix="ledger-")
fails = []


def run(ledger, *args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, ledger, *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({detail.strip()[:300]})"))
    if not ok:
        fails.append(name)


led = os.path.join(TMP, "a.json")
run(led, "init", "--max-rounds", "5", "--max-cost", "10")
code, out = run(led, "record", "--build", "b1", "--result", "fail", "--cost", "nan", "--signature", "x")
check("record --cost nan is a usage error", code == 2, out)
code, out = run(led, "record", "--build", "b1", "--result", "fail", "--cost", "inf", "--signature", "x")
check("record --cost inf is a usage error", code == 2, out)
for bad in ("nan", "inf"):
    code, out = run(os.path.join(TMP, f"i-{bad}.json"), "init", "--max-rounds", "5", "--max-cost", bad)
    check(f"init --max-cost {bad} is a usage error", code == 2, out)

# a ledger edited by hand with a non finite cost is refused when read
led = os.path.join(TMP, "b.json")
json.dump({"max_rounds": 5, "max_cost": 10.0, "cost_unit": "min", "stuck_after": 3,
           "rounds": [{"n": 1, "build": "b1", "result": "fail", "cost": float("nan"), "signature": "x"}]},
          open(led, "w"))
code, out = run(led, "status")
check("status on a ledger holding a nan cost exits 2", code == 2, out)
code, out = run(led, "record", "--build", "b1", "--result", "fail", "--cost", "11", "--signature", "y")
check("record on a ledger holding a nan cost exits 2", code == 2, out)

# control: 11 minutes against a ceiling of 10 is CEILING
led = os.path.join(TMP, "c.json")
run(led, "init", "--max-rounds", "5", "--max-cost", "10")
code, out = run(led, "record", "--build", "b1", "--result", "fail", "--cost", "11", "--signature", "y")
check("11 against a ceiling of 10 is CEILING", code == 20, out)
sys.exit(1 if fails else 0)
