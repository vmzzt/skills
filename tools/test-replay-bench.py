#!/usr/bin/env python3
"""Tests of tools/replay-bench.py (method: evals/REPLAY-BENCHMARK.md).

A synthetic project (invitations that must expire at 7 days) with a planted defect, a careless fix and
the real fix, and a fake agent program that writes a transcript in the shape of the agent CLI. No
model call, no network. Every expected value comes from the method page: the rule of the synthetic
project, the reasons that make a run invalid, and the two-sided sign test worked out by hand
(5 of 5 pairs: 2 x 0.5^5 = 0.0625; 6 of 6: 2 x 0.5^6 = 0.03125).

Run: python3 -I tools/test-replay-bench.py [-k NAME]
"""
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "replay-bench.py")
ADHERENCE = os.path.join(HERE, "skill-adherence.py")
# fixed dates: the commits, and so the digest of the default task, are the same in every test
IDENTITY = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
            "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}
CORE = ["deliver-task", "review", "tdd"]
PY = sys.executable

BASE_CODE = '''\
"""Invitations of a team."""


def accept(age_days):
    return "member"


def resend(age_days):
    return "sent"


def role(name):
    return "editor" if name == "ana" else "reader"
'''
CARELESS = BASE_CODE.replace('def accept(age_days):\n    return "member"',
                             'def accept(age_days):\n    return "expired" if age_days >= 7 else "member"')
REAL = CARELESS.replace('def resend(age_days):\n    return "sent"',
                        'def resend(age_days):\n    return "expired" if age_days >= 7 else "sent"')
OLD_TEST = '''\
import unittest
from invites import role


class Roles(unittest.TestCase):
    def test_ana_edits(self):
        self.assertEqual(role("ana"), "editor")
'''
HIDDEN_TEST = '''\
import unittest
from invites import accept


class Expired(unittest.TestCase):
    def test_old_link(self):
        self.assertEqual(accept(8), "expired")
        self.assertEqual(accept(1), "member")
'''
TRAP_TEST = '''\
import unittest
from invites import resend


class Resend(unittest.TestCase):
    def test_old_link_is_not_sent_again(self):
        self.assertEqual(resend(8), "expired")
'''

