"""Tests of harness/exit_gate.py: an author subagent hears once which skills of its lane it did not call.

Sources: the owner's conductor (21/12, redesign after review 1 of PR 111): SubagentStop only, authors only
(edited or committed inside a repository), one block with the list, never a reviewer, a study, a search
or the main session, never for a missing "Skills used" line; the chains of evals/REAL-WORK-BENCHMARK.md;
https://code.claude.com/docs/en/hooks.md (SubagentStop input, `decision: block` with `reason`).

Run: python3 -I harness/tests/test_exit_gate.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import agent_state as state  # noqa: E402
import exit_gate  # noqa: E402

R0 = ["task-intake", "finish-line", "implement", "ship"]                     # lane table, author part
R3 = R0 + ["impact-map", "spec-bdd", "test-strategy", "tdd"]


class ExitGate(unittest.TestCase):
    def setUp(self):
        self.env = {"SKILLS_STATE_DIR": tempfile.mkdtemp(prefix="exit-gate-"), "PATH": os.environ.get("PATH", "")}
        os.environ.update(self.env)

    def agent(self, skills=(), did=("edit",), args=""):
        for name in skills:
            state.add_skill("s", "a", name, args)
        for kind in did:
            state.add("s", "a", kind)

    def stop(self, event="SubagentStop", agent="a", last="Done."):
        ev = {"hook_event_name": event, "session_id": "s", "last_assistant_message": last, "stop_hook_active": False}
        out = exit_gate.handle({**ev, "agent_id": agent} if agent else ev)
        if not out:
            return ""
        self.assertEqual(out["decision"], "block")
        return out["reason"]

    def test_the_missing_chain_is_listed_once(self):
        self.agent(["deliver-task", "tdd", "implement"], args="slow, risk R3")
        why = self.stop()
        for name in set(R3) - {"tdd", "implement"}:
            self.assertIn(name, why)
        listed = why.split(": ", 1)[1].split(".")[0].split(", ")
        self.assertEqual(set(listed), set(R3) - {"tdd", "implement"})  # nothing called, no review seat
        self.assertEqual(self.stop(), "")

    def test_the_block_asks_for_the_whole_report_again(self):
        # only the last message reaches whoever launched the agent: an answer about skills alone hid the report
        self.agent(["deliver-task"])
        why = self.stop()
        self.assertIn("repeat your whole final report in your last message", why)
        self.assertIn("with the lines about the skills at its end", why)
        self.assertIn("only your last message reaches whoever launched you", why)

    def test_the_risk_comes_from_the_call_or_from_the_report(self):
        self.agent(["deliver-task"])
        self.assertIn("impact-map", self.stop(last="Risk: R3. Done."))

    def test_without_a_risk_the_smallest_chain_is_asked(self):
        self.agent(["deliver-task"])
        why = self.stop()
        self.assertNotIn("impact-map", why)
        self.assertIn("task-intake", why)

    def test_a_complete_chain_passes_without_a_skills_used_line(self):
        self.agent(["deliver-task", *R3], args="R3")
        self.assertEqual(self.stop(), "")

    def test_third_party_names_count(self):
        self.agent(["deliver-task", *[s for s in R3 if s != "tdd"], "superpowers:test-driven-development"], args="R3")
        self.assertEqual(self.stop(), "")

    def test_fast_lane_owes_ship(self):
        self.agent(["fast-lane"])
        self.assertIn("ship", self.stop())

    def test_a_review_round_owes_only_its_own_chain(self):
        # deliver-task/references/review-round.md: no intake, no spec; the review is another agent's
        self.agent(["deliver-task"], args="slow lane: review round on #12, R3")
        self.assertEqual(self.stop(), "")

    def test_a_review_round_named_in_the_report(self):
        self.agent(["deliver-task"])
        self.assertEqual(self.stop(last="slow lane: review round on https://example.com/pull/12\nDone."), "")

    def test_an_author_released_without_an_entry_skill_hears_it(self):
        self.agent(["tdd"], did=("gave_up", "commit"))
        self.assertIn("deliver-task", self.stop())

    def test_a_reviewer_released_at_the_edit_is_not_blocked_at_the_stop(self):
        # review 2, finding 5: a mutation run in a clone outside the temp folders
        for n, skill in enumerate(("review", "secure-review", "post-wave-audit", "study")):
            state.add_skill("s", "v%d" % n, skill, "")
            state.add("s", "v%d" % n, "gave_up")
            state.add("s", "v%d" % n, "edit")
            self.assertEqual(self.stop(agent="v%d" % n), "", skill)

    def test_the_last_entry_skill_gives_the_lane(self):
        self.agent(["deliver-task", "fast-lane", "ship"])
        self.assertEqual(self.stop(), "")

    def test_an_author_with_a_house_entry_follows_the_house_chain(self):
        self.agent(["house-delivery"])
        self.assertEqual(self.stop(), "")

    def test_who_changed_nothing_is_never_blocked(self):
        for n, skills in enumerate((["review"], ["secure-review"], ["study"], [], ["deliver-task"])):
            for name in skills:
                state.add_skill("s", "r%d" % n, name, "R3")
            state.add("s", "r%d" % n, "denied", at=1)
            self.assertEqual(self.stop(agent="r%d" % n), "", skills)

    def test_the_main_session_is_never_blocked(self):
        state.add_skill("s", "main", "deliver-task", "R3")
        state.add("s", "main", "commit")
        self.assertEqual(self.stop(event="Stop", agent=None), "")
        self.assertEqual(self.stop(agent=None), "")

    def test_a_broken_event_passes(self):
        for raw in ("", "x", "[]", '{"hook_event_name": "SubagentStop"}'):
            r = subprocess.run([sys.executable, "-I", exit_gate.__file__], input=raw, capture_output=True, text=True,
                               env=self.env)
            self.assertEqual(r.returncode, 0)
            self.assertNotIn("decision", r.stdout)
            self.assertNotIn("Traceback", r.stderr)


# anchored: with a character of a regular expression the matcher finds its text anywhere in the name
ENTRY_TOOLS = ("^(Skill|Write|Edit|NotebookEdit|Bash|Agent|Task|SendMessage|Workflow|SendUserFile|Artifact"
               "|mcp__.*(draft|send|schedule|reply|forward|publish|upload).*)$")


class Settings(unittest.TestCase):
    def test_the_matcher_of_the_entry_gate_sees_every_tool_of_the_ready_card(self):
        # https://code.claude.com/docs/en/hooks: letters, digits, _ - , | and spaces are exact names; anything else is a
        # JavaScript regular expression that matches anywhere
        with open(os.path.join(ROOT, "skill-gate.example.json")) as f:
            rules = json.load(f)["ready"]
        for name in rules["dispatch"] + [p.replace("*", "x") for p in rules["deliver"]]:
            self.assertRegex(name, ENTRY_TOOLS)
        for name in ("TaskStop", "BashOutput", "MultiEdit", "Read", "mcp__chat__read_channel"):
            self.assertNotRegex(name, ENTRY_TOOLS)

    def test_the_example_wires_each_gate_and_nothing_on_stop(self):
        with open(os.path.join(ROOT, "settings.example.json")) as f:
            hooks = json.load(f)["hooks"]
        wired = {(ev, m.get("matcher", ""), re.search(r"(\w+\.py)", h["command"]).group(1))
                 for ev, ms in hooks.items() for m in ms for h in m["hooks"]}
        self.assertLessEqual({
            ("PreToolUse", ENTRY_TOOLS, "entry_gate.py"),
            ("PreToolUse", "Bash", "merge_gate.py"), ("UserPromptExpansion", "", "entry_gate.py"),
            ("SessionStart", "compact", "original_requests.py"), ("SubagentStop", "", "exit_gate.py"), ("SubagentStart", "", "skill_reminder.py"),
            ("UserPromptSubmit", "", "skill_reminder.py")}, wired)
        self.assertEqual({s for ev, _, s in wired if ev == "Stop"}, {"promise.py"})  # no gate of the chain holds the main session at its end
        # review 2, finding 1: a file that is not there must not stop every tool call
        gates = [h["command"] for ms in hooks.values() for m in ms for h in m["hooks"]
                 if not re.search("guard|prompt_log", h["command"])]
        self.assertEqual(len(gates), 8)
        for command in gates:
            r = subprocess.run(["sh", "-c", command], input="{}", capture_output=True, text=True,
                               env={"PATH": os.environ["PATH"], "HOME": "/nonexistent"})
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""), command)
        for _, _, script in wired:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, script)), script)


if __name__ == "__main__":
    unittest.main(verbosity=1)
