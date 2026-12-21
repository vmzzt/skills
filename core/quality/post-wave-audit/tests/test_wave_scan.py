"""Tests of scripts/wave_scan.py: the list of merges of an integrated range and the files that more
than one merge touched (the places where PR-by-PR review cannot see an interaction).

Expected values come from the rule of the skill (SKILL.md Step 1), built from a throwaway repo.

Run: python3 -I core/quality/post-wave-audit/tests/test_wave_scan.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN = os.path.join(HERE, "scripts", "wave_scan.py")
ID = ["-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false"]


def git(repo, *args):
    return subprocess.run(["git", *ID, "-C", repo, *args], capture_output=True, text=True, check=True).stdout.strip()


def commit(repo, subject, files):
    for name, text in files.items():
        p = os.path.join(repo, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", subject)


def scan(repo, *args):
    return subprocess.run([sys.executable, "-I", SCAN, "--repo", repo, *args], capture_output=True, text=True)


class WaveScan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = tempfile.mkdtemp(prefix="wave-scan-")
        git(cls.repo, "init", "-q", "-b", "main")
        commit(cls.repo, "chore: start", {"README.md": "x"})
        cls.base = git(cls.repo, "rev-parse", "HEAD")
        commit(cls.repo, "feat: add retry (#11)", {"src/http.py": "a", "CHANGELOG.md": "a"})
        commit(cls.repo, "feat: add timeout (#12)", {"src/http.py": "b", "db/migrations/001.sql": "c"})
        commit(cls.repo, "fix: other thing (#13)", {"src/other.py": "d"})
        commit(cls.repo, 'Revert "feat: add timeout (#12)" (#14)', {"src/http.py": "e"})

    def test_lists_every_merge_with_its_pr_number(self):
        r = scan(self.repo, "--base", self.base, "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual([m["pr"] for m in data["merges"]], ["11", "12", "13", "14"])

    def test_file_touched_by_two_merges_is_listed_with_both_prs(self):
        data = json.loads(scan(self.repo, "--base", self.base, "--json").stdout)
        self.assertEqual(sorted(data["shared"]["src/http.py"]), ["11", "12", "14"])
        self.assertNotIn("src/other.py", data["shared"])

    def test_revert_schema_and_changelog_are_flagged(self):
        data = json.loads(scan(self.repo, "--base", self.base, "--json").stdout)
        self.assertEqual(data["reverts"], ["14"])
        self.assertIn("db/migrations/001.sql", data["sensitive"])
        self.assertEqual(data["changelog_prs"], ["11"])

    def test_batch_over_three_says_the_audit_is_mandatory(self):
        out = scan(self.repo, "--base", self.base).stdout
        self.assertIn("audit mandatory before push", out)
        self.assertIn("src/http.py: #11 #12 #14", out)

    def test_batch_of_three_or_less_does_not_say_mandatory(self):
        mid = git(self.repo, "rev-parse", "HEAD~1")
        out = scan(self.repo, "--base", git(self.repo, "rev-parse", "HEAD~3"), "--head", mid).stdout
        self.assertNotIn("mandatory", out)

    def test_bad_ref_is_a_usage_error_not_a_traceback(self):
        r = scan(self.repo, "--base", "no-such-ref")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("no-such-ref", r.stderr)

    def test_missing_base_is_a_usage_error(self):
        r = scan(self.repo)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
