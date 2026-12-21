"""Tests of harness/skill_reminder.py. Source: the owner's conductor (21/12): UserPromptSubmit and
SubagentStart inject only a short reminder, up to 400 characters, and never block.

Run: python3 -I harness/tests/test_skill_reminder.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skill_reminder.py")


def run(raw, **env):
    return subprocess.run([sys.executable, "-I", HOOK], input=raw, capture_output=True, text=True,
                          env={"PATH": os.environ.get("PATH", ""), **env})


class Reminder(unittest.TestCase):
    def test_both_events_get_the_short_text(self):
        for event in ("UserPromptSubmit", "SubagentStart"):
            # a prompt that opens with a path is a task like any other
            r = run(json.dumps({"hook_event_name": event, "session_id": "s", "prompt": "/srv/example/a.py is broken"}))
            spec = json.loads(r.stdout)["hookSpecificOutput"]
            self.assertEqual(spec["hookEventName"], event)
            self.assertLessEqual(len(spec["additionalContext"]), 400)
            for name in ("Skill tool", "deliver-task", "fast-lane", "study", "review"):
                self.assertIn(name, spec["additionalContext"])

    def prompt(self, text):
        return run(json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "s", "prompt": text})).stdout

    def test_an_automatic_notice_is_no_new_task(self):
        # the first two forms were captured from the event of a real session (CLI 2.1.354)
        for notice in ("<task-notification>\n<task-id>b1</task-id>", '<agent-message from="a1">\nhello\n</agent-message>',
                       '<cross-session-message from="uds:/run/x">\nhello', "[SYSTEM NOTIFICATION - NOT USER INPUT]\nx",
                       'Another Claude session sent a message:\n<agent-message from="a1">', "\n <task-notification>\nx"):
            self.assertEqual(self.prompt(notice), "", notice)

    def test_a_request_of_a_person_gets_the_reminder(self):
        for text in ("fix the login bug", "why did <task-notification> show up twice?", "<b>bold</b> is broken",
                     "Another Claude session is slow, look at it", ""):
            self.assertIn("additionalContext", self.prompt(text), text)

    def test_nothing_else_prints_and_nothing_fails(self):
        for raw in ("", "x", "[]", '{"hook_event_name": "Stop"}'):
            r = run(raw)
            self.assertEqual(r.returncode, 0, raw)
            self.assertNotIn("additionalContext", r.stdout)
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            f.write('{"folders": [{"path": "/srv/example/house", "ignore": true}]}')
            f.flush()
            for cwd, silent in (("/srv/example/house/app", True), ("/srv/example/other", False)):
                r = run(json.dumps({"hook_event_name": "SubagentStart", "cwd": cwd}), SKILLS_GATE_CONFIG=f.name)
                self.assertEqual(r.stdout == "", silent, cwd)
        # review 3 of PR 111: a worktree outside the ignored folder follows its repository
        with tempfile.TemporaryDirectory() as work:
            work = os.path.realpath(work)
            with open(work + "/gate.json", "w") as f:
                json.dump({"folders": [{"path": work + "/house", "ignore": True}]}, f)
            for owner, silent in (("house", True), ("mine", False)):
                os.makedirs(work + "/tree-" + owner)
                with open(work + "/tree-" + owner + "/.git", "w") as f:
                    f.write("gitdir: %s/%s/app/.git/worktrees/x\n" % (work, owner))
                r = run(json.dumps({"hook_event_name": "UserPromptSubmit", "cwd": work + "/tree-" + owner}),
                        SKILLS_GATE_CONFIG=work + "/gate.json", SKILLS_GATE_TEMP=work + "/temp")
                self.assertEqual(r.stdout == "", silent, owner)
        r = run('{"hook_event_name": "SubagentStart"}', SKILLS_GATE="off")
        self.assertEqual(r.stdout, "")


if __name__ == "__main__":
    unittest.main(verbosity=1)
