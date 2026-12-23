#!/usr/bin/env python3
"""review_record.py: a verdict recorded with a patch id survives a rebase (new diff hash, same patch)
and dies when the patch changes. The script computes the current patch id itself (--repo, --base):
an id typed by the caller proves nothing. Rule: review Step 3 and ship-wave `patch_id_check.py`.

Run: python3 -I core/workflow/review/tests/test_review_record_patch.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "review_record.py")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
           GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")


def run(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True, env=ENV)
    return r.returncode, r.stdout + r.stderr


def git(wt, *args):
    return subprocess.run(["git", "-C", wt, *args], check=True, capture_output=True, text=True, env=ENV).stdout.strip()


def write(wt, name, text):
    with open(os.path.join(wt, name), "wb") as f:
        f.write(text if isinstance(text, bytes) else text.encode("utf-8"))


def commit(wt, name, text, msg):
    write(wt, name, text)
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", msg)


class PatchBound(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.t.name, "records")
        self.wt = os.path.join(self.t.name, "wt")
        os.mkdir(self.wt)
        git(self.wt, "init", "-q", "-b", "main")
        commit(self.wt, "app.py", "a = 1\n" * 3, "base")
        commit(self.wt, "other.txt", "x\n", "base2")
        git(self.wt, "checkout", "-q", "-b", "feat")
        commit(self.wt, "app.py", "a = 1\n" * 3 + "b = 2\n", "change")
        self.pid = self.current_id()

    def tearDown(self):
        self.t.cleanup()

    def current_id(self):
        script = os.path.join(os.path.dirname(SCRIPT), "..", "..", "ship-wave", "scripts", "patch_id_check.py")
        r = subprocess.run([sys.executable, "-I", script, "id", self.wt, "main"], capture_output=True, text=True, env=ENV)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.split()[0]

    def rec(self, **kw):
        a = ["record", "--hash", kw.get("hash", "h1"), "--verdict", kw.get("verdict", "merge"),
             "--round", "1", "--risk", "R1"]
        if "patch" in kw:
            a += ["--patch-id", kw["patch"]]
        return run(self.d, *a)

    def check(self, h, *extra):
        return run(self.d, "check", "--hash", h, *extra)

    def with_repo(self, pid):
        return ["--patch-id", pid, "--repo", self.wt, "--base", "main"]

    def test_rebase_same_patch_keeps_the_verdict(self):
        self.assertEqual(self.rec(patch=self.pid)[0], 0)
        git(self.wt, "checkout", "-q", "main")
        commit(self.wt, "other.txt", "x\ny\n", "main moves")
        git(self.wt, "checkout", "-q", "feat")
        git(self.wt, "rebase", "-q", "main")
        code, out = self.check("h2-after-rebase", *self.with_repo(self.pid))
        self.assertEqual(code, 0, out)
        self.assertIn("patch", out)

    def test_changed_patch_voids_the_verdict(self):
        self.rec(patch=self.pid)
        commit(self.wt, "app.py", "a = 1\n" * 3 + "b = 3\n", "more")
        code, out = self.check("h2", *self.with_repo(self.current_id()))
        self.assertEqual(code, 1, out)

    def test_recorded_id_of_an_old_patch_does_not_validate_new_code(self):
        # issue 104: the id typed is the stored one, the code is not the reviewed code
        self.rec(patch=self.pid)
        commit(self.wt, "app.py", "a = 1\n" * 3 + "b = 3\n", "after review")
        code, out = self.check("h2", *self.with_repo(self.pid))
        self.assertEqual(code, 1, out)

    def test_patch_id_without_repo_and_base_is_refused(self):
        self.rec(patch=self.pid)
        code, out = self.check("h2", "--patch-id", self.pid)
        self.assertEqual(code, 2, out)
        self.assertNotIn("Traceback", out)

    def test_record_without_patch_id_still_binds_to_the_hash_only(self):
        self.rec()
        self.assertEqual(self.check("h1")[0], 0)
        self.assertEqual(self.check("h2", *self.with_repo(self.pid))[0], 1)

    def test_a_blocking_verdict_does_not_survive_by_patch(self):
        self.rec(verdict="block", patch=self.pid)
        self.assertEqual(self.check("h2", *self.with_repo(self.pid))[0], 1)

    def test_crlf_only_change_voids_the_verdict(self):
        # issue 103, same class: line end translation hid the CR from git patch-id
        commit(self.wt, "blocked.txt", b"evil-pkg\n", "block list")
        reviewed = self.current_id()
        self.rec(patch=reviewed)
        self.assertEqual(self.check("h2", *self.with_repo(reviewed))[0], 0)
        commit(self.wt, "blocked.txt", b"evil-pkg\r\n", "crlf")
        code, out = self.check("h2", *self.with_repo(reviewed))
        self.assertEqual(code, 1, out)

    def test_text_that_is_not_utf8_is_checked(self):
        commit(self.wt, "latin1.txt", b"pre\xe7o\n", "latin1")
        diff = subprocess.run(["git", "-C", self.wt, "diff", "--binary", "main", "HEAD"], check=True,
                              capture_output=True, env=ENV).stdout
        reviewed = subprocess.run(["git", "patch-id", "--verbatim"], input=diff, check=True,
                                  capture_output=True, env=ENV).stdout.split()[0].decode()
        self.rec(patch=reviewed)
        code, out = self.check("h2", *self.with_repo(reviewed))
        self.assertNotIn("Traceback", out)
        self.assertEqual(code, 0, out)

    def test_submodule_bump_voids_the_verdict_whatever_gitmodules_ignores(self):
        base, head = git(self.wt, "rev-parse", "main"), git(self.wt, "rev-parse", "HEAD")
        git(self.wt, "update-index", "--add", "--cacheinfo", f"160000,{base},s")
        write(self.wt, ".gitmodules", '[submodule "s"]\n\tpath = s\n\turl = ./s\n\tignore = all\n')
        git(self.wt, "add", ".gitmodules")
        git(self.wt, "commit", "-qm", "submodule")
        os.mkdir(os.path.join(self.wt, "s"))
        reviewed = self.current_id()
        self.rec(patch=reviewed)
        self.assertEqual(self.check("h2", *self.with_repo(reviewed))[0], 0)
        git(self.wt, "update-index", "--cacheinfo", f"160000,{head},s")
        git(self.wt, "commit", "-qm", "bump")
        code, out = self.check("h2", *self.with_repo(reviewed))
        self.assertEqual(code, 1, out)

    def test_textconv_does_not_hide_a_change(self):
        git(self.wt, "config", "diff.up.textconv", "sed s/evil/safe/")
        commit(self.wt, ".gitattributes", "*.up diff=up\n", "attributes")
        commit(self.wt, "a.up", "safe\n", "safe")
        reviewed = self.current_id()
        self.rec(patch=reviewed)
        self.assertEqual(self.check("h2", *self.with_repo(reviewed))[0], 0)
        commit(self.wt, "a.up", "evil\n", "evil")
        code, out = self.check("h2", *self.with_repo(reviewed))
        self.assertEqual(code, 1, out)

    def test_uncommitted_change_does_not_validate_by_patch(self):
        # issue 104, same class: the patch holds commits only, the tree holds code nobody reviewed
        self.rec(patch=self.pid)
        for name, stage in (("app.py", False), ("app.py", True), ("new.py", False)):
            with self.subTest(name=name, stage=stage):
                write(self.wt, name, "evil()\n")
                if stage:
                    git(self.wt, "add", name)
                code, out = self.check("h2", *self.with_repo(self.pid))
                self.assertEqual(code, 1, out)
                self.assertIn("uncommitted", out)
                self.assertIn("commit", out.replace("uncommitted", ""))  # says what to do
                git(self.wt, "reset", "-q", "--hard")
                git(self.wt, "clean", "-fdq")
                self.assertEqual(self.check("h2", *self.with_repo(self.pid))[0], 0)

    def test_uncommitted_change_is_valid_by_its_own_hash(self):
        # diff_hash.sh covers the tree: a record of this exact hash reviewed the uncommitted work too
        self.rec(hash="h-dirty", patch=self.pid)
        write(self.wt, "app.py", "edited()\n")
        code, out = self.check("h-dirty", *self.with_repo(self.pid))
        self.assertEqual(code, 0, out)

    def test_head_must_be_the_checked_out_commit(self):
        # --head with the reviewed SHA would validate a tree that moved on
        self.rec(patch=self.pid)
        reviewed = git(self.wt, "rev-parse", "HEAD")
        self.assertEqual(self.check("h2", *self.with_repo(self.pid), "--head", reviewed)[0], 0)
        self.assertEqual(self.check("h2", *self.with_repo(self.pid), "--head", "feat")[0], 0)
        commit(self.wt, "app.py", "evil()\n", "after review")
        for ref in (reviewed, "no-such-ref"):
            code, out = self.check("h2", *self.with_repo(self.pid), "--head", ref)
            self.assertEqual(code, 2, out)
            self.assertIn("--head", out)
            self.assertNotIn("Traceback", out)

    # Review Step 3: a verdict covers the patch that was reviewed; an edit nobody read is not in it.
    BIND = ("--except", "tests/**", "--except", "docs/**")

    def bound(self, verdict="merge", risk="R1", extra=(), d=None):
        return run(d or self.d, "record", "--hash", "h1", "--verdict", verdict, "--round", "1", "--risk", risk,
                   "--repo", self.wt, "--base", "main", *self.BIND, *extra)

    def recheck(self, h="h2"):
        return self.check(h, "--repo", self.wt, "--base", "main")

    def add_test(self):
        os.makedirs(os.path.join(self.wt, "tests"), exist_ok=True)
        commit(self.wt, "tests/t.py", "assert True\n", "test: more")

    def test_uncommitted_edit_is_not_the_reviewed_patch(self):
        self.rec(patch=self.pid)
        with open(os.path.join(self.wt, "app.py"), "a") as f:
            f.write("b = 400\n")
        code, out = self.check("h2", *self.with_repo(self.pid))
        self.assertEqual(code, 1, out)
        self.assertIn("uncommitted", out)

    def test_ids_come_from_the_repository_never_typed(self):
        self.assertEqual(self.bound()[0], 0)
        self.assertEqual(self.recheck()[0], 0)
        commit(self.wt, "app.py", "a = 1\n" * 3 + "b = 3\n", "after review")
        self.assertEqual(self.recheck()[0], 1)

    def test_change_only_in_excepted_paths_exits_3(self):
        self.bound()
        self.add_test()
        code, out = self.recheck()
        self.assertEqual(code, 3, out)
        self.assertIn("tests/**", out)

    def test_code_changed_with_the_tests_exits_1(self):
        self.bound()
        self.add_test()
        commit(self.wt, "app.py", "a = 9\n", "code too")
        self.assertEqual(self.recheck()[0], 1)

    def test_excepted_paths_do_not_rescue_a_block_or_an_r3_without_ok(self):
        self.bound(verdict="block")
        self.add_test()
        self.assertEqual(self.recheck()[0], 1)
        code, out = self.bound(risk="R3", d=self.d + "3", extra=("--reviewers", "spec,guard,security"))
        self.assertEqual(code, 0, out)
        commit(self.wt, "tests/t.py", "assert 1\n", "test: again")
        code, out = run(self.d + "3", "check", "--hash", "h2", "--repo", self.wt, "--base", "main")
        self.assertEqual(code, 1, out)
        self.assertIn("no owner OK", out)

    def test_records_inside_the_reviewed_worktree_are_refused(self):
        # an untracked reviews.jsonl changes the diff hash and voids the verdict it records
        inside = os.path.join(self.wt, ".agent", "reviews")
        code, out = self.bound(d=inside)
        self.assertEqual(code, 2, out)
        self.assertFalse(os.path.exists(inside))
        self.assertEqual(self.bound(d=os.path.join(self.wt, ".git", "review-records"))[0], 0)
        commit(self.wt, ".gitignore", ".agent/\n", "chore: ignore")
        self.assertEqual(self.bound(d=inside)[0], 0)

    def test_record_binds_only_a_clean_tree(self):
        with open(os.path.join(self.wt, "app.py"), "a") as f:
            f.write("c = 1\n")
        code, out = self.bound()
        self.assertEqual(code, 2, out)
        self.assertIn("commit", out)

    def test_usage_errors_have_no_traceback(self):
        with open(os.path.join(self.t.name, "x"), "w") as f:
            f.write("")
        os.makedirs(self.d)
        for args in (("record", "--hash", "h", "--verdict", "merge", "--round", "1", "--risk", "R1", "--repo", self.wt),
                     ("record", "--hash", "h", "--verdict", "merge", "--round", "1", "--risk", "R1", "--except", "a"),
                     ("check", "--hash", "h", "--repo", self.wt),
                     ("check", "--hash", "h", "--repo", self.t.name, "--base", "main")):
            code, out = run(self.d, *args)
            self.assertEqual(code, 2, (args, out))
            self.assertNotIn("Traceback", out)
        with open(os.path.join(self.d, "reviews.jsonl"), "w") as f:
            f.write("[1]\n")
        code, out = self.check("h1")
        self.assertEqual(code, 2, out)
        self.assertNotIn("Traceback", out)

    def test_ids_stored_by_record_see_line_ends_and_the_checked_out_commit_only(self):
        self.assertEqual(self.bound()[0], 0)
        code, out = self.check("h2", *self.with_repo("0" * 40))   # reviewed patch, but the id typed is another one
        self.assertEqual(code, 1, out)
        first = git(self.wt, "rev-parse", "HEAD")
        commit(self.wt, "app.py", b"a = 1\r\n" * 3 + b"b = 2\r\n", "crlf")
        code, out = self.recheck()
        self.assertEqual(code, 1, out)
        code, out = self.bound(extra=("--head", first), d=self.d + "2")   # the record would name a commit nobody has here
        self.assertEqual(code, 2, out)
        self.assertIn("--head", out)
        self.assertFalse(os.path.exists(self.d + "2"))

    def test_nothing_committed_yet_says_to_commit(self):
        git(self.wt, "reset", "-q", "--soft", "main")
        code, out = self.bound()
        self.assertEqual(code, 2, out)
        self.assertIn("commit it", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
