"""Tests of scripts/bisect-tags.sh on a throwaway repository: a first bad commit is named only when
git bisect converged (references/bisect.md: exit 125 means "cannot test", never "bad").

Run: python3 -I core/quality/debugging/tests/test_bisect_tags.py
"""
import os
import re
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


def tagged(states):
    """repo() with a tag v1.0.<i> on each commit."""
    d, shas = repo(states)
    for i, sha in enumerate(shas):
        subprocess.run(["git", "-C", d, "tag", f"v1.0.{i}", sha], check=True, env=ENV)
    return d, shas


def bisect(d, good, bad):
    r = subprocess.run(["bash", BISECT, "--test", 'exit "$(cat state.txt)"', "--good", good, "--bad", bad],
                       cwd=d, capture_output=True, text=True, env=ENV)
    return r.returncode, r.stdout + r.stderr


class BisectTags(unittest.TestCase):
    def test_no_temporary_folder_stops_before_the_worktree(self):
        d, shas = tagged([0, 1])
        r = subprocess.run(["bash", BISECT, "--test", "exit $(cat state.txt)"], cwd=d, capture_output=True, text=True,
                           env=dict(ENV, TMPDIR=os.path.join(d, "gone")))
        self.assertEqual((r.returncode, r.stdout), (2, ""), r.stderr)
        self.assertIn("no temporary folder", r.stderr)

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

    def test_git_that_quotes_the_term_still_converges(self):
        # newer git prints "<sha> is the first 'bad' commit" (CI runner); older git has no quotes
        shim = tempfile.mkdtemp(prefix="bisect-git-")
        real = subprocess.run(["sh", "-c", "command -v git"], capture_output=True, text=True).stdout.strip()
        with open(os.path.join(shim, "git"), "w") as f:
            f.write(f"""#!/bin/sh
case "$*" in *"bisect run"*) {real} "$@" > "$0.out" 2>&1; rc=$?
  sed "s/first bad commit/first 'bad' commit/" "$0.out"; exit $rc ;; esac
exec {real} "$@"
""")
        os.chmod(os.path.join(shim, "git"), 0o755)
        d, s = repo([0, 1, 1])
        r = subprocess.run(["bash", BISECT, "--test", 'exit "$(cat state.txt)"', "--good", s[0], "--bad", s[2]],
                           cwd=d, capture_output=True, text=True,
                           env=dict(ENV, PATH=shim + os.pathsep + ENV.get("PATH", "")))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("first bad commit: " + s[1][:7], r.stdout)

    def test_usage_errors_exit_2_with_a_message(self):
        d, _ = repo([0, 1])
        for args, words in ((["--test"], "missing value for --test"),
                            (["--test", "false", "--max-tags"], "missing value for --max-tags"),
                            (["--test", "false", "--max-tags", "abc"], "--max-tags must be a positive integer"),
                            (["--test", "false", "--max-tags", "0"], "--max-tags must be a positive integer")):
            with self.subTest(args=args):
                r = subprocess.run(["bash", BISECT, *args], cwd=d, capture_output=True, text=True, env=ENV)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn(words, r.stderr)
                self.assertNotIn("worktree:", r.stdout)  # refused before the worktree exists

    def test_every_tag_bad_shows_why_and_where_the_log_is(self):
        # the new test is not committed: it fails at every ref by a missing module, not by the bug
        d, _ = tagged([0, 1, 1])
        os.mkdir(os.path.join(d, "tests"))
        with open(os.path.join(d, "tests", "test_new.py"), "w") as f:
            f.write("import unittest\n")
        r = subprocess.run(["bash", BISECT, "--test", "python3 -m unittest tests.test_new", "--pattern", "v*"],
                           cwd=d, capture_output=True, text=True, env=ENV)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("No module named", r.stdout)       # the output at --bad is shown, not only its exit code
        self.assertIn("missing at the old commits", r.stdout)
        log = re.search(r"test output: (\S+)", r.stdout)
        self.assertTrue(log and os.path.isfile(log.group(1)), r.stdout)

    def test_a_command_that_rewrites_a_tracked_file_does_not_block_the_next_checkout(self):
        # an install that rewrites the lockfile, a build that leaves an untracked file
        d, s = tagged([0, 0, 1, 1])
        r = subprocess.run(["bash", BISECT, "--test", 'c="$(cat state.txt)"; echo x > n.txt; echo x > new.txt; exit "$c"',
                            "--pattern", "v*"], cwd=d, capture_output=True, text=True, env=ENV)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("| skip |", r.stdout)
        self.assertIn("first bad commit: " + s[2][:7], r.stdout)

    def test_the_wrapper_of_the_reference_finds_the_commit_with_an_uncommitted_test(self):
        # references/bisect.md step 1, run as written: the new test exists in no commit
        doc = open(os.path.join(HERE, "references", "bisect.md"), encoding="utf-8").read()
        wrapper = re.search(r"### 1\..*?```bash\n(.*?)```", doc, re.S).group(1)
        d, s = tagged([0, 0, 1, 1])
        out = tempfile.mkdtemp(prefix="bisect-out-")
        with open(os.path.join(out, "test_new.py"), "w") as f:
            f.write("import unittest\n\n\nclass T(unittest.TestCase):\n    def test_state(self):\n"
                    "        self.assertEqual(open('state.txt').read(), '0')\n")
        for k, v in {"<install from the lockfile>": "true", "<build command>": "true",
                     "<folder of the new test>": "tests/unit", "/abs/path/<new test file>": os.path.join(out, "test_new.py"),
                     "<run the single test>": "python3 -m unittest discover -s tests/unit"}.items():
            self.assertIn(k, wrapper)
            wrapper = wrapper.replace(k, v)
        sh = os.path.join(out, "repro.sh")
        with open(sh, "w") as f:
            f.write(wrapper)
        r = subprocess.run(["bash", BISECT, "--test", "bash " + sh, "--pattern", "v*"], cwd=d, capture_output=True,
                           text=True, env=ENV)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("first bad commit: " + s[2][:7], r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
