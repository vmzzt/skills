"""No core text teaches `git stash`: implement forbids it for parallel subagents (the stash is shared by
every worktree of a clone), so a reference that shows a stash recipe contradicts the rule.

Source: core/workflow/implement/SKILL.md, section on parallel subagents ("never use `git stash`").

Run: python3 -I core/workflow/plan-and-execute/tests/test_no_stash.py
"""
import os
import re
import unittest

CORE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


class NoStashRecipe(unittest.TestCase):
    def test_no_core_text_runs_a_stash_command(self):
        bad = []
        for dp, _, fs in os.walk(CORE):
            for f in fs:
                if f.endswith(".md"):
                    path = os.path.join(dp, f)
                    for n, line in enumerate(open(path, encoding="utf-8"), 1):
                        if re.search(r"git stash (push|save|apply|pop|drop|list|show|branch)\b", line):
                            bad.append(f"{os.path.relpath(path, CORE)}:{n}")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