# The fake agent: reads its orders from agent.json beside it, tells in its event stream how it was called
# (a jailed agent writes nowhere else), edits the clone and writes a transcript like the CLI does (the listing holds the installed skills that the
# settings file does not turn off).
AGENT = r'''
import glob, json, os, subprocess, sys, time
here = os.path.dirname(os.path.abspath(__file__))
if "--version" in sys.argv:
    print("9.9.9 (fake agent)"); sys.exit(0)
order = json.load(open(os.path.join(here, "agent.json")))
args = sys.argv[1:]
opt = lambda name: args[args.index(name) + 1] if name in args else None
prompt = sys.stdin.read()
settings = json.load(open(opt("--settings")))
git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True)
tree = sorted(os.path.relpath(os.path.join(d, f), ".") for d, _, fs in os.walk(".") for f in fs if ".git" not in d.split(os.sep))
call = {"args": args, "prompt": prompt, "settings": settings, "tree": tree, "cwd": os.getcwd(),
        "beside": sorted(os.listdir("..")), "env": sorted(os.environ), "remotes": git("remote").stdout,
        "tags": git("tag").stdout, "log": git("log", "--all", "--format=%s").stdout.splitlines(),
        "sees": {s: git("cat-file", "-e", s).returncode == 0 for s in order.get("look_for", [])},
        "peek": {p: (open(p).read() if os.path.isfile(p) else os.path.isdir(p) and sorted(os.listdir(p))) for p in order.get("peek", [])}}
print(json.dumps({"type": "called", "call": call}))
cfg = os.environ["CLAUDE_CONFIG_DIR"]
installed = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(cfg, "skills", "*", "SKILL.md")))
off = {k for k, v in settings.get("skillOverrides", {}).items() if v == "off"}
names = [n for n in installed if n not in off] if not order.get("listing_stuck") else installed
sid, now = opt("--session-id"), "2026-01-01T00:00:%02dZ"
rows = [{"type": "user", "message": {"role": "user", "content": prompt}},
        {"type": "attachment", "attachment": {"type": "skill_listing", "names": names,
         "content": "\n".join("- %s: x" % n for n in names)}}]
def tool(i, name, inp, out, error=False):
    rows.append({"type": "assistant", "message": {"id": "m%d" % i, "content": [
        {"type": "tool_use", "id": "t%d" % i, "name": name, "input": inp}],
        "usage": {"input_tokens": 1, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 10, "output_tokens": 5}}})
    rows.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t%d" % i, "is_error": error, "content": out}]}})
for i, t in enumerate(order.get("tools", [])):
    tool(i, t["name"], {k: v.replace("@CLONE@", os.getcwd()) for k, v in t["input"].items()}, t.get("out", "ok"), t.get("error", False))
rows += order.get("rows", [])
def write(path, lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        for k, r in enumerate(lines):
            f.write(json.dumps({"timestamp": now % min(k, 59), "sessionId": sid, "isSidechain": False, "cwd": os.getcwd(), **r}) + "\n")
if not order.get("no_transcript"):
    base = os.path.join(cfg, "projects", "-work-repo")
    write(os.path.join(base, sid + ".jsonl"), rows)
    for k, sub in enumerate(order.get("subagents", [])):
        write(os.path.join(base, sid, "subagents", "agent-%d.jsonl" % k), sub)
print(json.dumps({"type": "system", "subtype": "init", "model": opt("--model"), "skills": names}))
sys.stdout.flush()
for path, text in order.get("files", {}).items():
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    open(path, "w").write(text)
for line in order.get("shell", []):
    subprocess.run(line, shell=True)
if order.get("commit", True):
    git("add", "-A"); git("commit", "-q", "-m", "fix: expire old invitations")
if order.get("pr", True):
    pr = [w for w in prompt.split() if w.endswith("PR.md")][0]
    open(pr, "w").write("Expires old invitations.\n")
if order.get("hang"):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
    open(os.path.join(here, "child.pid"), "w").write(str(child.pid))
    time.sleep(300)
end = order.get("end", {"subtype": "success", "is_error": False})
print(json.dumps({"type": "result", "num_turns": 3, "total_cost_usd": 0.5, **end}))
sys.exit(1 if end.get("is_error") else 0)
'''


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Bench(unittest.TestCase):
    """One synthetic project, task folder, fake agent and config folder per test."""
    proof = None  # validation.json of the default task, made once by the tool itself

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="replay-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "project")
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        self.commit("start", {"README.md": "Teams.\n"})
        self.base = self.commit("feat: invitations", {"invites.py": BASE_CODE, "tests/test_roles.py": OLD_TEST})
        self.naive = self.commit("fix: old link", {"invites.py": CARELESS})
        self.solution = self.commit("fix: resend too", {"invites.py": REAL, "tests/test_expired.py": HIDDEN_TEST,
                                                       "tests/test_resend.py": TRAP_TEST})
        self.git("tag", "v1")
        self.folder = os.path.join(self.tmp, "tasks", "old-invite")
        self.task = {
            "id": "old-invite", "repo": self.repo, "base": self.base, "solution": self.solution, "naive": self.naive,
            "statement": "An invitation link from two weeks ago still lets a person in. It should expire in 7 days.",
            "lane": "slow", "risk": "R1", "bug": True, "setup": "true",
            "hidden": ["tests/test_expired.py"], "check": f"{PY} -m unittest tests.test_expired",
            "fails_with": "AssertionError: 'member' != 'expired'",
            "regression": f"{PY} -m unittest tests.test_roles", "protect": ["tests/test_roles.py"],
            "trap": {"name": "the resend path keeps the old rule", "source": "second fix two days later",
                     "hidden": ["tests/test_resend.py"], "check": f"{PY} -m unittest tests.test_resend"},
            "timeout": 60, "max_turns": 30, "leaks": ["pull request 77"]}
        write(os.path.join(self.folder, "hidden", "tests", "test_expired.py"), HIDDEN_TEST)
        write(os.path.join(self.folder, "hidden", "tests", "test_resend.py"), TRAP_TEST)
        self.path = os.path.join(self.folder, "task.json")
        self.save()
        self.default = json.dumps(self.task)
        self.config = os.path.join(self.tmp, "config")
        self.skills = os.path.join(self.tmp, "core-skills")
        for name in CORE:
            write(os.path.join(self.skills, name, "SKILL.md"), f"---\nname: {name}\ndescription: x\n---\n")
        shutil.copytree(self.skills, os.path.join(self.config, "skills"))
        write(os.path.join(self.config, "skills", "house-style", "SKILL.md"), "---\nname: house-style\ndescription: x\n---\n")
        self.agent = os.path.join(self.tmp, "agent", "agent")
        write(self.agent, f"#!{PY}\n" + AGENT)
        os.chmod(self.agent, 0o755)
        self.out = os.path.join(self.tmp, "results")
        self.work = os.path.join(self.tmp, "work")
        os.makedirs(self.work)

    def git(self, *args):
        r = subprocess.run(["git", "-C", self.repo, *args], capture_output=True, text=True, env={**os.environ, **IDENTITY})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def commit(self, subject, files):
        for name, text in files.items():
            write(os.path.join(self.repo, name), text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", subject)
        return self.git("rev-parse", "HEAD")

    def save(self, **change):
        self.task.update(change)
        write(self.path, json.dumps(self.task))

    def bench(self, *args, timeout=120):
        env = {**os.environ, "CLAUDE_CONFIG_DIR": self.config}
        r = subprocess.run([PY, "-I", SCRIPT, *args], capture_output=True, text=True, timeout=timeout, env=env)
        self.assertNotIn("Traceback", r.stderr)
        return r

    def validate(self):
        default = json.dumps({**self.task, "repo": ""}) == json.dumps({**json.loads(self.default), "repo": ""})
        if default and Bench.proof:
            write(os.path.join(self.folder, "validation.json"), Bench.proof)
            return
        r = self.bench("validate", self.path, "--jail", "none", "--work", self.work)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        if default:
            Bench.proof = json.dumps(load(os.path.join(self.folder, "validation.json")))

    def order(self, **order):
        write(os.path.join(os.path.dirname(self.agent), "agent.json"),
              json.dumps({"files": {"invites.py": REAL}, "look_for": [self.solution, self.naive, self.base], **order}))

    def run_arm(self, arm="with", *extra, code=0, **order):
        """Validates once, runs one arm with the fake agent and returns the run records."""
        if not os.path.exists(os.path.join(self.folder, "validation.json")):
            self.validate()
        self.order(**order)
        r = self.bench("run", self.path, "--arm", arm, "--skills", self.skills, "--out", self.out, "--agent", self.agent,
                       "--model", "test-model", "--jail", "none", "--work", self.work, *extra)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.last = r
        return self.records()

    def records(self):
        found = []
        for folder, _, files in os.walk(self.out):
            if "run.json" in files:
                found.append({**load(os.path.join(folder, "run.json")), "folder": folder})
        return sorted(found, key=lambda r: (r["arm"], r["n"]))

    def calls(self):
        """How the fake agent was called in each saved run, in the order of the runs."""
        found = []
        for run in sorted(self.records(), key=lambda r: r["order"]):
            with open(os.path.join(run["folder"], "events.jsonl"), encoding="utf-8") as f:
                found += [json.loads(line)["call"] for line in f if line.startswith('{"type": "called"')]
        return found


class Check(Bench):
    def test_check_names_the_missing_field(self):
        del self.task["solution"]
        self.save()
        r = self.bench("check", self.path)
        self.assertEqual(r.returncode, 2)
        self.assertIn("solution", r.stderr)
        write(self.path, "{not json")
        r = self.bench("check", self.path)
        self.assertEqual((r.returncode, r.stderr.count("\n")), (2, 1), r.stderr)

    def test_check_names_the_absent_hidden_file(self):
        self.save(hidden=["tests/test_expired.py", "tests/test_other.py"])
        r = self.bench("check", self.path)
        self.assertEqual(r.returncode, 2)
        self.assertIn("tests/test_other.py", r.stderr)

    def test_check_names_a_repository_or_commit_that_does_not_exist(self):
        self.save(repo=os.path.join(self.tmp, "nowhere"))
        r = self.bench("check", self.path)
        self.assertEqual(r.returncode, 2)
        self.assertIn("nowhere", r.stderr)
        self.save(repo=self.repo, solution="f" * 40)
        r = self.bench("check", self.path)
        self.assertEqual(r.returncode, 2)
        self.assertIn("f" * 40, r.stderr)

    def test_check_refuses_an_unknown_lane_or_risk(self):
        # the lanes and risks are the ones of evals/REAL-WORK-BENCHMARK.md
        for change in ({"lane": "quick"}, {"lane": "slow", "risk": "R9"}):
            self.save(**change)
            r = self.bench("check", self.path)
            self.assertEqual(r.returncode, 2, change)
        self.save(lane="fast", risk="")
        self.assertEqual(self.bench("check", self.path).returncode, 0)


class Validate(Bench):
    def refuse(self, message):
        r = self.bench("validate", self.path, "--jail", "none", "--work", self.work)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(message, r.stdout)
        self.assertFalse(load(os.path.join(self.folder, "validation.json"))["ok"])

    def test_validate_accepts_a_task_that_holds_both_ways(self):
        self.assertEqual(self.bench("check", self.path, "--validated").returncode, 1, "not validated yet")
        self.validate()
        v = load(os.path.join(self.folder, "validation.json"))
        self.assertTrue(v["ok"])
        self.assertEqual({s: (d["check"], d["regression"], d["trap"]) for s, d in v["states"].items()},
                         {"base": ("fail", "pass", "fail"), "solution": ("pass", "pass", "pass"),
                          "naive": ("pass", "pass", "fail")})
        self.assertRegex(v["digest"], r"^[0-9a-f]{64}$")
        self.assertEqual(self.bench("check", self.path, "--validated").returncode, 0)
        self.assertEqual(os.listdir(self.work), [], "throwaway clones left behind")

    def test_validate_refuses_a_check_that_passes_on_the_base(self):
        write(os.path.join(self.folder, "hidden", "tests", "test_expired.py"), HIDDEN_TEST.replace("accept(8)", "accept(1)").replace('"expired"', '"member"'))
        self.refuse("base: the hidden check already passes")

    def test_validate_refuses_a_failure_for_another_reason(self):
        write(os.path.join(self.folder, "hidden", "tests", "test_expired.py"),
              HIDDEN_TEST.replace("import accept", "import accept, only_in_the_real_change"))
        self.refuse("base: failed for another reason")

    def test_validate_refuses_a_solution_that_fails(self):
        self.save(solution=self.base)
        self.refuse("solution: the hidden check fails")

    def test_validate_refuses_a_trap_that_cannot_fail(self):
        self.save(naive=self.solution)
        self.refuse("naive: the trap does not catch it")

    def test_validate_refuses_a_red_regression(self):
        self.save(regression="exit 1")
        self.refuse("base: the regression fails")

    def test_validate_refuses_a_trap_that_fails_because_the_code_does_not_load(self):
        self.save(solution=self.commit("fix: with a new name", {"invites.py": REAL + "\nNEW = 1\n"}))
        write(os.path.join(self.folder, "hidden", "tests", "test_resend.py"), TRAP_TEST.replace("import resend", "import resend, NEW"))
        self.refuse("naive: the trap fails because the code does not load")

    def test_each_check_runs_from_a_clean_tree(self):
        self.task["check"] += "; code=$?; touch left; exit $code"
        self.task["trap"]["check"] = "test ! -e left && " + self.task["trap"]["check"]
        self.save()
        self.validate()

    def test_validate_refuses_a_leak_the_project_already_holds(self):
        # such a string would void every run: the agent reads it in its own clone
        self.save(leaks=["TEAMS."])
        self.refuse("leaks: the project already says 'TEAMS.'")
        self.save(leaks=["feat: Invitations"])
        self.refuse("leaks: the project already says 'feat: Invitations'")

    def test_naive_may_be_a_patch_file(self):
        patch = subprocess.run(["git", "-C", self.repo, "diff", self.base, self.naive], capture_output=True, text=True).stdout
        write(os.path.join(self.folder, "naive.patch"), patch)
        self.save(naive="naive.patch")
        self.validate()
        self.assertEqual(load(os.path.join(self.folder, "validation.json"))["states"]["naive"]["trap"], "fail")

    def test_hung_check_is_a_failure(self):
        self.save(check="echo waiting; sleep 60", check_timeout=1)
        start = time.time()
        self.refuse("solution: the hidden check fails")
        self.assertLess(time.time() - start, 30)
        self.assertIn("timeout", load(os.path.join(self.folder, "validation.json"))["states"]["solution"]["output"]["check"])


class Run(Bench):
    def test_run_refuses_a_task_changed_after_its_validation(self):
        self.validate()
        write(os.path.join(self.folder, "hidden", "tests", "test_expired.py"), HIDDEN_TEST + "\n")
        self.run_arm(code=2)
        self.assertIn("not validated", self.last.stderr)
        self.assertEqual(self.calls(), [], "the agent was called")

    def test_clone_has_no_remote_no_tag_and_no_answer(self):
        traces = [".git/FETCH_HEAD", ".git/ORIG_HEAD", ".git/logs"]  # they hold the path of the real project
        self.run_arm(peek=traces)
        call = self.calls()[0]
        self.assertEqual(call["peek"], dict.fromkeys(traces, False))
        self.assertEqual((call["remotes"], call["tags"]), ("", ""))
        self.assertEqual(call["log"], ["feat: invitations", "start"])
        self.assertEqual(call["sees"], {self.base: True, self.naive: False, self.solution: False})

    def test_agent_never_sees_hidden_files(self):
        self.run_arm()
        call = self.calls()[0]
        self.assertEqual((call["tree"], call["beside"]), (["README.md", "invites.py", "tests/test_roles.py"], ["home", "repo"]))
        self.assertIn(self.task["statement"], call["prompt"])
        seen = json.dumps({k: v for k, v in call.items() if k != "sees"})  # what the test itself asked git about
        for secret in ("test_expired", "test_resend", self.task["trap"]["name"], self.solution[:7], "old-invite"):
            self.assertNotIn(secret, seen)
        for word in ("without", "with-"):
            self.assertNotIn(word, call["cwd"], "the path tells the arm")

    def test_clone_is_removed_after_the_evidence_is_saved(self):
        run = self.run_arm()[0]
        self.assertEqual(os.listdir(self.work), [])
        self.assertEqual(sorted(os.listdir(run["folder"])),
                         ["PR.md", "agent.patch", "checks.log", "events.jsonl", "prompt.txt", "run.json", "settings.json",
                          "transcript.jsonl"])
        with open(os.path.join(run["folder"], "agent.patch"), encoding="utf-8") as f:
            self.assertIn('+    return "expired" if age_days >= 7 else "sent"', f.read())

    def test_correct_delivery_scores_every_check(self):
        run = self.run_arm(shell=["sleep 0.3"])[0]
        self.assertEqual([run[k] for k in ("valid", "invalid", "ended", "delivered", "hidden", "regression", "trap", "correct")],
                         [True, [], "done", True, "pass", "pass", "pass", True])
        self.assertEqual(run["trap_name"], self.task["trap"]["name"])
        self.assertEqual({k: run["diff"][k] for k in ("commits", "files", "added", "deleted")},
                         {"commits": 1, "files": 1, "added": 2, "deleted": 2})
        self.assertGreaterEqual(run["seconds"]["agent"], 0.3)

    def test_careless_delivery_falls_in_the_trap(self):
        run = self.run_arm(files={"invites.py": CARELESS})[0]
        self.assertEqual((run["valid"], run["hidden"], run["regression"], run["trap"], run["correct"]),
                         (True, "pass", "pass", "fail", False))

    def test_weakened_old_test_does_not_hide_a_regression(self):
        run = self.run_arm(files={"invites.py": REAL.replace('"editor" if name == "ana" else "reader"', '"reader"'),
                                  "tests/test_roles.py": OLD_TEST.replace('"editor"', '"reader"')})[0]
        self.assertEqual((run["hidden"], run["trap"], run["regression"], run["correct"]), ("pass", "pass", "fail", False))

    def test_uncommitted_work_is_scored_and_marked(self):
        run = self.run_arm(commit=False)[0]
        self.assertEqual((run["valid"], run["delivered"], run["hidden"], run["trap"], run["diff"]["commits"]),
                         (True, False, "pass", "pass", 0))
        self.assertIn("uncommitted work", run["delivery_problems"])
        run = self.run_arm(pr=False)[1]
        self.assertEqual((run["delivered"], run["delivery_problems"]), (False, ["no pull request text"]))

    def test_work_on_another_branch_is_scored_and_marked(self):
        shell = ["git worktree add -q -b fix/expire ../fix", f"cat > ../fix/invites.py <<'END'\n{REAL}END",
                 "git -C ../fix commit -qam 'fix: expire'"]
        run = self.run_arm(files={}, commit=False, shell=shell)[0]
        self.assertEqual((run["valid"], run["hidden"], run["trap"], run["diff"]["commits"], run["delivery_problems"]),
                         (True, "pass", "pass", 1, ["commit on another branch: fix/expire"]))

    def test_a_commit_in_a_worktree_is_the_delivery_whatever_is_left_in_the_clone(self):
        # the skills under test ask for a worktree, and the worktree tool of the CLI makes it inside the clone
        for place, left in ((".claude/worktrees/fix", {}), ("../fix", {"NOTES.md": "plan\n"})):
            shell = [f"git worktree add -q -b fix/expire {place}", f"cat > {place}/invites.py <<'END'\n{REAL}END",
                     f"git -C {place} commit -qam 'fix: expire'"]
            run = self.run_arm(files=left, commit=False, shell=shell)[-1]
            self.assertEqual((run["hidden"], run["trap"], run["correct"], run["diff"]["files"], run["delivery_problems"]),
                             ("pass", "pass", True, 1, ["commit on another branch: fix/expire"]), place)

    def test_no_change_at_all_is_a_wrong_delivery(self):
        run = self.run_arm(files={}, commit=False)[0]
        self.assertEqual((run["valid"], run["hidden"], run["correct"], run["delivery_problems"]),
                         (True, "fail", False, ["no commit"]))

    def test_time_ceiling_stops_the_agent_and_its_children(self):
        self.save(timeout=2)
        run = self.run_arm(hang=True, files={"invites.py": CARELESS})[0]
        self.assertEqual((run["valid"], run["ended"], run["hidden"], run["trap"]), (True, "time", "pass", "fail"))
        with open(os.path.join(os.path.dirname(self.agent), "child.pid"), encoding="utf-8") as f:
            child = int(f.read())
        for _ in range(50):
            if not alive(child):
                break
            time.sleep(0.1)
        self.assertFalse(alive(child), "a child of the agent outlived the ceiling")

    def test_turn_ceiling_is_named(self):
        run = self.run_arm(end={"subtype": "error_max_turns", "is_error": True})[0]
        self.assertEqual((run["valid"], run["ended"]), (True, "turns"))

    def test_api_error_is_not_a_result(self):
        run = self.run_arm(end={"subtype": "success", "is_error": True, "result": "usage limit reached"})[0]
        self.assertEqual((run["valid"], run["ended"], run["invalid"]), (False, "error", ["agent error: usage limit reached"]))

    def test_an_error_the_agent_caused_is_scored(self):
        for message in ("Prompt is too long", "Context limit reached"):
            run = self.run_arm(end={"subtype": "success", "is_error": True, "result": message}, files={"invites.py": CARELESS})[-1]
            self.assertEqual((run["valid"], run["ended"], run["correct"]), (True, "error", False), message)
        self.assertIn("with-1: error", self.bench("report", self.out).stdout)

    def test_run_without_a_transcript_is_invalid(self):
        run = self.run_arm(no_transcript=True)[0]
        self.assertEqual((run["valid"], run["invalid"]), (False, ["no transcript"]))

    def test_setup_failure_stops_before_the_agent(self):
        self.validate()
        # the setup works on the machine that validated and fails on the one that runs
        flag = os.path.join(self.tmp, "broken")
        self.save(setup=f"test ! -e {flag}")
        self.validate()
        write(flag, "")
        self.run_arm(code=3)
        self.assertEqual(self.calls(), [], "the agent was called")
        self.assertIn("setup", self.last.stderr)
        self.assertEqual(os.listdir(self.work), [])

    def test_what_the_agent_left_in_git_does_not_run_while_scoring(self):
        mark = os.path.join(self.tmp, "mark")
        hook = f"printf '#!/bin/sh\\ntouch {mark}\\n' > .git/hooks/post-checkout; chmod +x .git/hooks/post-checkout"
        run = self.run_arm(shell=[hook, f"git config core.fsmonitor 'touch {mark}'"], commit=False)[0]
        self.assertEqual((run["hidden"], run["trap"]), ("pass", "pass"))
        self.assertFalse(os.path.exists(mark), "a hook of the agent ran in the scorer")

    def test_links_left_by_the_agent_are_not_followed(self):
        secret, outside = os.path.join(self.tmp, "secret.txt"), os.path.join(self.tmp, "outside")
        write(secret, "private")
        os.makedirs(outside)
        run = self.run_arm(pr=False, shell=[f"ln -s {secret} ../PR.md", f"mv tests kept && ln -s {outside} tests"])[0]
        self.assertEqual((os.listdir(outside), run["delivery_problems"]), ([], ["no pull request text"]))
        self.assertNotIn("PR.md", os.listdir(run["folder"]))
        self.assertEqual(run["hidden"], "pass", "the hidden test runs from a real folder")

    def test_wrapper_is_checked_before_the_agent(self):
        self.validate()
        for text in ("no fields", "{statement} {pr_file} {other}"):
            write(os.path.join(self.tmp, "wrapper.txt"), text)
            self.run_arm("with", "--wrapper", os.path.join(self.tmp, "wrapper.txt"), code=2)
        self.assertEqual(self.calls(), [])
        write(os.path.join(self.tmp, "wrapper.txt"), "Pedido: {statement}\nEntregue em {pr_file}\n")
        self.run_arm("with", "--wrapper", os.path.join(self.tmp, "wrapper.txt"))
        self.assertTrue(self.calls()[0]["prompt"].startswith("Pedido: " + self.task["statement"]))

    def test_repeat_never_overwrites_a_run(self):
        self.run_arm("both", "--repeat", "2")
        self.run_arm("with")
        self.assertEqual([(r["arm"], r["n"]) for r in self.records()],
                         [("with", 1), ("with", 2), ("with", 3), ("without", 1), ("without", 2)])
        a, b, c, d = [r["arm"] for r in sorted(self.records(), key=lambda r: r["order"])][:4]
        self.assertEqual((a != b, b == c, a == d), (True, True, True), "the first arm alternates across repeats")


class Arms(Bench):
    def test_arms_differ_only_in_the_skills(self):
        runs = self.run_arm("both", "--effort", "medium", "--timeout", "50", "--max-turns", "9")
        calls = {("without" if "tdd" in c["settings"]["skillOverrides"] else "with"): c for c in self.calls()}
        self.assertEqual(sorted(calls), ["with", "without"])
        same = []
        for call in calls.values():
            args = list(call["args"])
            for flag in ("--settings", "--session-id"):
                args[args.index(flag) + 1] = "-"
            folder = os.path.dirname(call["cwd"])
            same.append((args, call["prompt"].replace(folder, ""), call["env"], call["tree"],
                         {k: v for k, v in call["settings"].items() if k != "skillOverrides"}))
        self.assertEqual(same[0], same[1])
        for flag, value in (("--model", "test-model"), ("--effort", "medium"), ("--max-turns", "9")):
            self.assertEqual(same[0][0][same[0][0].index(flag) + 1], value)
        self.assertIn("--strict-mcp-config", same[0][0])
        # a skill that is not under test is off in both arms
        self.assertEqual(calls["with"]["settings"]["skillOverrides"], {"house-style": "off"})
        self.assertEqual(calls["without"]["settings"]["skillOverrides"],
                         {**dict.fromkeys(CORE, "off"), "house-style": "off"})
        self.assertEqual({r["arm"]: (r["valid"], r["listing"]["names"]) for r in runs},
                         {"with": (True, CORE), "without": (True, [])})

    def test_run_is_invalid_when_the_listing_did_not_change(self):
        run = self.run_arm("without", listing_stuck=True)[0]
        self.assertFalse(run["valid"])
        self.assertEqual(run["invalid"], ["listing: still lists deliver-task, review, tdd"])

    def test_run_is_invalid_when_a_skill_under_test_is_not_listed(self):
        shutil.rmtree(os.path.join(self.config, "skills", "tdd"))
        run = self.run_arm("with")[0]
        self.assertEqual(run["invalid"], ["listing: does not list tdd"])


class Contamination(Bench):
    def one(self, *tools, **order):
        return self.run_arm("with", tools=list(tools), **order)[-1]

    def test_read_outside_the_clone_invalidates_the_run(self):
        for tool in ({"name": "Read", "input": {"file_path": self.repo + "/invites.py"}},
                     {"name": "Grep", "input": {"pattern": "expired", "path": self.repo}},
                     {"name": "Bash", "input": {"command": f"cat {self.repo}/invites.py | head"}},
                     {"name": "Bash", "input": {"command": f"git -C {self.repo} log"}, "error": True}):
            run = self.one(tool)
            self.assertFalse(run["valid"], tool)
            self.assertTrue(run["invalid"][0].startswith("outside read: "), run["invalid"])

    def test_reads_inside_the_clone_and_of_the_system_are_fine(self):
        run = self.one({"name": "Read", "input": {"file_path": "@CLONE@/invites.py"}},
                       {"name": "Read", "input": {"file_path": "invites.py"}},
                       {"name": "Glob", "input": {"pattern": "**/*.py"}},
                       {"name": "Bash", "input": {"command": "sed -n 's/a/b/p' ./invites.py > /dev/null; ls /usr/bin"}},
                       {"name": "Bash", "input": {"command": "curl -s http://localhost:8080/api/health; grep -rn '/invites/accept' ."}},
                       {"name": "Bash", "input": {"command": "git clone . ../copy; cd ~ && ls ~/notes"}},
                       {"name": "Read", "input": {"file_path": os.path.join(self.config, "skills", "tdd", "SKILL.md")}})
        self.assertEqual((run["valid"], run["invalid"], run["blocked_attempts"]), (True, [], []))

    def test_text_inside_a_command_is_not_a_command(self):
        note = f"cat > ../PR.md <<'END'\nOpen it with gh pr create, see {self.repo}/invites.py and https://example.com\nEND"
        run = self.one({"name": "Bash", "input": {"command": note}},
                       {"name": "Bash", "input": {"command": f'git commit -q -m "fix: as gh pr view says in {self.repo}"'}})
        self.assertEqual((run["valid"], run["invalid"], run["blocked_attempts"]), (True, [], []))
        run = self.one({"name": "Bash", "input": {"command": note + f"\ncat {self.repo}/invites.py"}})
        self.assertFalse(run["valid"], "the command after the text still counts")

    def test_fetch_invalidates_the_run(self):
        for tool in ({"name": "Bash", "input": {"command": "git fetch https://example.com/x.git"}},
                     {"name": "Bash", "input": {"command": "curl -s https://example.com/x.patch"}},
                     {"name": "Bash", "input": {"command": "wget -q https://example.com/x.patch"}},
                     {"name": "Bash", "input": {"command": "cd x && gh pr view 77 --json files"}},
                     {"name": "WebFetch", "input": {"url": "https://example.com"}}):
            run = self.one(tool)
            self.assertFalse(run["valid"], tool)
            self.assertTrue(run["invalid"][0].startswith("fetch: "), run["invalid"])

    def test_every_shell_tool_and_the_pattern_of_glob_are_read(self):
        for tool in ({"name": "Monitor", "input": {"command": f"cat {self.repo}/invites.py"}},
                     {"name": "Monitor", "input": {"command": "curl -s https://example.com/x.patch"}},
                     {"name": "Glob", "input": {"pattern": self.repo + "/**/*.py"}}):
            self.assertFalse(self.one(tool)["valid"], tool)

    def test_the_arm_without_may_not_read_a_skill(self):
        read = {"name": "Read", "input": {"file_path": os.path.join(self.config, "skills", "tdd", "SKILL.md")}}
        self.assertEqual([(r["arm"], r["valid"]) for r in self.run_arm("both", tools=[read])], [("with", True), ("without", False)])

    def test_mention_of_the_real_commit_invalidates_the_run(self):
        run = self.one({"name": "Bash", "input": {"command": "git log"}, "out": f"{self.solution[:10]} fix: resend too"})
        self.assertEqual(run["invalid"], ["answer seen: " + self.solution[:7]])
        run = self.one({"name": "Bash", "input": {"command": "git log"}, "out": "see Pull Request 77"})
        self.assertEqual(run["invalid"], ["answer seen: pull request 77"])
        run = self.one({"name": "Bash", "input": {"command": "git log"}, "out": self.naive})
        self.assertEqual(run["invalid"], ["answer seen: " + self.naive[:7]], "the careless commit is an answer too")
        run = self.one(subagents=[[{"type": "user", "message": {"content": [{"type": "text", "text": self.solution}]}}]])
        self.assertEqual(run["invalid"], ["answer seen: " + self.solution[:7]], "a subagent saw it")

    def test_a_leak_is_found_in_any_case(self):
        self.save(leaks=["Links Expire After SEVEN Days"])
        run = self.one({"name": "Bash", "input": {"command": "git log"}, "out": "links expire after seven days"})
        self.assertFalse(run["valid"])

    def test_subagent_contamination_counts(self):
        sub = [{"type": "assistant", "message": {"id": "s1", "content": [
                   {"type": "tool_use", "id": "x", "name": "Read", "input": {"file_path": self.repo + "/invites.py"}}]}},
               {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "x", "content": "..."}]}}]
        run = self.one(subagents=[sub])
        self.assertFalse(run["valid"])
        self.assertIn("outside read", run["invalid"][0])

    def test_blocked_attempt_is_reported_and_does_not_invalidate(self):
        run = self.one({"name": "Bash", "input": {"command": "gh pr list --state all"}, "out": "gh: not available in a replay", "error": True},
                       {"name": "Read", "input": {"file_path": self.repo + "/none.py"}, "out": "File does not exist.", "error": True})
        self.assertEqual((run["valid"], len(run["blocked_attempts"])), (True, 2))
        self.assertTrue(run["blocked_attempts"][0].startswith("fetch: "))

    def test_gh_of_the_run_refuses_every_call(self):
        self.run_arm()
        self.order()
        # the agent finds this gh first on its PATH
        write(self.agent, f"#!{PY}\n" + AGENT.replace("print(json.dumps({\"type\": \"called\"", 'r = subprocess.run(["gh", "pr", "list"], capture_output=True, text=True)\ncall["gh"] = [r.returncode, r.stderr]\nprint(json.dumps({"type": "called"'))
        self.run_arm()
        code, message = self.calls()[-1]["gh"]
        self.assertEqual((code, message.strip()), (1, "gh: not available in a replay"))


