"""Tests of harness/exit_hook.py: the Stop and SubagentStop hook that keeps an agent working until the
author chain of its lane ran.

Sources of the expected values:
- the request of the owner (21/12): run skill-adherence on the transcript that is closing, lane from the
  entry skill invoked; block when a mandatory skill or gate is missing (finish-line, tdd red first for
  code, ship when a PR was opened) with the exact list; review is enforced at merge, not at the author's
  stop; escape only by a line in the exceptions queue, counted; after 2 blocks on the same item, let it
  stop and record the failure;
- evals/REAL-WORK-BENCHMARK.md (lane table and gate rules);
- https://code.claude.com/docs/en/hooks.md (Stop and SubagentStop input: transcript_path,
  agent_transcript_path, last_assistant_message; block by {"decision": "block", "reason": ...}).
Fixtures are synthetic transcripts built with the Transcript class of tools/test-skill-adherence.py.

Run: python3 -I harness/tests/test_exit_hook.py
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, "exit_hook.py")
_spec = importlib.util.spec_from_file_location(
    "tsa", os.path.join(os.path.dirname(ROOT), "tools", "test-skill-adherence.py"))
_tsa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_tsa)
Transcript = _tsa.Transcript
SECRET = "ghp_test_FAKE1111111111111111111111111111"
CHAIN_R3 = ["deliver-task", "task-intake", "finish-line", "impact-map", "spec-bdd", "test-strategy", "tdd",
            "implement"]


def complete_slow(t, pr=True):
    t.say("slow lane: harness. Risk: R3")
    for s in CHAIN_R3:
        t.skill(s)
    t.bash("python3 -m pytest tests/test_x.py", "1 failed, 2 passed")
    t.tool("Write", {"file_path": "/w/repo/src/x.py", "content": "x"})
    t.bash("python3 -m pytest tests/test_x.py", "3 passed")
    if pr:
        t.bash("gh pr create --title x --body y", "https://github.com/o/r/pull/7")
        t.skill("ship")
    return t


class ExitHook(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="exit-hook-")
        self.state = os.path.join(self.dir, "state")
        self.exc = os.path.join(self.dir, "EXCECOES.md")
        with open(self.exc, "w") as f:
            f.write("| Data | Agente | Tarefa |\n|---|---|---|\n")

    def run_hook(self, event, *args):
        env = {"PATH": os.environ.get("PATH", ""), "SKILLS_STATE_DIR": self.state,
               "SKILLS_EXCEPTIONS_FILE": self.exc}
        raw = event if isinstance(event, str) else json.dumps(event)
        return subprocess.run([sys.executable, "-I", HOOK, *args], input=raw, capture_output=True, text=True,
                              env=env)

    def event(self, t, kind="SubagentStop", last="Done.\nSkills used: " + ", ".join(CHAIN_R3 + ["ship"])):
        # a counter, never id(t): a freed transcript object gives its id to the next one, and the second
        # file then overwrites the first (seen in CI)
        self.n = getattr(self, "n", 0) + 1
        path = t.write(self.dir, "agent-t%d.jsonl" % self.n)
        ev = {"hook_event_name": kind, "session_id": "sess-1", "cwd": "/w/repo", "stop_hook_active": False,
              "last_assistant_message": last}
        if kind == "SubagentStop":
            ev.update({"agent_id": "t%d" % self.n, "agent_type": "general-purpose", "agent_transcript_path": path,
                       "transcript_path": os.path.join(self.dir, "main.jsonl")})
        else:
            ev["transcript_path"] = path
        return ev

    def decision(self, r):
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def log(self):
        p = os.path.join(self.state, "adherence.jsonl")
        if not os.path.exists(p):
            return []
        with open(p) as f:
            return [json.loads(l) for l in f if l.strip()]

    # S4
    def test_slow_missing_blocks(self):
        t = Transcript()
        t.say("Risk: R3").skill("deliver-task").tool("Write", {"file_path": "/w/repo/src/a.py", "content": "x"})
        t.bash("python3 -m pytest", "2 passed")
        d = self.decision(self.run_hook(self.event(t, last="Done.\nSkills used: deliver-task")))
        self.assertEqual(d.get("decision"), "block")
        reason = d["reason"]
        for s in ["task-intake", "finish-line", "impact-map", "spec-bdd", "test-strategy", "tdd", "implement"]:
            self.assertIn(s, reason)
        self.assertIn("red test", reason)                 # red gate: no failing run before the passing one
        self.assertNotIn("secure-review", reason)          # review is enforced at merge
        self.assertNotIn(" ship", reason)                  # no PR opened: ship not owed at this stop
        self.assertIn("skills-exc:", reason)
        self.assertIn(self.exc, reason)
        self.assertEqual(self.log()[-1]["outcome"], "block")

    def test_pr_opened_without_ship_blocks(self):
        t = complete_slow(Transcript(), pr=False)
        t.bash("gh pr create --title x --body y", "https://github.com/o/r/pull/8")
        d = self.decision(self.run_hook(self.event(t)))
        self.assertEqual(d.get("decision"), "block")
        self.assertIn("ship", d["reason"])

    # S5
    def test_passes(self):
        cases = {
            "complete slow chain": self.event(complete_slow(Transcript())),
            "study": self.event(Transcript().skill("study").tool("Read", {"file_path": "/w/a"}),
                                last="Report.\nSkills used: study"),
            "chat turn of the main session": self.event(Transcript().user("hi").say("hello"), kind="Stop",
                                                        last="hello"),
            "main session pauses to ask the owner": self.event(
                Transcript().say("Risk: R3").skill("deliver-task").tool("Write", {"file_path": "/w/repo/a.py"}),
                kind="Stop", last="Which option do you want, a or b?"),
            "reviewer subagent": self.event(Transcript().skill("review").tool("Read", {"file_path": "/w/a"}),
                                            last="APROVADO\nSkills used: review"),
        }
        for name, ev in cases.items():
            d = self.decision(self.run_hook(ev))
            self.assertNotEqual(d.get("decision"), "block", "%s: %s" % (name, d.get("reason")))

    def test_main_session_closing_turn_is_checked(self):
        t = Transcript().say("Risk: R2").skill("deliver-task").tool("Write", {"file_path": "/w/repo/a.py"})
        d = self.decision(self.run_hook(self.event(t, kind="Stop", last="Delivered.\nSkills used: deliver-task")))
        self.assertEqual(d.get("decision"), "block")
        self.assertIn("task-intake", d["reason"])

    def test_writes_without_entry_skill_block(self):
        t = Transcript().tool("Edit", {"file_path": "/w/repo/src/a.py", "old_string": "a", "new_string": "b"})
        d = self.decision(self.run_hook(self.event(t, last="Done.")))
        self.assertEqual(d.get("decision"), "block")
        self.assertIn("entry skill", d["reason"])
        self.assertIn("this task is not done", d["reason"])
        self.assertNotIn("the this", d["reason"])
        self.assertIn("deliver-task", d["reason"])

    def test_memory_and_scratch_writes_are_not_code(self):
        t = Transcript().tool("Write", {"file_path": "/srv/agent/.claude/projects/p/memory/x.md"})
        t.tool("Write", {"file_path": "/tmp/notes.txt"})
        d = self.decision(self.run_hook(self.event(t, kind="Stop", last="noted")))
        self.assertNotEqual(d.get("decision"), "block")

    def test_slow_without_risk(self):
        t = complete_slow(Transcript())
        t.lines = [l for l in t.lines if "Risk:" not in json.dumps(l)]
        d = self.decision(self.run_hook(self.event(t)))
        self.assertEqual(d.get("decision"), "block")
        self.assertIn("Risk: R", d["reason"])

    def test_without_risk_the_r0_chain_is_still_listed(self):
        # found on a real transcript (finish line FL1 step 3): a brief with no risk hid every other gap
        t = Transcript().skill("deliver-task").tool("Write", {"file_path": "/w/repo/a.py"})
        d = self.decision(self.run_hook(self.event(t, last="Skills used: deliver-task")))
        self.assertEqual(d.get("decision"), "block")
        self.assertIn("Risk: R", d["reason"])
        self.assertIn("task-intake", d["reason"])      # slow R0 owes task-intake and finish-line
        self.assertIn("finish-line", d["reason"])

    def test_risk_from_the_brief(self):
        t = Transcript().user("Lane: slow, risk R0\nfix the typo")
        t.skill("deliver-task").skill("task-intake").skill("finish-line").skill("implement")
        t.tool("Write", {"file_path": "/w/repo/README.md"}).bash("bash tools/verify.sh", "verify: ok")
        d = self.decision(self.run_hook(self.event(
            t, last="Skills used: deliver-task, task-intake, finish-line, implement")))
        self.assertNotEqual(d.get("decision"), "block", d)

    def test_subagent_report_needs_skills_used_and_no_overclaim(self):
        d = self.decision(self.run_hook(self.event(complete_slow(Transcript()), last="Done, PR open.")))
        self.assertEqual(d.get("decision"), "block")
        self.assertIn("Skills used", d["reason"])
        d = self.decision(self.run_hook(self.event(
            complete_slow(Transcript()),
            last="Skills used: " + ", ".join(CHAIN_R3 + ["ship", "secure-review"]))))
        self.assertEqual(d.get("decision"), "block")
        self.assertIn("secure-review", d["reason"])
        self.assertIn("claims", d["reason"])

    def test_study_that_writes_code_blocks(self):
        t = Transcript().skill("study").tool("Edit", {"file_path": "/w/repo/src/a.py"})
        d = self.decision(self.run_hook(self.event(t, last="Skills used: study")))
        self.assertEqual(d.get("decision"), "block")
        self.assertIn("read-only", d["reason"])

    # S6
    def test_gives_up_after_two(self):
        t = Transcript().say("Risk: R1").skill("deliver-task").tool("Write", {"file_path": "/w/repo/a.py"})
        ev = self.event(t, last="Skills used: deliver-task")
        self.assertEqual(self.decision(self.run_hook(ev)).get("decision"), "block")
        ev["stop_hook_active"] = True
        d2 = self.decision(self.run_hook(ev))
        self.assertEqual(d2.get("decision"), "block")
        self.assertIn("2 of 2", d2["reason"])
        d3 = self.decision(self.run_hook(ev))
        self.assertNotEqual(d3.get("decision"), "block")
        last = self.log()[-1]
        self.assertEqual(last["outcome"], "gave_up")
        self.assertIn("task-intake", last["missing"])

    # S7
    def test_exception_line(self):
        t = Transcript().say("Risk: R1").skill("deliver-task").tool("Write", {"file_path": "/w/repo/a.py"})
        ev = self.event(t, last="Skills used: deliver-task")
        reason = self.decision(self.run_hook(ev))["reason"]
        token = next(w for w in reason.replace("`", " ").split() if w.startswith("skills-exc:"))
        with open(self.exc, "a") as f:
            f.write("| 21/12 | agent | x | %s: impact-map does not apply, one-line config | - | - | |\n" % token)
        d = self.decision(self.run_hook(ev))
        self.assertNotEqual(d.get("decision"), "block")
        self.assertEqual(self.log()[-1]["outcome"], "exception")
        r = self.run_hook("", "--report")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("exception", r.stdout)
        self.assertIn("block", r.stdout)

    def test_errors_fail_open(self):
        for raw in ("not json", json.dumps({"hook_event_name": "SubagentStop"}),
                    json.dumps({"hook_event_name": "SubagentStop", "agent_transcript_path": "/nonexistent.jsonl"})):
            d = self.decision(self.run_hook(raw))
            self.assertNotEqual(d.get("decision"), "block", raw)

    def test_no_text_of_the_transcript_leaks(self):
        t = Transcript().say("Risk: R3").skill("deliver-task").bash("export TOKEN=" + SECRET, "x")
        t.tool("Write", {"file_path": "/w/repo/a.py"})
        r = self.run_hook(self.event(t, last="Skills used: deliver-task"))
        self.assertNotIn(SECRET, r.stdout + r.stderr)
        with open(os.path.join(self.state, "adherence.jsonl")) as f:
            self.assertNotIn(SECRET, f.read())

    def test_usage_error(self):
        r = self.run_hook("", "--bogus")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
