"""Tests of harness/entry_hook.py: the UserPromptSubmit and SubagentStart hook that tells the agent to
open each new task with its entry skill.

Sources: the request of the owner (21/12: "first action: invoke the entry skill (deliver-task, or
fast-lane if small, or study for read-only) via the Skill tool; it decides the lane and the chain";
short text, always-loaded budget); https://code.claude.com/docs/en/hooks.md (UserPromptSubmit and
SubagentStart add context through hookSpecificOutput.additionalContext; SubagentStart cannot block).

Run: python3 -I harness/tests/test_entry_hook.py
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, "entry_hook.py")
SETTINGS = os.path.join(ROOT, "settings.example.json")
BUDGET = 400  # characters of injected text (always-loaded budget)


def run(data):
    raw = data if isinstance(data, str) else json.dumps(data)
    return subprocess.run([sys.executable, "-I", HOOK], input=raw, capture_output=True, text=True)


class EntryHook(unittest.TestCase):
    def ctx(self, event):
        r = run(event)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        spec = out["hookSpecificOutput"]
        self.assertEqual(spec["hookEventName"], event["hook_event_name"])
        return spec["additionalContext"]

    def test_prompt_and_subagent_start(self):
        prompt = {"hook_event_name": "UserPromptSubmit", "session_id": "s-1", "prompt": "fix the login bug",
                  "cwd": "/w", "transcript_path": "/x/s-1.jsonl"}
        start = {"hook_event_name": "SubagentStart", "session_id": "s-1", "agent_id": "agent-a1",
                 "agent_type": "general-purpose", "cwd": "/w", "transcript_path": "/x/s-1.jsonl"}
        for event, seat_src in ((prompt, "s-1/"), (start, "s-1/a1")):
            text = self.ctx(event)
            self.assertLess(len(text), BUDGET, text)
            for word in ("Skill tool", "deliver-task", "fast-lane", "study"):
                self.assertIn(word, text)
            # the seat id ties a review comment to this transcript (sha256 of "<session>/<agent>")
            seat = hashlib.sha256(seat_src.encode()).hexdigest()[:12]
            self.assertIn("seat: " + seat, text)

    def test_slash_command_prompt_gets_only_the_seat(self):
        # a typed /skill is already the skill mechanism; the entry line would be noise
        text = self.ctx({"hook_event_name": "UserPromptSubmit", "session_id": "s-2", "prompt": "/deliver-task x"})
        self.assertNotIn("deliver-task", text)
        self.assertTrue(re.search(r"seat: [0-9a-f]{12}", text))

    def test_malformed(self):
        for raw in ("not json", "[1]", json.dumps({"hook_event_name": "Stop"}), json.dumps({"prompt": "x"})):
            r = run(raw)
            self.assertEqual(r.returncode, 0, raw)
            self.assertEqual(r.stdout, "", raw)
            self.assertNotIn("Traceback", r.stderr)

    def test_settings_example(self):
        with open(SETTINGS) as f:
            hooks = json.load(f)["hooks"]
        def commands(event):
            return " ".join(h["command"] for m in hooks.get(event, []) for h in m["hooks"])
        self.assertIn("entry_hook.py", commands("UserPromptSubmit"))
        self.assertIn("entry_hook.py", commands("SubagentStart"))
        self.assertIn("exit_hook.py", commands("Stop"))
        self.assertIn("exit_hook.py", commands("SubagentStop"))
        self.assertIn("guard.py", commands("PreToolUse"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