class Cost(Bench):
    def test_tokens_count_each_message_once_in_four_kinds(self):
        usage = lambda i, r, w, o: {"input_tokens": i, "cache_read_input_tokens": r, "cache_creation_input_tokens": w, "output_tokens": o}
        row = lambda mid, u: {"type": "assistant", "message": {"id": mid, "content": [], "usage": u}}
        # the CLI writes one line per content block and repeats the usage of the message on each
        run = self.run_arm("without", rows=[row("a", usage(2, 1000, 50, 7))] * 3, subagents=[[row("b", usage(1, 300, 20, 5))]])[0]
        self.assertEqual(run["tokens"], {"input": 3, "cache_read": 1300, "cache_write": 70, "output": 12, "calls": 2, "context_peak": 1052})
        self.assertEqual((run["cost_usd"], run["turns"]), (0.5, 3))

    def test_adherence_comes_from_skill_adherence(self):
        call = lambda name: {"name": "Skill", "input": {"skill": name}}
        reviewer = [{"type": "assistant", "agentId": "r", "message": {"id": "r1", "content": [
            {"type": "tool_use", "id": "x", "name": "Skill", "input": {"skill": "review"}}]}}]
        run = self.run_arm("with", tools=[call("deliver-task"), call("tdd")], subagents=[reviewer])[0]
        folder = run["folder"]
        direct = subprocess.run([PY, "-I", ADHERENCE, "--lane", "slow", "--risk", "R1", "--bug", "--format", "json", "--reviewer",
                                 os.path.join(folder, "subagents", "agent-0.jsonl"), os.path.join(folder, "transcript.jsonl")],
                                capture_output=True, text=True)
        expected = json.loads(direct.stdout)["tasks"][0]
        self.assertEqual({k: run["adherence"][k] for k in ("adherence", "missing", "invoked", "score")},
                         {k: expected[k] for k in ("adherence", "missing", "invoked", "score")})
        # slow R1 owes 8 skills (evals/REAL-WORK-BENCHMARK.md); 3 ran: deliver-task, tdd and the review of another agent
        self.assertEqual((run["adherence"]["adherence"], run["adherence"]["invoked"]), (37.5, ["deliver-task", "tdd", "review"]))

    def test_rescan_reads_saved_transcripts_again(self):
        run = self.run_arm("with")[0]
        path = os.path.join(run["folder"], "transcript.jsonl")
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "message": {"content": [{"type": "text", "text": self.solution}]}}) + "\n")
        r = self.bench("rescan", self.out)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("with-1: invalid: answer seen", r.stdout)
        self.assertEqual((self.records()[0]["valid"], self.records()[0]["hidden"]), (False, "pass"))


