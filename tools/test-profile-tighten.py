#!/usr/bin/env python3
"""Tests of tools/profile-tighten.py (CONTRACT section 2: a project profile may only tighten).

Expected values come from CONTRACT section 2, not from the script: more human OK points is tighter, a
smaller cap is tighter, a switch from forbidden to allowed is looser.

Run: python3 -I tools/test-profile-tighten.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "profile-tighten.py")
BASE = """# base
```yaml
human_ok: [spec, push, pr, merge_r3, destructive]
limits: {local_subagents: 2, remote_agents: 0, open_prs_max: 5}
finish_line: {max_rounds: 6}
commit: {ai_marks: forbidden}
pr: {stacking: false, text_verifier: true}
knowledge: {write: ask}
status: {forbidden_words: [done, almost]}
```
"""


def run(base, project):
    d = tempfile.mkdtemp(prefix="tighten-")
    paths = []
    for name, text in (("base.md", base), ("project.md", project)):
        p = os.path.join(d, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        paths.append(p)
    r = subprocess.run([sys.executable, "-I", SCRIPT, *paths], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Tighten(unittest.TestCase):
    def test_same_profile_passes(self):
        self.assertEqual(run(BASE, BASE)[0], 0)

    def test_tighter_profile_passes(self):
        text = BASE.replace("[spec, push, pr, merge_r3, destructive]", "[spec, push, pr, merge_r3, destructive, deploy]") \
                   .replace("local_subagents: 2", "local_subagents: 1").replace("max_rounds: 6", "max_rounds: 3") \
                   .replace("[done, almost]", "[done, almost, soon]")
        code, out = run(BASE, text)
        self.assertEqual(code, 0, out)

    def test_dropping_a_human_ok_point_is_refused(self):
        code, out = run(BASE, BASE.replace("push, ", ""))
        self.assertEqual(code, 1, out)
        self.assertIn("human_ok", out)
        self.assertIn("push", out)

    def test_raising_a_cap_is_refused(self):
        for old, new, key in (("local_subagents: 2", "local_subagents: 6", "limits.local_subagents"),
                              ("remote_agents: 0", "remote_agents: 2", "limits.remote_agents"),
                              ("max_rounds: 6", "max_rounds: 20", "finish_line.max_rounds")):
            code, out = run(BASE, BASE.replace(old, new))
            self.assertEqual(code, 1, (key, out))
            self.assertIn(key, out)

    def test_switching_a_guard_off_is_refused(self):
        for old, new, key in (("ai_marks: forbidden", "ai_marks: required", "commit.ai_marks"),
                              ("stacking: false", "stacking: true", "pr.stacking"),
                              ("text_verifier: true", "text_verifier: false", "pr.text_verifier"),
                              ("write: ask", "write: auto", "knowledge.write")):
            code, out = run(BASE, BASE.replace(old, new))
            self.assertEqual(code, 1, (key, out))
            self.assertIn(key, out)

    def test_dropping_a_forbidden_word_is_refused(self):
        code, out = run(BASE, BASE.replace("[done, almost]", "[done]"))
        self.assertEqual(code, 1, out)
        self.assertIn("status.forbidden_words", out)

    def test_a_field_absent_in_the_project_inherits_the_base(self):
        code, out = run(BASE, "```yaml\nproject: {name: app}\n```\n")
        self.assertEqual(code, 0, out)

    def test_repository_profiles_only_tighten_the_template(self):
        template = os.path.join(os.path.dirname(HERE), "profiles", "_template", "profile.md")
        example = os.path.join(os.path.dirname(HERE), "profiles", "example", "profile.md")
        r = subprocess.run([sys.executable, "-I", SCRIPT, template, example], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_bad_input_is_usage_error_not_traceback(self):
        r = subprocess.run([sys.executable, "-I", SCRIPT, "/nonexistent/a.md", "/nonexistent/b.md"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)
        d = tempfile.mkdtemp(prefix="tighten-")
        p = os.path.join(d, "no-yaml.md")
        open(p, "w").write("# no block\n")
        r = subprocess.run([sys.executable, "-I", SCRIPT, p, p], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
