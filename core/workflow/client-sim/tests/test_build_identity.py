#!/usr/bin/env python3
"""client-sim G6 binds every pass to the build that ships (client-sim Step 1: build.txt holds where the
build is and its build id; Step 2: use only that build; Go: all journeys pass on the same build id).
check_packet.py fails closed on a build.txt that does not name a target, a build id and a way to read
the running version; run_journey.py --build reads that version before any step, refuses another
build and writes the identity into report.json."""
import json
import os
import subprocess
import sys
import tempfile

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
TMP = tempfile.mkdtemp(prefix="client-sim-")
fails = []


def run(script, *args):
    return subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, script), *args], capture_output=True, text=True)


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({detail.strip()[:400]})"))
    if not ok:
        fails.append(name)


def packet(name, build):
    root = os.path.join(TMP, name)
    os.makedirs(os.path.join(root, "journeys"))
    with open(os.path.join(root, "journeys", "j.json"), "w") as f:
        json.dump({"name": "j", "steps": [{"do": "run", "cmd": ["true"]}]}, f)
    if isinstance(build, str):
        with open(os.path.join(root, "build.txt"), "w") as f:
            f.write(build)
    elif build == "dir":
        os.makedirs(os.path.join(root, "build.txt"))
    return root


GOOD = ("target: lab-vm-1\nbuild_id: 2.0.0+abcdef1.0123456789ab\nversion: 2.0.0\n"
        "probe_cmd: echo app 2.0.0\n")
BID = "2.0.0+abcdef1.0123456789ab"
GOOD_ID = GOOD.replace("echo app 2.0.0", "echo app " + BID)   # the probe states the build id
RECEIPT = os.path.join(TMP, "receipt.json")
with open(RECEIPT, "w") as f:
    json.dump({"build_id": BID, "version": "2.0.0", "commit": "abcdef1", "sha256": "0123456789ab" + "0" * 52}, f)


def check_packet(root, receipt=RECEIPT):
    return run("check_packet.py", root, "--receipt", receipt)
r = check_packet(packet("dir", "dir"))
check("check_packet: build.txt as a directory is refused", r.returncode == 1, r.stdout)
r = check_packet(packet("empty", "\n"))
check("check_packet: empty build.txt is refused", r.returncode == 1, r.stdout)
r = check_packet(packet("noid", "target: https://staging.example.com\n"))
check("check_packet: build.txt without build id is refused", r.returncode == 1 and "build_id" in r.stdout, r.stdout)
r = check_packet(packet("good", GOOD))
check("check_packet: build.txt with target, build id, version and probe passes", r.returncode == 0, r.stdout)

jp = os.path.join(TMP, "good", "journeys", "j.json")
bt = os.path.join(TMP, "good", "build.txt")
other = os.path.join(TMP, "other-build.txt")
with open(other, "w") as f:
    f.write(GOOD.replace("echo app 2.0.0", "echo app 1.0.0"))
r = run("run_journey.py", jp, "--out", os.path.join(TMP, "ev1"), "--build", other)
check("run_journey --build: a running 1.0.0 when build.txt says 2.0.0 fails before any step",
      r.returncode == 1 and "BUILD MISMATCH" in r.stdout, r.stdout + r.stderr)
with open(bt, "w") as f:
    f.write(GOOD_ID)
r = run("run_journey.py", jp, "--out", os.path.join(TMP, "ev2"), "--build", bt)
rep = json.load(open(os.path.join(TMP, "ev2", "report.json"))) if r.returncode == 0 else {}
check("run_journey --build: report names the build id, target and observed version",
      rep.get("build", {}).get("build_id") == "2.0.0+abcdef1.0123456789ab"
      and rep["build"].get("target") == "lab-vm-1" and "2.0.0" in rep["build"].get("observed", ""),
      r.stdout + r.stderr + json.dumps(rep))
noprobe = os.path.join(TMP, "noprobe.txt")
with open(noprobe, "w") as f:
    f.write("target: lab\nbuild_id: x\nversion: 2.0.0\n")