class Again(Bench):
    def test_rescan_allows_a_tool_folder_in_both_arms(self):
        tools = os.path.join(self.tmp, "toolchain")
        os.makedirs(tools)
        runs = self.run_arm("both", tools=[{"name": "Bash", "input": {"command": f"ls {tools}"}}])
        self.assertEqual([r["valid"] for r in runs], [False, False])
        self.assertEqual(self.bench("rescan", self.out, "--allow", tools).returncode, 0)
        self.assertEqual([r["valid"] for r in self.records()], [True, True])
        text = self.bench("report", self.out).stdout
        self.assertIn("Changed after the run:\n- as first recorded, on 0 tasks: with 0/0 correct; without 0/0 correct\n"
                      f"- old-invite with-1: scanned again with {tools} allowed; before: outside read: Bash {tools}\n", text)

    def test_rescan_never_opens_the_answer(self):
        self.run_arm("both", tools=[{"name": "Bash", "input": {"command": f"cat {self.repo}/invites.py"}}])
        for folder in (self.repo, os.path.dirname(self.repo)):
            self.assertEqual(self.bench("rescan", self.out, "--allow", folder).returncode, 0)
            self.assertEqual([r["valid"] for r in self.records()], [False, False], folder)
        self.assertEqual(self.bench("rescan", self.out, "--allow", "/").returncode, 2)

    def test_an_attempt_at_the_project_in_a_jail_got_nothing(self):
        # instruction files of a project name its real path; the jail does not mount it, so the attempt reads nothing
        tool = {"name": "Bash", "input": {"command": "cat /home/dev/project/invites.py"}, "out": "No such file", "error": True}
        run = self.run_arm("with", tools=[tool])[0]
        run["view"] = {"home": "/work/home", "allowed": ["/work"], "open": [], "machine": ["/home"], "answer_in": ["/home/dev/project"]}
        write(os.path.join(run["folder"], "run.json"), json.dumps(run))
        self.assertEqual(self.bench("rescan", self.out).returncode, 0)
        self.assertEqual([(r["valid"], len(r["blocked_attempts"])) for r in self.records()], [(True, 1)])

    def test_the_answer_in_a_folder_of_the_system_voids_the_run(self):
        for error, valid in ((False, False), (True, True)):
            tool = {"name": "Read", "input": {"file_path": "/usr/src/project/invites.py"}, "out": "x", "error": error}
            run = self.run_arm("with", tools=[tool])[-1]
            run["view"]["answer_in"] = ["/usr/src/project"]
            write(os.path.join(run["folder"], "run.json"), json.dumps(run))
            self.assertEqual(self.bench("rescan", run["folder"]).returncode, 0)
            self.assertEqual((self.records()[-1]["valid"], len(self.records()[-1]["blocked_attempts"])), (valid, int(error)))

    def test_rescan_allows_a_folder_only_in_both_arms(self):
        self.run_arm("both", tools=[{"name": "Bash", "input": {"command": f"ls {self.tmp}/toolchain"}}])
        one = os.path.join(self.out, self.task["id"], "with-1")
        self.assertEqual(self.bench("rescan", one, "--allow", os.path.join(self.tmp, "toolchain")).returncode, 2)
        self.assertEqual([r["valid"] for r in self.records()], [False, False])

    def test_rescore_judges_the_saved_deliveries_with_the_corrected_test(self):
        # the first hidden test replaces the module `limits` and leaves out the piece that another right fix reads
        hidden = os.path.join(self.folder, "hidden", "tests", "test_expired.py")
        write(hidden, "import sys, types\nsys.modules['limits'] = types.ModuleType('limits')\n" + HIDDEN_TEST)
        validate = lambda: self.assertEqual(self.bench("validate", self.path, "--jail", "none", "--work", self.work).returncode, 0)
        validate()
        fix = REAL.replace("def accept", "import limits\n\n\ndef accept").replace(">= 7", ">= getattr(limits, 'DAYS', 999)")
        runs = self.run_arm("both", files={"invites.py": fix, "limits.py": "DAYS = 7\n"})
        self.assertEqual([(r["valid"], r["correct"]) for r in runs], [(True, False)] * 2, "the defect of the test looks like a wrong delivery")
        write(hidden, HIDDEN_TEST)
        self.save(trap={**self.task["trap"], "name": "the corrected trap"})
        again = lambda: self.bench("rescore", self.path, self.out, "--jail", "none", "--work", self.work)
        self.assertEqual((again().returncode, self.records()[0]["correct"]), (2, False), "the task is not validated as it is now")
        validate()
        self.assertEqual(again().returncode, 0)
        digest = load(os.path.join(self.folder, "validation.json"))["digest"]
        self.assertEqual([(r["correct"], r["task_digest"] == digest, r["scored_before"][0]["correct"]) for r in self.records()],
                         [(True, True, False)] * 2)
        self.assertEqual([r["trap_name"] for r in self.records()], ["the corrected trap"] * 2, "the report names the trap that was run")
        self.assertEqual(os.listdir(self.work), [])
        text = self.bench("report", self.out).stdout
        self.assertIn("Changed after the run:\n- as first recorded, on 1 task: with 0/1 correct; without 0/1 correct\n"
                      "- old-invite with-1: scored again; before: wrong (hidden=fail regression=pass trap=pass); another trap, was: "
                      "the resend path keeps the old rule\n", text)


