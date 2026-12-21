#!/usr/bin/env python3
"""ownership.py holds "one writer per file, per branch and per worktree" (plan-and-execute Step 5, item 2):
with --by <agent>=<branch>, a front that changes a file of another agent fails, however it changed it
(commit, uncommitted edit, new file, rename, delete). Without --by it says who changed the file was not
checked. A run that read no change is never clean (CONTRACT section 8a). Bad input exits 2.

Run: python3 -I core/workflow/plan-and-execute/tests/test_ownership.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(SKILL, "scripts", "ownership.py")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.test",
           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.test")


class Ownership(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="own-")
        self.repo = os.path.join(self.d, "repo")
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        for rel in ("src/invites/a.py", "src/invites/old.py", "src/web/b.py"):
            self.write(rel, "line one of %s\nline two\n" % rel)
        self.commit()
        self.base = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", "-b", "feat/b")
        self.owners = os.path.join(self.d, "owners.txt")
        with open(self.owners, "w", encoding="utf-8") as f:
            f.write("agentA src/invites/*\nagentB src/web/*\n")

    def git(self, *a):
        return subprocess.run(["git", "-C", self.repo, *a], check=True, capture_output=True, text=True, env=ENV).stdout

    def write(self, rel, text):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(text)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")

    def run_it(self, *a, owners=None):
        r = subprocess.run([sys.executable, "-I", SCRIPT, owners or self.owners, *a], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def front(self, by="agentB=feat/b"):
        return self.run_it("--worktree", self.repo, "--base", self.base, "--by", by)

    def assertForeign(self, res, path):
        self.assertEqual(res[0], 1, res[1])
        self.assertIn(f"{path}: changed on feat/b by agentB, who does not own it", res[1])

    def test_own_files_pass(self):
        self.write("src/web/b.py", "x\n")
        self.commit()
        code, out = self.front()
        self.assertEqual((code, out.splitlines()[-1]), (0, "OK"), out)

    def test_committed_edit_of_a_foreign_file_fails(self):
        self.write("src/invites/a.py", "x\n")
        self.commit()
        self.assertForeign(self.front(), "src/invites/a.py")

    def test_uncommitted_edit_of_a_foreign_file_fails(self):
        self.write("src/invites/a.py", "x\n")
        self.assertForeign(self.front(), "src/invites/a.py")

    def test_untracked_file_in_a_foreign_folder_fails(self):
        self.write("src/invites/new.py", "x\n")
        self.assertForeign(self.front(), "src/invites/new.py")

    def test_renaming_a_foreign_file_into_the_own_folder_fails(self):
        self.git("mv", "src/invites/old.py", "src/web/old.py")
        self.commit()
        self.assertForeign(self.front(), "src/invites/old.py")

    def test_without_by_the_last_line_says_who_changed_it_was_not_checked(self):
        self.write("src/invites/a.py", "x\n")
        self.commit()
        code, out = self.run_it("--worktree", self.repo, "--base", self.base)
        self.assertEqual(code, 0, out)
        self.assertIn("--by", out.splitlines()[-1])
        self.assertIn("not checked", out.splitlines()[-1])

    def test_a_run_that_read_no_change_is_not_clean(self):
        for res in (self.front(), self.run_it("--worktree", self.repo, "--base", self.base), self.run_it("--files")):
            self.assertEqual(res[0], 2, res[1])
            self.assertIn("not covered", res[1])

    def test_a_branch_with_no_change_is_not_covered_even_when_the_worktree_changed(self):
        self.write("src/web/b.py", "x\n")
        self.commit()
        code, out = self.front("agentB=main")
        self.assertEqual(code, 2, out)
        self.assertIn("not covered", out)

    def conductor(self):
        """The conductor's own checkout, still at the base."""
        wt = os.path.join(self.d, "conductor")
        self.git("worktree", "add", "-q", "--detach", wt, self.base)
        return self.run_it("--worktree", wt, "--base", self.base, "--by", "agentB=feat/b")

    def test_a_front_is_checked_from_a_worktree_that_has_no_change_of_its_own(self):
        self.write("src/invites/a.py", "x\n")
        self.commit()
        self.assertForeign(self.conductor(), "src/invites/a.py")

    def test_two_owners_of_a_file_changed_only_on_the_branch_fail(self):
        with open(self.owners, "a", encoding="utf-8") as f:
            f.write("agentA src/web/b.py\n")
        self.write("src/web/b.py", "x\n")
        self.commit()
        code, out = self.conductor()
        self.assertEqual(code, 1, out)
        self.assertIn("src/web/b.py: several owners agentA, agentB", out)

    def test_accented_path_matches_its_owner(self):
        self.write("src/web/ação.py", "x\n")
        code, out = self.front()
        self.assertEqual(code, 0, out)
        self.assertIn("src/web/ação.py", out)

    def test_bad_input_exits_2_without_traceback(self):
        bad = os.path.join(self.d, "bad.txt")
        with open(bad, "wb") as f:
            f.write(b"\xff\xfea\x00")
        self.write("src/web/b.py", "x\n")
        for res in (self.run_it("--files", "a", owners=bad), self.run_it("--files", "a", owners=bad + ".none"),
                    self.run_it("--worktree", self.repo, "--base", "nope"), self.front("agentB=no-such-branch")):
            self.assertEqual(res[0], 2, res[1])
            self.assertNotIn("Traceback", res[1])

    def test_every_command_the_skill_writes_names_the_agent_and_branch(self):
        for rel in ("SKILL.md", os.path.join("references", "parallel-agents.md")):
            text = open(os.path.join(SKILL, rel), encoding="utf-8").read()
            runs = [c for c in text.split("`") if "scripts/ownership.py" in c]
            self.assertTrue(runs, rel)
            for c in runs:
                self.assertIn("--by <agent>=<branch>", c, rel)


if __name__ == "__main__":
    unittest.main()