r = run("run_journey.py", jp, "--out", os.path.join(TMP, "ev3"), "--build", noprobe)
check("run_journey --build without a probe exits 2", r.returncode == 2, r.stdout + r.stderr)
r = run("run_journey.py", jp, "--out", os.path.join(TMP, "ev4"))
rep = json.load(open(os.path.join(TMP, "ev4", "report.json"))) if os.path.exists(os.path.join(TMP, "ev4", "report.json")) else {}
check("run_journey without --build says the pass is not valid for G6",
      r.returncode == 0 and "not valid for G6" in r.stdout and rep.get("build") == "not identified", r.stdout)

# build.txt names one target and one probe, with a build id of the receipt of that version
for name, text, why in (
        ("both", GOOD + "probe_url: https://lab.example.com/version\n", "both probe_cmd and probe_url"),
        ("dup", GOOD + "version: 1.0.0\n", "twice"),
        ("unknown", GOOD + "probe_cmdd: echo 2.0.0\n", "unknown key"),
        ("foreignid", GOOD.replace("build_id: 2.0.0+", "build_id: 1.9.0+"), "build_id"),
        ("freeid", GOOD.replace("2.0.0+abcdef1.0123456789ab", "latest"), "build_id"),
        ("spacetarget", GOOD.replace("target: lab-vm-1", "target: the lab machine"), "target")):
    r = check_packet(packet(name, text))
    check(f"check_packet refuses build.txt with {name}", r.returncode == 1 and why in r.stdout, r.stdout)


def journey_run(build_text, steps=None, name="x", extra=None):
    root = os.path.join(TMP, "rj-" + name)
    os.makedirs(root, exist_ok=True)
    for rel, body in (extra or {}).items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(body)
        os.chmod(path, 0o755)
    jp = os.path.join(root, "j.json")
    with open(jp, "w") as f:
        json.dump({"name": "j", "steps": steps or [{"do": "run", "cmd": ["true"]}]}, f)
    bp = os.path.join(root, "build.txt")
    with open(bp, "w") as f:
        f.write(build_text.replace("@ROOT@", root))
    return run("run_journey.py", jp, "--out", os.path.join(root, "ev"), "--build", bp), root


# a probe that fails identifies nothing, even when its message names the expected version
r, _ = journey_run(GOOD.replace("echo app 2.0.0", "sh -c 'echo cannot reach 2.0.0 >&2; exit 3'"), name="n04")
check("run_journey: a probe that exits 3 naming 2.0.0 is BUILD MISMATCH, no step runs",
      r.returncode == 1 and "BUILD MISMATCH" in r.stdout and "RESULT pass" not in r.stdout, r.stdout + r.stderr)
# the version comes from one canonical field
r, _ = journey_run(GOOD.replace("echo app 2.0.0", "printf 'installed: 1.0.0\\nlatest: 2.0.0\\n'"), name="diag")
check("run_journey: a diagnostic naming 2.0.0 next to the installed 1.0.0 is BUILD MISMATCH",
      r.returncode == 1 and "BUILD MISMATCH" in r.stdout, r.stdout + r.stderr)
# the probe never runs a file the packet brings (the work under test controls the packet)
r, root = journey_run(GOOD.replace("echo app 2.0.0", "./probe.sh"), name="n15",
                      extra={"probe.sh": "#!/bin/sh\ntouch \"$(dirname \"$0\")/ran\"\necho app 2.0.0\n"})
check("run_journey: a probe_cmd that is a file of the packet is refused before it runs",
      r.returncode == 2 and not os.path.exists(os.path.join(root, "ran")), r.stdout + r.stderr)
r, root = journey_run(GOOD.replace("echo app 2.0.0", "@ROOT@/probe.sh"), name="n15abs",
                      extra={"probe.sh": "#!/bin/sh\ntouch \"$(dirname \"$0\")/ran\"\necho app 2.0.0\n"})
check("run_journey: an absolute probe_cmd inside the packet is refused before it runs",
      r.returncode == 2 and not os.path.exists(os.path.join(root, "ran")), r.stdout + r.stderr)
# with an installed folder as target, the probe and the journey run the same install
inst = os.path.join(TMP, "install-2")
os.makedirs(os.path.join(inst, "bin"))
with open(os.path.join(inst, "bin", "app"), "w") as f:
    f.write("#!/bin/sh\necho app 2.0.0+abcdef1.0123456789ab\n")