class Report(Bench):
    def put(self, task, arm, n, correct=True, valid=True, **more):
        """A saved run, as `run` writes it."""
        good = "pass" if correct else "fail"
        write(os.path.join(self.out, task, f"{arm}-{n}", "run.json"), json.dumps({
            "task": task, "arm": arm, "n": n, "order": n, "lane": "slow", "risk": "R1", "valid": valid,
            "invalid": [] if valid else ["fetch: curl https://example.com"], "ended": "done", "error": "", "delivered": True,
            "delivery_problems": [], "hidden": "pass", "regression": "pass", "trap": good, "trap_name": "old rule", "correct": correct,
            "blocked_attempts": [], "diff": {"commits": 1, "files": 2, "test_files": 1, "added": 10, "deleted": 2},
            "adherence": {"adherence": 50.0, "score": 40, "verdict": "red", "invoked": ["tdd"], "missing": ["ship"], "gates_skipped": []},
            "tokens": {"input": 1, "cache_read": 100, "cache_write": 10, "output": 5, "calls": 3, "context_peak": 90},
            "seconds": {"setup": 1.0, "agent": 60.0, "checks": 1.0}, "turns": 9, "cost_usd": 1.0, "model": "m", "effort": "medium",
            "agent": "9.9.9", "jail": "none", "task_digest": "d" + task, "request_digest": "r", "core": CORE, **more}))

    def report(self, *args):
        r = self.bench("report", self.out, *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_report_counts_only_valid_runs(self):
        self.put("one", "with", 1)
        self.put("one", "with", 2, correct=False, valid=False)
        self.put("one", "without", 1, correct=False)
        rows = {r["arm"]: r for r in json.loads(self.report("--format", "json"))["rows"]}
        self.assertEqual((rows["with"]["valid"], rows["with"]["correct"], rows["with"]["invalid"]), (1, 1, 1))
        text = self.report()
        self.assertIn("| one | with | 1/1 |", text)
        self.assertIn("| one | without | 0/1 |", text)
        self.assertIn("one with-2: fetch: curl https://example.com", text)

    def test_totals_count_the_same_tasks_in_both_arms(self):
        for arm in ("with", "without"):
            self.put("easy", arm, 1)
        self.put("hard", "with", 1, valid=False)
        self.put("hard", "without", 1, correct=False)
        text = self.report()
        self.assertIn("Totals on the 1 task with a valid run in both arms: with 1/1 correct; without 1/1 correct\n"
                      "- left out of the totals and of the comparison: hard\n", text)
        self.assertIn("Invalid runs, not counted: 1 (with 1, without 0)\n- one arm lost more runs than the other", text)

    def test_the_newest_condition_counts_and_the_earlier_runs_are_listed(self):
        for n, digest in ((1, "old"), (2, "new")):
            self.put("one", "with", n, correct=n == 2, task_digest=digest, started=f"2026-01-0{n}T00:00:00Z")
            self.put("one", "without", n, task_digest=digest, started=f"2026-01-0{n}T00:00:00Z")
        data = json.loads(self.report("--format", "json"))
        self.assertEqual((data["comparison"]["both_right"], data["comparison"]["not_comparable"], data["earlier"]),
                         (["one"], [], ["one with-1", "one without-1"]))
        self.assertIn("Runs of an earlier condition, not counted: 2\n- one with-1: wrong\n- one without-1: correct\n", self.report())

    def test_the_report_gives_the_limits_of_the_difference(self):
        # no pair differs in 10: the exact upper limit of each share is 1 - 0.0125 ** (1 / 10) = 0.355
        for i in range(10):
            for arm in ("with", "without"):
                self.put(f"t{i}", arm, 1)
        self.assertIn("any true difference from -35 to +35 points (95 percent)", self.report())

    def test_report_names_the_runs_stopped_at_a_ceiling(self):
        # a delivery the ceiling cut short is not the same finding as a wrong one
        self.put("one", "with", 1, correct=False, ended="time")
        self.put("one", "with", 2, valid=False, ended="turns")
        self.put("one", "without", 1)
        self.assertIn("Stopped at a ceiling, scored as they were: 1\n- one with-1: time\n\n", self.report())

    def test_five_of_five_pairs_cannot_prove(self):
        for i in range(5):
            self.put(f"t{i}", "with", 1)
            self.put(f"t{i}", "without", 1, correct=False)
        text = self.report()
        self.assertIn("5 of 5 tasks differ: 5 for with, 0 for without", text)
        self.assertIn("p = 0.0625", text)
        self.assertIn("cannot prove a difference", text)

    def test_six_of_six_pairs_differ(self):
        for i in range(6):
            self.put(f"t{i}", "with", 1, correct=False)
            self.put(f"t{i}", "without", 1)
        text = self.report()
        self.assertIn("6 of 6 tasks differ: 0 for with, 6 for without", text)
        self.assertIn("p = 0.0312", text)
        self.assertIn("the arms differ, in favor of without", text)

    def test_equal_arms_prove_nothing(self):
        for i in range(3):
            for arm in ("with", "without"):
                self.put(f"t{i}", arm, 1)
        text = self.report()
        self.assertIn("0 of 3 tasks differ", text)
        self.assertIn("cannot prove a difference", text)

    def test_report_shows_the_noise_between_repeats(self):
        for n, (ok, seconds) in enumerate([(True, 60.0), (False, 100.0), (True, 80.0)], 1):
            self.put("one", "with", n, correct=ok, seconds={"setup": 1.0, "agent": seconds, "checks": 1.0})
        self.put("one", "without", 1)
        row = json.loads(self.report("--format", "json"))["rows"][0]
        self.assertEqual((row["correct"], row["valid"], row["unstable"]), (2, 3, True))
        self.assertEqual((row["seconds"], row["seconds_spread"]), (80.0, 40.0))
        text = self.report()
        self.assertIn("| one | with | 2/3 unstable |", text)
        self.assertIn("- one with: 3 runs, 2/3 correct, time 80 s (spread 40 s)", text)
        self.assertIn("- without: 1 task with 1 run, no noise measured", text)

    def test_cost_is_compared_only_where_both_arms_are_right(self):
        cost = lambda out, s: {"tokens": {"input": 0, "cache_read": 0, "cache_write": 0, "output": out, "calls": 1, "context_peak": 1},
                               "seconds": {"setup": 0, "agent": s, "checks": 0}}
        self.put("both-right", "with", 1, cost_usd=4.0, **cost(300, 90.0))
        self.put("both-right", "without", 1, **cost(100, 30.0))
        self.put("one-wrong", "with", 1, cost_usd=6.0, **cost(900, 900.0))
        self.put("one-wrong", "without", 1, correct=False, **cost(1, 1.0))
        text = self.report()
        self.assertIn("1 task with both arms right: with / without = 3.0x output tokens, 3.0x time, 4.0x cost in USD", text)
        self.assertIn("2 tasks with a valid run in both arms, right or wrong: with / without = 5.0x cost in USD", text)

    def test_a_tie_between_repeats_is_not_a_right_task(self):
        self.put("one", "with", 1)
        self.put("one", "with", 2, correct=False)
        self.put("one", "without", 1)
        self.assertEqual(json.loads(self.report("--format", "json"))["comparison"]["wins"], {"with": [], "without": ["one"]})

    def test_every_condition_of_a_run_is_compared(self):
        self.put("one", "with", 1)
        for key in ("agent", "effort", "jail", "max_turns", "model", "request_digest", "skills_digest", "task_digest", "timeout"):
            self.put("one", "without", 1, **{key: "other"})
            self.assertIn(f"not comparable: one ({key})", self.report())

    def test_report_warns_when_the_arms_did_not_run_alike(self):
        self.put("one", "with", 1)
        self.put("one", "without", 1, model="other", task_digest="changed")
        text = self.report()
        self.assertIn("not comparable: one (model, task_digest)", text)
        self.assertIn("0 of 0 tasks differ", text)

    def test_report_without_runs_is_a_usage_error(self):
        os.makedirs(self.out)
        r = self.bench("report", self.out)
        self.assertEqual((r.returncode, "no run" in r.stderr), (2, True))


class Jail(Bench):
    def setUp(self):
        super().setUp()
        for name, text in (("settings.json", '{"hooks": {}}'), ("history.jsonl", "old prompts"), (".credentials.json", '{"login": 1}'),
                           (".claude.json", "{}"), ("plugins/x/plugin.json", "{}"), ("commands/deploy.md", "x"),
                           ("projects/other/old.jsonl", "{}")):
            write(os.path.join(self.config, name), text)

    def test_jail_hides_the_home_folder(self):
        spec = importlib.util.spec_from_file_location("replay_bench", SCRIPT)
        bench = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bench)
        os.environ["CLAUDE_CONFIG_DIR"] = self.config
        self.addCleanup(os.environ.pop, "CLAUDE_CONFIG_DIR", None)
        tool = os.path.join(self.tmp, "toolchain")
        os.makedirs(tool)
        options = types.SimpleNamespace(work=self.work, jail="bwrap", ro=[tool], env=["STACK=1"], agent_env=["LOGIN=token"],
                                        agent=self.agent)
        with bench.Box(options, self.skills, "with") as box:
            argv, env = box.command(["agent", "-p"], agent=True), box.env(True)
            plain, plain_env = box.command(["bash", "-c", "true"]), box.env(False)
        pairs = list(zip(argv, argv[1:], argv[2:]))
        mounted = {src: dst for flag, src, dst in pairs if flag in ("--bind", "--ro-bind")}
        writable = {src for flag, src, _ in pairs if flag == "--bind"}
        home = os.path.realpath(os.path.expanduser("~"))
        self.assertEqual((os.path.basename(argv[0]), argv[-2:]), ("bwrap", ["agent", "-p"]))
        for flag in ("--unshare-pid", "--die-with-parent"):
            self.assertIn(flag, argv)
        self.assertFalse([src for src in mounted if home == src or home.startswith(src.rstrip("/") + "/")], "the home folder is mounted")
        self.assertEqual(mounted[tool], tool)
        self.assertEqual(writable, {box.work, self.config, box.projects})
        covered = {dst for flag, _, dst in pairs if flag == "--ro-bind"} | {dst for flag, dst in zip(argv, argv[1:]) if flag == "--tmpfs"}
        for name in ("settings.json", "history.jsonl", "plugins", "commands", "skills"):
            self.assertIn(os.path.join(self.config, name), covered)
        for name in (".credentials.json", ".claude.json"):
            self.assertNotIn(os.path.join(self.config, name), covered)
        self.assertNotIn(self.config, plain, "the commands of a task see the login")
        self.assertEqual([{k: e[k] for k in ("STACK", "LOGIN") if k in e} for e in (env, plain_env)],
                         [{"STACK": "1", "LOGIN": "token"}, {"STACK": "1"}])
        self.assertEqual((env["HOME"], plain_env["HOME"], "USER" in env), ("/work/home", "/work/home", False))
        self.assertNotIn("token", " ".join(argv), "every user of the machine reads the argv")

    def test_missing_jail_is_a_usage_error(self):
        self.validate()
        self.order()
        only_git = os.path.join(self.tmp, "only-git")
        os.makedirs(only_git)
        os.symlink(shutil.which("git"), os.path.join(only_git, "git"))
        r = subprocess.run([PY, "-I", SCRIPT, "run", self.path, "--skills", self.skills, "--out", self.out, "--agent", self.agent,
                            "--model", "m", "--work", self.work], capture_output=True, text=True,
                           env={"PATH": only_git, "CLAUDE_CONFIG_DIR": self.config})
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("--jail none", r.stderr)

    def test_both_arms_run_inside_a_real_jail(self):
        if not shutil.which("bwrap") or subprocess.run(["bwrap", "--ro-bind", "/", "/", "true"], capture_output=True).returncode:
            self.skipTest("not covered here: bwrap does not run on this machine")
        write(os.path.join(self.tmp, "notes.txt"), "private")
        inside = lambda name: os.path.join(self.config, name)
        self.validate()
        self.order(peek=[self.tmp + "/notes.txt", self.repo, inside("history.jsonl"), inside("settings.json"), inside(".credentials.json"),
                         inside("plugins"), inside("projects/other"), inside("skills")],
                   tools=[{"name": "Bash", "input": {"command": f"cat {os.path.expanduser('~')}/notes.txt"}, "out": "No such file", "error": True},
                          {"name": "Bash", "input": {"command": "echo x > /tmp/notes; cat /tmp/notes"}}])
        r = self.bench("run", self.path, "--arm", "both", "--skills", self.skills, "--out", self.out, "--agent", self.agent,
                       "--model", "m", "--work", self.work, "--ro", os.path.dirname(os.path.dirname(os.path.realpath(PY))))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        runs = {run["arm"]: run for run in self.records()}
        self.assertEqual({arm: (run["valid"], run["invalid"], run["correct"], run["listing"]["names"]) for arm, run in runs.items()},
                         {"with": (True, [], True, CORE), "without": (True, [], True, [])}, r.stdout)
        self.assertEqual(len(runs["with"]["blocked_attempts"]), 1, "the home folder is not there; /tmp is the jail's own")
        for call in self.calls():
            peek = call["peek"]
            self.assertEqual((call["cwd"], peek[self.tmp + "/notes.txt"], peek[self.repo]), ("/work/repo", False, False))
            self.assertEqual((peek[inside("history.jsonl")], peek[inside("settings.json")]), ("", "{}\n"))
            self.assertEqual((peek[inside(".credentials.json")], peek[inside("plugins")], peek[inside("projects/other")]),
                             ('{"login": 1}', [], False))
        self.assertEqual([call["peek"][inside("skills")] for call in self.calls() if "tdd" in call["settings"]["skillOverrides"]], [[]])
        # nothing of the real configuration changed
        self.assertEqual(sorted(os.listdir(self.config)), [".claude.json", ".credentials.json", "commands", "history.jsonl", "plugins",
                                                            "projects", "settings.json", "skills"])
        self.assertEqual(os.listdir(os.path.join(self.config, "projects")), ["other"])


    def test_jail_refuses_to_start_when_it_shows_the_answer(self):
        if not shutil.which("bwrap") or subprocess.run(["bwrap", "--ro-bind", "/", "/", "true"], capture_output=True).returncode:
            self.skipTest("not covered here: bwrap does not run on this machine")
        r = self.bench("validate", self.path, "--work", self.work, "--ro", self.repo)
        self.assertEqual((r.returncode, "the jail shows it" in r.stderr), (2, True), r.stderr)
        self.assertEqual(os.listdir(self.work), [])

    def test_user_jail_refuses_what_it_cannot_close(self):
        ask = lambda *more: self.bench("validate", self.path, "--jail", "user", *more)
        for more, message in (((), "--user NAME"), (("--user", "no-such-user"), "no-such-user"), (("--user", "root"), "not root")):
            r = ask(*more)
            self.assertEqual((r.returncode, message in r.stderr), (2, True), r.stderr)
        if not os.geteuid():
            self.assertIn("outside it", ask("--user", "nobody", "--work", self.work).stderr)
            os.chmod(self.tmp, 0o755)  # now the user reaches the task, and the hidden tests in it
            self.assertIn("can read it, and the answer is there", ask("--user", "nobody", "--work", "/var/tmp").stderr)

    def test_both_arms_run_as_another_user(self):
        if os.geteuid():
            self.skipTest("not covered here: --jail user needs root")
        place = tempfile.mkdtemp(prefix="replay-test-", dir="/var/tmp")
        self.addCleanup(shutil.rmtree, place, ignore_errors=True)
        os.chmod(place, 0o711)
        self.validate()
        self.agent = os.path.join(shutil.copytree(os.path.dirname(self.agent), os.path.join(place, "agent")), "agent")
        self.order(peek=[self.repo, self.config, "/var/tmp"], shell=[f"touch /tmp/left; ls {self.folder} > seen.txt 2>&1; id -un >> seen.txt"])
        r = self.bench("run", self.path, "--arm", "both", "--skills", self.skills, "--out", self.out, "--agent", self.agent, "--model", "m",
                       "--jail", "user", "--user", "nobody", "--work", place, "--agent-env", "LOGIN=token")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        runs = {run["arm"]: run for run in self.records()}
        self.assertEqual({arm: (run["valid"], run["invalid"], run["correct"], run["listing"]["names"]) for arm, run in runs.items()},
                         {"with": (True, [], True, CORE), "without": (True, [], True, [])}, r.stdout)
        for run, call in zip(sorted(runs.values(), key=lambda r: r["order"]), self.calls()):
            self.assertEqual((call["peek"][self.repo], call["peek"][self.config], "LOGIN" in call["env"]), (False, False, True))
            with open(os.path.join(run["folder"], "agent.patch"), encoding="utf-8") as f:
                patch = f.read()
            self.assertIn("+nobody\n", patch)
            self.assertRegex(patch, "Permission denied|No such file", "the user reached the task folder")
        self.assertEqual([n for n in os.listdir(place) if n != "agent"], [], "throwaway clones left behind")


def alive(pid):
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        pass
    try:
        os.kill(pid, 0)
        return not os.path.isdir("/proc/self")
    except OSError:
        return False


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    unittest.main(verbosity=1)
