#!/usr/bin/env python3
"""An owner approval names the exact content it approved (task-intake Step 5, spec-bdd Step 6: the
owner OKs THIS brief and THIS spec). The approval line is an own line of the document (never inside a
quote, a table or a copied source) and carries the digest that `--digest` prints; an edit after the OK
makes the approval stale. Checked for check_brief.py (brief) and check_matrix.py (spec rows)."""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(WF))
CB = os.path.join(HERE, "scripts", "check_brief.py")
CM = os.path.join(WF, "deliver-task", "scripts", "check_matrix.py")
WALK = os.path.join(ROOT, "profiles", "example", "walkthrough", "requirements.md")
SPEC = os.path.join(ROOT, "profiles", "example", "walkthrough", "spec.md")
TMP = tempfile.mkdtemp(prefix="approval-")
FIELDS = ["Objective", "Why", "Today", "Expected", "Scope", "Out of scope", "Consumers", "Contract and data",
          "Proof", "Rollout and rollback"]
fails = []


def run(script, *args):
    r = subprocess.run([sys.executable, "-I", script, *args], capture_output=True, text=True, cwd=TMP)
    return r.returncode, r.stdout + r.stderr


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({detail.strip()[:500]})"))
    if not ok:
        fails.append(name)


def write(name, text):
    p = os.path.join(TMP, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


def brief(expected, tail):
    rows = "\n".join(f"| {f} | {expected if f == 'Expected' else 'a value'} | [src 1] |" for f in FIELDS)
    return f"# TRK-1: t\n\n## Brief\n\n| Field | Value | Source |\n|---|---|---|\n{rows}\n\n{tail}\n"


# brief: approval inside a quoted source does not count
p = write("quoted.md", brief("show 3 invites", "## Sources\n\n> example: Brief approved by owner at: 01/02 10:00"))
code, out = run(CB, p, "--stage", "approved")
check("brief: an approval inside a quote is not an approval", code == 1, out)
# brief: approval bound to the digest; an edit after the OK is stale
p = write("b.md", brief("show 3 invites", ""))
code, out = run(CB, p, "--digest")
m = re.search(r"sha256:[0-9a-f]{12}", out)
check("brief: --digest prints sha256:<12 hex>", code == 0 and m, out)
dig = m.group(0) if m else "sha256:000000000000"
p = write("b.md", brief("show 3 invites", f"Brief approved by owner at: 01/02 10:00 {dig}"))
code, out = run(CB, p, "--stage", "approved")
check("brief: approval with the current digest passes", code == 0, out)
p = write("b.md", brief("show 8 invites", f"Brief approved by owner at: 01/02 10:00 {dig}"))
code, out = run(CB, p, "--stage", "approved")
check("brief: an edit after the approval makes it stale", code == 1 and "stale" in out, out)
p = write("b.md", brief("show 3 invites", "Brief approved by owner at: 01/02 10:00"))
code, out = run(CB, p, "--stage", "approved")
check("brief: an approval without digest is refused", code == 1, out)
p = write("b.md", brief("show 3 invites", f"```text\nBrief approved by owner at: 01/02 10:00 {dig}\n```"))
code, out = run(CB, p, "--stage", "approved")
check("brief: an approval inside a code block is not an approval", code == 1 and "missing" in out, out)
p = write("b.md", brief("show 3 invites", f"A paragraph.\n\n    Brief approved by owner at: 01/02 10:00 {dig}"))
code, out = run(CB, p, "--stage", "approved")
check("brief: an approval in an indented code block (4 spaces) is not an approval", code == 1 and "missing" in out, out)
p = write("b.md", brief("show 3 invites", f"Brief approved by owner at: 01/02 10:00 {dig}\n"
                        "Brief approved by owner at: 02/02 10:00 sha256:000000000000"))
code, out = run(CB, p, "--stage", "approved")
check("brief: two approval lines are refused", code == 1 and "times" in out, out)

# matrix: same rules for the spec approval line
text = open(WALK, encoding="utf-8").read()
text = re.sub(r"^Spec approved by owner at:.*$", "", text, flags=re.M)
p = write("m.md", text + "\n> quoted source: Spec approved by owner at: 01/02 10:00\n")
code, out = run(CM, p, "--stage", "code", "--spec", SPEC)
check("matrix: an approval inside a quote is not an approval", code == 1, out)
code, out = run(CM, p, "--digest", "--spec", SPEC)
m = re.search(r"sha256:[0-9a-f]{12}", out)
check("matrix: --digest prints sha256:<12 hex>", code == 0 and m, out)
dig = m.group(0) if m else "sha256:000000000000"
p = write("m.md", text + f"\nSpec approved by owner at: 01/02 10:00 {dig}\n")
code, out = run(CM, p, "--stage", "code", "--spec", SPEC)
check("matrix: approval with the current digest passes", code == 0, out)
p = write("m.md", text.replace("returns 201 with the order", "returns 200 with the order", 1)
          + f"\nSpec approved by owner at: 01/02 10:00 {dig}\n")
code, out = run(CM, p, "--stage", "code", "--spec", SPEC)
check("matrix: a requirement edited after the approval makes it stale", code == 1 and "stale" in out, out)
p = write("m.md", text.replace("| proven in dev |", "| done |", 1) + f"\nSpec approved by owner at: 01/02 10:00 {dig}\n")
code, out = run(CM, p, "--stage", "code", "--spec", SPEC)
check("matrix: Evidence and State move after the approval without making it stale", code == 0, out)
sys.exit(1 if fails else 0)
