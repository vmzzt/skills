#!/usr/bin/env python3
"""Tests of scripts/patch_id_check.py: a verdict is bound to the patch (`git patch-id`), not to a SHA.

Expected values come from the rule, not from the script: a rebase that moves the commits without
changing the diff keeps the verdict; any change of the diff voids it; a change only in paths the
profile lists as tests, docs or lint config keeps the verdict on the code but asks for fresh checks
on that delta (exit 3). A usage error exits 2 with a short message, never a traceback.

Run: python3 -I core/workflow/ship-wave/tests/test_patch_id_check.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "patch_id_check.py")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
           GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")


def git(wt, *args):
    return subprocess.run(["git", "-C", wt, *args], check=True, capture_output=True, text=True, env=ENV).stdout.strip()


def write(wt, name, text):
    p = os.path.join(wt, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


def commit(wt, msg):
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", msg)
    return git(wt, "rev-parse", "HEAD")


def run(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True, env=ENV)
    return r.returncode, r.stdout + r.stderr


class PatchId(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.wt = self.t.name
        git(self.wt, "init", "-q", "-b", "main")
        write(self.wt, "app.py", "a = 1\n" * 3 + "b = 2\n" * 3)
        write(self.wt, "other.txt", "x\n")
        self.base = commit(self.wt, "base")
        git(self.wt, "checkout", "-q", "-b", "feat")
        write(self.wt, "app.py", "a = 1\n" * 3 + "b = 3\n" * 3)
        self.v_sha = commit(self.wt, "change")
        code, out = run("id", self.wt, "main", "--except", "tests/**")
        self.assertEqual(code, 0, out)
        self.pid, self.code_id = out.split()[:2]

    def tearDown(self):
        self.t.cleanup()

    def advance_main_and_rebase(self):
        git(self.wt, "checkout", "-q", "main")
        write(self.wt, "other.txt", "x\ny\n")
        commit(self.wt, "main moves")
        git(self.wt, "checkout", "-q", "feat")
        git(self.wt, "rebase", "-q", "main")

    def test_id_is_stable_and_not_the_sha(self):
        code, out = run("id", self.wt, "main", "--except", "tests/**")
        self.assertEqual((code, out.split()[:2]), (0, [self.pid, self.code_id]))
        self.assertEqual(self.pid, self.code_id)  # nothing under tests/ yet
        self.assertNotIn(self.v_sha, out)

    def test_rebase_without_diff_change_keeps_the_verdict(self):
        self.advance_main_and_rebase()
        self.assertNotEqual(git(self.wt, "rev-parse", "HEAD"), self.v_sha)
        code, out = run("check", self.wt, "main", "--patch-id", self.pid)
        self.assertEqual(code, 0, out)
        self.assertIn("same patch", out)

    def test_any_diff_change_voids_the_verdict(self):
        write(self.wt, "app.py", "a = 1\n" * 3 + "b = 4\n" * 3)
        commit(self.wt, "more")
        code, out = run("check", self.wt, "main", "--patch-id", self.pid)
        self.assertEqual(code, 1, out)
        self.assertIn("stale", out)

    def test_only_ignored_paths_changed_asks_for_checks_on_the_delta(self):
        write(self.wt, "tests/test_app.py", "assert True\n")
        commit(self.wt, "add test")
        code, out = run("check", self.wt, "main", "--patch-id", self.pid, "--code-id", self.code_id,
                        "--except", "tests/**")
        self.assertEqual(code, 3, out)
        self.assertIn("fresh checks", out)

    def test_ignored_globs_do_not_hide_a_code_change(self):
        write(self.wt, "tests/test_app.py", "assert True\n")
        write(self.wt, "app.py", "a = 9\n")
        commit(self.wt, "code and test")
        code, out = run("check", self.wt, "main", "--patch-id", self.pid, "--code-id", self.code_id,
                        "--except", "tests/**")
        self.assertEqual(code, 1, out)

    def test_indentation_only_change_voids_the_verdict(self):
        # issue 103: git patch-id ignores white space, so taking a line out of an `if` kept the verdict
        write(self.wt, "app.py", "if u.admin:\n    delete_all()\n")
        commit(self.wt, "guarded")
        code, out = run("id", self.wt, "main")
        guarded = out.split()[0]
        write(self.wt, "app.py", "if u.admin:\ndelete_all()\n")
        commit(self.wt, "dedent")
        code, out = run("check", self.wt, "main", "--patch-id", guarded)
        self.assertEqual(code, 1, out)
        self.assertIn("stale", out)

    def test_except_takes_one_glob_per_option_and_says_so(self):
        code, out = run("id", "--help")
        self.assertIn("[--except GLOB]...", " ".join(out.split()))
        code, out = run("id", self.wt, "main", "--except", "tests/**", "--except", "docs/**")
        self.assertEqual(code, 0, out)

    def test_empty_patch_is_a_usage_error(self):
        code, out = run("id", self.wt, "feat")
        self.assertEqual(code, 2, out)
        self.assertNotIn("Traceback", out)

    def test_bad_repo_or_ref_is_a_usage_error(self):
        for args in (("id", "/nonexistent", "main"), ("id", self.wt, "no-such-ref"),
                     ("check", self.wt, "main"), ("nope",)):
            code, out = run(*args)
            self.assertEqual(code, 2, (args, out))
            self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
