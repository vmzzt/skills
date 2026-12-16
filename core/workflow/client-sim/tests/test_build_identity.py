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
r = run("check_packet.py", packet("dir", "dir"))
check("check_packet: build.txt as a directory is refused", r.returncode == 1, r.stdout)
r = run("check_packet.py", packet("empty", "\n"))
check("check_packet: empty build.txt is refused", r.returncode == 1, r.stdout)
r = run("check_packet.py", packet("noid", "target: https://staging.example.com\n"))
check("check_packet: build.txt without build id is refused", r.returncode == 1 and "build_id" in r.stdout, r.stdout)
r = run("check_packet.py", packet("good", GOOD))
check("check_packet: build.txt with target, build id, version and probe passes", r.returncode == 0, r.stdout)

jp = os.path.join(TMP, "good", "journeys", "j.json")
bt = os.path.join(TMP, "good", "build.txt")
other = os.path.join(TMP, "other-build.txt")
with open(other, "w") as f:
    f.write(GOOD.replace("echo app 2.0.0", "echo app 1.0.0"))
r = run("run_journey.py", jp, "--out", os.path.join(TMP, "ev1"), "--build", other)
check("run_journey --build: a running 1.0.0 when build.txt says 2.0.0 fails before any step",
      r.returncode == 1 and "BUILD MISMATCH" in r.stdout, r.stdout + r.stderr)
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
sys.exit(1 if fails else 0)