os.chmod(os.path.join(inst, "bin", "app"), 0o755)
TB = (f"target: {inst}\nbuild_id: 2.0.0+abcdef1.0123456789ab\nversion: 2.0.0\nprobe_cmd: {inst}/bin/app --version\n")
r, _ = journey_run(TB, steps=[{"do": "run", "cmd": ["sh", "-c", "echo app 1.0.0"]}], name="a04")
check("run_journey: a step that runs a program outside the target folder fails before any step",
      r.returncode == 2 and "outside the target" in (r.stdout + r.stderr), r.stdout + r.stderr)
r, _ = journey_run(TB, steps=[{"do": "run", "cmd": [f"{inst}/bin/app"], "stdout_contains": "2.0.0"}], name="a04ok")
check("run_journey: probe and steps on the same installed folder pass", r.returncode == 0, r.stdout + r.stderr)
# the build read before the steps is read again after them; a swap during the run fails
state = os.path.join(TMP, "swap-state")
swap = os.path.join(inst, "bin", "swap")
with open(swap, "w") as f:
    f.write(f"#!/bin/sh\nif [ -e {state} ]; then echo app 1.0.0; else touch {state}; echo app {BID}; fi\n")
os.chmod(swap, 0o755)
r, _ = journey_run(TB.replace("bin/app --version", "bin/swap"), steps=[{"do": "run", "cmd": [f"{inst}/bin/app"]}],
                   name="swap")
check("run_journey: a build that changes during the run fails (BUILD CHANGED)",
      r.returncode == 1 and "BUILD CHANGED" in r.stdout, r.stdout + r.stderr)
r, _ = journey_run(GOOD.replace("probe_cmd: echo app 2.0.0", "probe_url: https://other.example.com/version")
                   .replace("target: lab-vm-1", "target: https://lab.example.com"), name="origin")
check("run_journey: a probe_url on another origin than the target is refused", r.returncode == 2
      and "origin" in (r.stdout + r.stderr), r.stdout + r.stderr)
# two builds of one version: the version alone never identifies the build under test
r, _ = journey_run(GOOD, name="sameversion")
check("run_journey: a probe that states only the shared version is BUILD NOT IDENTIFIED, no step runs",
      r.returncode == 1 and "BUILD NOT IDENTIFIED" in r.stdout and "RESULT pass" not in r.stdout, r.stdout + r.stderr)
import hashlib
inst3 = os.path.join(TMP, "install-3")
os.makedirs(os.path.join(inst3, "bin"))
with open(os.path.join(inst3, "bin", "app"), "w") as f:
    f.write("#!/bin/sh\necho app 2.0.0\n")
os.chmod(os.path.join(inst3, "bin", "app"), 0o755)
digest = hashlib.sha256(open(os.path.join(inst3, "bin", "app"), "rb").read()).hexdigest()
T3 = (f"target: {inst3}\nbuild_id: {BID}\nversion: 2.0.0\nprobe_cmd: {inst3}/bin/app --version\n"
      f"artifact: {inst3}/bin/app\nsha256: {digest}\n")
r, _ = journey_run(T3, steps=[{"do": "run", "cmd": [f"{inst3}/bin/app"]}], name="digestok")
check("run_journey: the artifact on the target with the receipt hash identifies the build", r.returncode == 0,
      r.stdout + r.stderr)
r, _ = journey_run(T3.replace(digest, "f" * 64), steps=[{"do": "run", "cmd": [f"{inst3}/bin/app"]}], name="digestbad")
check("run_journey: the artifact of build B with the hash of build A is BUILD NOT IDENTIFIED",
      r.returncode == 1 and "BUILD NOT IDENTIFIED" in r.stdout, r.stdout + r.stderr)

# a packet is clean only for a target that exists and the build of the receipt
r = check_packet(packet("ghost", GOOD.replace("target: lab-vm-1", "target: /nonexistent/install-dir-x")))
check("check_packet refuses an absolute target that does not exist", r.returncode == 1 and "does not exist" in r.stdout,
      r.stdout)
r = check_packet(packet("noreceipt", GOOD.replace(BID, "2.0.0+1234567.abcdefabcdef")))
check("check_packet refuses a well formed build id that is not the receipt's", r.returncode == 1
      and "not the build id of the receipt" in r.stdout, r.stdout)
