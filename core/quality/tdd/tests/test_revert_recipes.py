#!/usr/bin/env python3
"""The recipes of references/revert-proof.md and historical-mutation.md run as written (tdd Step 5: revert
only the fix, see red, restore, see green; Step 8: a mutant that never ran is never "survived" or "killed"). Each bash block is run on a throwaway repository whose fix has
a new file, a staged file and an unstaged file; the placeholders are replaced by that fixture.

Run: python3 -I core/quality/tdd/tests/test_revert_recipes.py
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

TDD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(TDD, "references", "revert-proof.md")
MUTANT_DOC = os.path.join(TDD, "references", "historical-mutation.md")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.com", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
# the test passes only when the three parts of the fix are present
TEST = ("import os, sys\n"
        "ok = os.path.exists('src/guard.py') and 'fixed' in open('src/a.py').read() and 'fixed' in open('src/b.py').read()\n"
        "print('ok' if ok else 'AssertionError: charged twice'); sys.exit(0 if ok else 1)\n")


def block(title, doc=DOC):
    text = open(doc, encoding="utf-8").read()
    m = re.search(r"^## " + re.escape(title) + r".*?```bash\n(.*?)```", text, re.S | re.M)
    assert m, f"no bash block under '## {title}'"
    return m.group(1)


def git(d, *a):
    return subprocess.run(["git", "-C", d, *a], check=True, capture_output=True, text=True, env=ENV).stdout.strip()


def fixture(commit_fix):
    d = tempfile.mkdtemp(prefix="revert-")
    git(d, "init", "-q")
    os.makedirs(os.path.join(d, "src"))
    for f in ("a.py", "b.py"):
        open(os.path.join(d, "src", f), "w").write("bug\n")
    open(os.path.join(d, "test_x.py"), "w").write(TEST)
    git(d, "add", "-A")
    git(d, "commit", "-qm", "base")
    open(os.path.join(d, "src", "a.py"), "w").write("fixed\n")
    git(d, "add", "src/a.py")                                    # staged part
    open(os.path.join(d, "src", "b.py"), "w").write("fixed\n")    # unstaged part
    open(os.path.join(d, "src", "guard.py"), "w").write("x\n")    # new file
    if commit_fix:
        git(d, "add", "-A")
        git(d, "commit", "-qm", "fix")
    return d


def run(script, cwd, subs):
    for k, v in subs.items():
        script = script.replace(k, v)
    r = subprocess.run(["bash", "-c", script], cwd=cwd, capture_output=True, text=True, env=ENV)
    return r.stdout + r.stderr


class Recipes(unittest.TestCase):
    def test_single_part_recipe(self):
        d = fixture(False)
        out = run(block("Single-part fix"), d, {
            "<test command>": "python3 -I test_x.py", "<new fix files>": "src/guard.py",
            "src/orders/charge.ts": "src/a.py src/b.py src/guard.py"})
        self.assertIn("with fix: exit 0", out)
        self.assertIn("without fix: exit 1", out)
        self.assertIn("with fix again: exit 0", out)
        self.assertIn("charged twice", out)

    def test_several_parts_recipe(self):
        d = fixture(False)
        out = run(block("Fix with several parts"), d, {
            "<test command>": "python3 -I test_x.py", "<new fix files>": "src/guard.py",
            "<part file>": "src/a.py", "<part>": os.path.join(d, "..", os.path.basename(d) + "-part-a")})
        self.assertIn("without the part: exit 1", out)
        self.assertIn("with the part again: exit 0", out)

    def test_committed_recipe(self):
        d = fixture(True)
        sha = git(d, "rev-parse", "HEAD")
        proof = d + "-proof"
        out = run(block("Fix already committed"), d, {
            "<test cmd>": "python3 -I test_x.py", "<fix-commit>": sha,
            "<paths>": "src/a.py src/b.py src/guard.py", "../proof": proof})
        self.assertIn("without fix: exit 1", out)

    def test_a_revert_that_fails_is_never_a_red_run(self):
        # the patch no longer applies in reverse (a conflict of context): the test did not run, so
        # nothing may be reported as "without the part: exit N"
        d = fixture(False)
        part = os.path.join(d, "..", os.path.basename(d) + "-part-c")
        script = block("Fix with several parts").replace("<part file>", "src/a.py")
        script = script.replace("git apply --stat <part>.patch", "git apply --stat <part>.patch; echo conflict > src/a.py")
        out = run(script, d, {"<test command>": "python3 -I test_x.py", "<new fix files>": "src/guard.py",
                              "<part>": part})
        self.assertNotIn("without the part: exit", out)
        self.assertIn("REVERT FAILED", out)

    def test_no_recipe_reports_a_red_run_after_a_failed_revert(self):
        # every revert recipe in the repository: "apply -R ... && test; echo exit" reads the exit of the
        # failed revert as the red run, so the form is refused wherever it is written
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(DOC)))))
        bad = []
        for dp, _, fs in os.walk(root):
            if "/.git" in dp:
                continue
            for f in fs:
                if f.endswith(".md") and f != "CHANGELOG.md":
                    for n, line in enumerate(open(os.path.join(dp, f), encoding="utf-8"), 1):
                        if re.search(r"git apply -R[^;|]*&&[^;]*;\s*echo", line):
                            bad.append(f"{os.path.relpath(os.path.join(dp, f), root)}:{n}")
        self.assertEqual(bad, [])

    def test_patch_of_the_proof_is_one_per_worktree(self):
        # after the revert the patch is the only copy of the fix: a fixed /tmp name is shared by every agent
        for f in (os.path.join(TDD, "SKILL.md"), DOC, os.path.join(TDD, "references", "tools.md")):
            with self.subTest(f=os.path.basename(f)):
                self.assertNotIn("/tmp/fix.patch", open(f, encoding="utf-8").read())

    def test_new_check_recipe_runs_the_check_on_both_old_trees(self):
        # the check exists only in the current checkout, never in the two old commits
        d = fixture(True)
        good, bad = git(d, "rev-parse", "HEAD"), git(d, "rev-parse", "HEAD^")
        os.mkdir(os.path.join(d, "tools"))
        open(os.path.join(d, "tools", "check.sh"), "w").write(
            "grep -q bug src/a.py && { echo 'use fixed instead of bug'; exit 1; }; exit 0\n")
        out = run(block("A new lint or CI check"), d, {
            "<rule, config or script of the new check>": "tools/check.sh", '<check command that reads "$CHECK">': 'bash "$CHECK"',
            "<commit that had the mistake>": bad, "<commit that fixed it>": good,
            "../proof-bad": d + "-bad", "../proof-good": d + "-good"})
        self.assertIn("on the mistake: exit 1", out)
        self.assertIn("use fixed instead of bug", out)
        self.assertIn("on the fix: exit 0", out)

    def mutant(self, body, build="true"):
        """Output of the block of historical-mutation.md section 4 for a mutant that writes `body` in src/a.py."""
        d = fixture(True)
        a = os.path.join(d, "src", "a.py")
        open(a, "w").write(body)
        patch = subprocess.run(["git", "-C", d, "diff"], capture_output=True, text=True, env=ENV).stdout
        git(d, "checkout", "--", "src/a.py")
        open(os.path.join(d, "m1.patch"), "w").write(patch)
        return d, lambda: run(block("4. Validate each mutant", MUTANT_DOC), d, {
            "../wt-mutant": d + "-mutant", "<build command>": build, "<area test command>": "python3 -I test_x.py"})

    def test_mutant_that_the_test_kills_reads_as_killed(self):
        _, go = self.mutant("bug\n")
        out = go()
        self.assertIn("charged twice", out)
        self.assertRegex(out, r"m1: tests exit 1\b")

    def test_mutant_that_survives_reads_exit_0(self):
        _, go = self.mutant("fixed\n# extra\n")
        self.assertRegex(go(), r"m1: tests exit 0\b")

    def test_mutant_that_does_not_apply_never_reads_as_a_run(self):
        d, go = self.mutant("bug\n")
        open(os.path.join(d, "m1.patch"), "w").write("not a patch\n")
        out = go()
        self.assertNotIn("m1: tests exit", out)
        self.assertIn("m1: not applicable", out)

    def test_mutant_that_does_not_build_is_not_killed(self):
        _, go = self.mutant("bug\n", build="false")
        out = go()
        self.assertNotIn("m1: tests exit", out)
        self.assertIn("m1: does not build", out)

    def test_no_text_asks_for_an_option_that_no_script_has(self):
        # the proof is made by hand (tools.md: "needs no special script"); an option in the text needs a
        # script of this skill that accepts it
        root = os.path.dirname(os.path.dirname(os.path.dirname(TDD)))
        scripts = "".join(open(os.path.join(TDD, "scripts", f), encoding="utf-8").read()
                          for f in os.listdir(os.path.join(TDD, "scripts")) if f.endswith((".py", ".sh")))
        texts = [os.path.join(TDD, "SKILL.md"), os.path.join(root, "evals", "tdd", "cases.md"), DOC]
        bad = [f"{os.path.basename(t)}: {o}" for t in texts for o in ("--expect", "--expect-exception", "--file", "--part")
               if re.search(re.escape(o) + r"(?![\w-])", open(t, encoding="utf-8").read()) and f'"{o}"' not in scripts]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
