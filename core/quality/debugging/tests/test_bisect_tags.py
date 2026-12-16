"""Tests of scripts/bisect-tags.sh on a throwaway repository: a first bad commit is named only when
git bisect converged (references/bisect.md: exit 125 means "cannot test", never "bad").

Run: python3 -I core/quality/debugging/tests/test_bisect_tags.py
"""
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BISECT = os.path.join(HERE, "scripts", "bisect-tags.sh")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.test", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.test", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


def repo(states):
    """One commit per state; state.txt holds the exit code the test command returns there."""
    d = tempfile.mkdtemp(prefix="bisect-")

    def git(*a):
        subprocess.run(["git", "-C", d, *a], check=True, capture_output=True, env=ENV)
    git("init", "-q")
    shas = []
    for i, code in enumerate(states):
        with open(os.path.join(d, "state.txt"), "w") as f:
            f.write(str(code))
        with open(os.path.join(d, "n.txt"), "w") as f:
            f.write(str(i))
        git("add", "state.txt", "n.txt")
        git("commit", "-qm", f"c{i}")
        shas.append(subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True,
                                   env=ENV).stdout.strip())
    return d, shas


def bisect(d, good, bad):
    r = subprocess.run(["bash", BISECT, "--test", 'exit "$(cat state.txt)"', "--good", good, "--bad", bad],
                       cwd=d, capture_output=True, text=True, env=ENV)
    return r.returncode, r.stdout + r.stderr


class BisectTags(unittest.TestCase):
    def test_converged_bisect_names_the_first_bad_commit(self):
        d, s = repo([0, 1, 1])
        code, out = bisect(d, s[0], s[2])
        self.assertEqual(code, 0, out)
        self.assertIn("first bad commit: " + s[1][:7], out)

    def test_only_skipped_candidates_is_inconclusive(self):
        d, s = repo([0, 125, 1])  # B cannot be built: the first bad is B or C, git cannot tell
        code, out = bisect(d, s[0], s[2])
        self.assertNotEqual(code, 0, out)
        self.assertNotIn("first bad commit:", out)
        self.assertIn("did not converge", out)

    def test_bad_end_that_cannot_be_tested_is_refused(self):
        # bisect needs the bug observed at --bad: 125 there means "cannot test", never "bad"
        d, s = repo([0, 0, 125])
        code, out = bisect(d, s[0], s[2])
        self.assertNotEqual(code, 0, out)
        self.assertNotIn("first bad commit:", out)
        self.assertIn("ABORT", out)

    def test_good_end_is_run_and_must_pass(self):
        d, s = repo([1, 1, 1])  # the "good" ref already fails: the bug is older than it
        code, out = bisect(d, s[0], s[2])
        self.assertNotEqual(code, 0, out)
        self.assertNotIn("first bad commit:", out)
        self.assertIn("ABORT", out)

    def test_a_test_that_cannot_run_at_bad_is_not_the_bug(self):
        # 127: the command was not found, 126: not executable; the bug was never observed there
        for missing in (127, 126):
            with self.subTest(code=missing):
                d, s = repo([0, 0, missing])
                code, out = bisect(d, s[0], s[2])
                self.assertEqual(code, 1, out)
                self.assertIn("ABORT", out)
                self.assertNotIn("first bad commit:", out)

    def test_a_ref_that_cannot_be_checked_out_is_skip_never_bad(self):
        d, s = repo([0, 1])
        r = subprocess.run(["bash", BISECT, "--test", 'exit "$(cat state.txt)"', "--good", "no-such-ref-x",
                            "--bad", s[1]], cwd=d, capture_output=True, text=True, env=ENV)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("first bad commit:", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