r = run("check_packet.py", packet("noreceiptarg", GOOD))
check("check_packet without --receipt is a usage error", r.returncode == 2, r.stdout + r.stderr)

# with a payload in the receipt, the file the target runs is a payload file, never the package itself
PAYR = os.path.join(TMP, "receipt-payload.json")
rec = json.load(open(RECEIPT))
with open(PAYR, "w") as f:
    json.dump(dict(rec, payload={"app": digest}), f)
pk = GOOD.replace("target: lab-vm-1", f"target: {inst3}")
r = check_packet(packet("payhash", pk + f"artifact: {inst3}/bin/app\nsha256: {digest}\n"), PAYR)
check("control: check_packet takes the hash of a payload file", r.returncode == 0, r.stdout)
r = check_packet(packet("pkghash", pk + f"artifact: {inst3}/app.zip\nsha256: {rec['sha256']}\n"), PAYR)
check("check_packet refuses the package hash when the receipt has a payload", r.returncode == 1
      and "payload" in r.stdout, r.stdout)

# the command of Step 3, as written, runs from the sandbox folder (the parent of packet/)
import re
import shlex
SKILL = open(os.path.join(os.path.dirname(SCRIPTS), "SKILL.md"), encoding="utf-8").read()
cmds = [c for c in SKILL.split("`") if "run_journey.py\" " in c and "--build" in c]
check("Step 3 gives one journey command", len(cmds) == 1, str(cmds))
sandbox = os.path.join(TMP, "sandbox")
os.makedirs(os.path.join(sandbox, "packet", "journeys"))
with open(os.path.join(sandbox, "packet", "build.txt"), "w") as f:
    f.write(TB)
with open(os.path.join(sandbox, "packet", "journeys", "j1.json"), "w") as f:
    json.dump({"name": "j", "steps": [{"do": "run", "cmd": [f"{inst}/bin/app"]}]}, f)
line = cmds[0].replace("<build id>", "b1").replace("<j>", "j1").split("run_journey.py\" ", 1)[1]
r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "run_journey.py"), *shlex.split(line)],
                   capture_output=True, text=True, cwd=sandbox)
check("the journey command of Step 3 runs as written from the sandbox", r.returncode == 0, r.stdout + r.stderr)
check("the evidence lands beside the packet, never inside it", os.listdir(os.path.join(sandbox, "packet"))
      and sorted(os.listdir(sandbox)) == ["evidence", "packet"], str(os.listdir(sandbox)))

# a page that polls never reaches network idle: goto is judged by the load and its `expect`, not by silence.
# A stand-in Playwright whose networkidle always times out, as the real one does on such a page.
stub = os.path.join(TMP, "stub", "playwright")
os.makedirs(stub)
open(os.path.join(stub, "__init__.py"), "w").close()
with open(os.path.join(stub, "sync_api.py"), "w") as f:
    f.write("""
class TimeoutError(Exception): pass
class Any:
    def __getattr__(self, n): return Any()
    def __call__(self, *a, **k): return Any()
class Page(Any):
    def goto(self, url):
        if "down" in url: raise TimeoutError("page did not load")
    def wait_for_load_state(self, state="load", timeout=30000):
        if state == "networkidle": raise TimeoutError(f"Timeout {timeout}ms exceeded.")
class Browser(Any):
    def new_page(self): return Page()
class Chromium(Any):
    def launch(self, **k): return Browser()
class PW(Any):
    chromium = Chromium()
class sync_playwright:
    def start(self): return PW()
def expect(x): return Any()
""")
for name, url, want in (("polls", "https://lab.example.com/", 0), ("down", "https://lab.example.com/down", 1)):
    jp = os.path.join(TMP, f"web-{name}.json")
    with open(jp, "w") as f:
        json.dump({"name": name, "steps": [{"do": "goto", "url": url, "expect": "Sign in"}]}, f)
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "run_journey.py"), jp, "--out", os.path.join(TMP, "web-" + name)],
                       capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=os.path.dirname(stub)))
    check(f"goto on a page that {name}: exit {want}", r.returncode == want, r.stdout + r.stderr)

sys.exit(1 if fails else 0)
