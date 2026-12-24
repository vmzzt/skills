"""Tests of harness/prompt_log.py: the UserPromptSubmit hook that records what the owner asked.

Rules under test (issue: capture by hook, re-anchor after a compaction): the request is written by the
hook, not by the agent; secrets are removed before it is written; the file is private and outside the
repository; the hook never blocks or breaks a prompt (always exit 0, no output on stdout, because
UserPromptSubmit adds stdout to the context); a long prompt is cut.

Run: python3 -I harness/tests/test_prompt_log.py
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "prompt_log.py")


def run(event, state, raw=None):
    env = {"PATH": os.environ.get("PATH", ""), "SKILLS_STATE_DIR": state}
    data = raw if raw is not None else json.dumps(event)
    return subprocess.run([sys.executable, "-I", HOOK], input=data, capture_output=True, text=True, env=env)


def event(prompt, session="abc-123"):
    return {"hook_event_name": "UserPromptSubmit", "session_id": session, "prompt": prompt, "cwd": "/work/app"}


class PromptLog(unittest.TestCase):
    def setUp(self):
        self.state = tempfile.mkdtemp(prefix="prompt-log-")

    def log(self, session="abc-123"):
        with open(os.path.join(self.state, "prompts-" + session + ".md"), encoding="utf-8") as f:
            return f.read()

    def test_the_request_is_appended_and_nothing_goes_to_stdout(self):
        r = run(event("Do not touch the billing module."), self.state)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        run(event("Also keep the old API."), self.state)
        text = self.log()
        self.assertIn("Do not touch the billing module.", text)
        self.assertIn("Also keep the old API.", text)
        self.assertLess(text.index("billing"), text.index("old API"))

    def test_a_limit_about_a_secret_keeps_its_words(self):
        for limit in ("Sobre a senha: nunca apague o cofre antigo.", "About the token: do not publish the package."):
            run(event(limit), self.state)
            self.assertIn(limit, self.log())

    def test_secrets_are_removed_before_writing(self):
        secrets = ["ghp_" + "a" * 36, "sk-" + "b" * 40, "AKIA" + "C" * 16, "Bearer " + "d" * 30 + "xyz",
                   "password=hunter2secret", "-----BEGIN PRIVATE KEY-----"]
        run(event("thanks, use these: " + " ".join(secrets)), self.state)
        text = self.log()
        for s in secrets:
            self.assertNotIn(s.split("=")[-1] if "=" in s else s, text)
        self.assertIn("<REDACTED>", text)
        self.assertIn("thanks", text)

    def test_file_is_private(self):
        run(event("x"), self.state)
        mode = stat.S_IMODE(os.stat(os.path.join(self.state, "prompts-abc-123.md")).st_mode)
        self.assertEqual(mode, 0o600)

    def test_a_long_prompt_is_cut_and_says_so(self):
        run(event("a" * 20000), self.state)
        text = self.log()
        self.assertLess(len(text), 6000)
        self.assertIn("[cut", text)

    def test_session_id_cannot_escape_the_state_folder(self):
        r = run(event("x", session="../../etc/evil"), self.state)
        self.assertEqual(r.returncode, 0)
        self.assertEqual([f for f in os.listdir(self.state) if f.startswith("prompts-")] != [], True)
        for name in os.listdir(self.state):
            self.assertNotIn("/", name)

    def test_unreadable_event_never_breaks_the_prompt(self):
        for raw in ("", "not json", "[]", json.dumps({"prompt": 5}), json.dumps({"session_id": "s"})):
            r = run(None, self.state, raw=raw)
            self.assertEqual((r.returncode, r.stdout), (0, ""), raw)

    def test_unwritable_state_folder_never_breaks_the_prompt(self):
        r = run(event("x"), "/proc/definitely/not/writable")
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
