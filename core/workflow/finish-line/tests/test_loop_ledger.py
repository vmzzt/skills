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

# the last line of the output re-anchors the agent on the item marked in QUEUE.md (also after a compaction)
qdir = tempfile.mkdtemp(prefix="queue-")
open(os.path.join(qdir, "QUEUE.md"), "w").write("- [x] T1 done\n- [>] T2 Reject expired invitation\n- [ ] T3 later\n")
led = os.path.join(TMP, "d.json")
run(led, "init", "--max-rounds", "5", "--max-cost", "10")
r = subprocess.run([sys.executable, "-I", SCRIPT, led, "record", "--build", "b1", "--result", "fail", "--cost", "1",
                    "--signature", "z"], capture_output=True, text=True, cwd=qdir)
check("record ends with the active item", r.stdout.rstrip("\n").split("\n")[-1] == "Active item: T2 Reject expired invitation", r.stdout)
check("the decision exit code is kept", r.returncode == 0, r.stdout)
r = subprocess.run([sys.executable, "-I", SCRIPT, led, "status", "--json"], capture_output=True, text=True, cwd=qdir)
check("status --json stays a single JSON object and the anchor goes to stderr", json.loads(r.stdout)["decision"] == "CONTINUE"
      and "Active item: T2" in r.stderr, r.stdout + r.stderr)
r = subprocess.run([sys.executable, "-I", SCRIPT, led, "status"], capture_output=True, text=True, cwd=TMP)
check("no queue prints no anchor", "Active item" not in r.stdout + r.stderr, r.stdout)

# `record` exits with the decision, so the skill must name every code: an agent that reads "exit 10" as a
# failed command records the round twice
SKILL = open(os.path.join(os.path.dirname(os.path.dirname(SCRIPT)), "SKILL.md"), encoding="utf-8").read()
seen = {}
for name, steps in {"CONTINUE": [("fail", "x")], "PASS": [("pass", "")], "CEILING": [("fail", c) for c in "abcde"],
                    "STUCK": [("fail", "x")] * 3, "FLAKY": [("fail", "x"), ("pass", "")]}.items():
    led = os.path.join(TMP, f"code-{name}.json")
    run(led, "init", "--max-rounds", "5", "--max-cost", "100")
    for i, (res, sig) in enumerate(steps):
        code, out = run(led, "record", "--build", "b1" if name == "FLAKY" else f"b{i}", "--result", res, "--cost", "1",
                        "--signature", sig)
    seen[name] = code
    check(f"record exits with the code of {name} that the skill names", out.startswith(name)
          and f"{code} `{name}`" in SKILL, f"{code} {out}")
check("control: the five decisions have five codes", len(set(seen.values())) == 5, str(seen))

# one record per round, after the evaluator: a disagree is a fail of that round, never FLAKY
led = os.path.join(TMP, "evaluator.json")
run(led, "init", "--max-rounds", "5", "--max-cost", "100")
code, out = run(led, "record", "--build", "b2", "--result", "fail", "--cost", "5", "--signature", "disagree: old label")
check("a disagree recorded once is CONTINUE", code == 0 and out.startswith("CONTINUE"), out)
check("the skill puts the evaluator before the one record of the round", "Before `record`" in SKILL
      and "ONE `record` per round" in SKILL)
sys.exit(1 if fails else 0)
