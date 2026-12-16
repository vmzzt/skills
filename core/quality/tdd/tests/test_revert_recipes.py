#!/usr/bin/env python3
"""The regression-proof recipes of references/revert-proof.md run as written (tdd Step 5: revert only
the fix, see red, restore, see green). Each bash block is run on a throwaway repository whose fix has
a new file, a staged file and an unstaged file; the placeholders are replaced by that fixture.

Run: python3 -I core/quality/tdd/tests/test_revert_recipes.py
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

DOC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references", "revert-proof.md")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.com", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
# the test passes only when the three parts of the fix are present
TEST = ("import os, sys\n"
        "ok = os.path.exists('src/guard.py') and 'fixed' in open('src/a.py').read() and 'fixed' in open('src/b.py').read()\n"
        "print('ok' if ok else 'AssertionError: charged twice'); sys.exit(0 if ok else 1)\n")


def block(title):
    text = open(DOC, encoding="utf-8").read()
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
        patch = os.path.join(d, "..", os.path.basename(d) + ".patch")
        out = run(block("Single-part fix"), d, {
            "<test command>": "python3 -I test_x.py", "<new fix files>": "src/guard.py",
            "src/orders/charge.ts": "src/a.py src/b.py src/guard.py", "/tmp/fix.patch": patch})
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


if __name__ == "__main__":
    unittest.main(verbosity=1)
