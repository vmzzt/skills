"""change_coupling.sh is evidence for a boundary (SKILL.md step 0): silence must mean "no pair", never
"nothing was measured".

Sources: CONTRACT.md section 8 (a) (what read nothing is `not covered`), AGENTS.md (usage error: short
message, exit 2), module-patterns.md (the layout is `src/modules/<name>`, or `<pkg>/modules/<name>`).

Run: python3 -I core/architecture/software-architecture/tests/test_change_coupling.py
"""
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "change_coupling.sh")


def git(d, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=d, check=True,
                   capture_output=True)


def repo(files, commits=6):
    d = tempfile.mkdtemp(prefix="coupling-")
    git(d, "init", "-q")
    for n in range(commits):
        for name in files:
            p = os.path.join(d, name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(str(n))
        git(d, "add", "-A")
        git(d, "commit", "-qm", f"c{n}")
    return d


def run(d, *args):
    r = subprocess.run(["bash", SCRIPT, *args], cwd=d, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


class Coupling(unittest.TestCase):
    MODULES = ["src/modules/orders/a.ts", "src/modules/payments/a.ts"]

    def test_right_depth_lists_the_pair(self):
        code, out, err = run(repo(self.MODULES), "1 year ago", "5", "3")
        self.assertEqual((code, out), (0, "6 src/modules/orders src/modules/payments\n"), err)

    def test_depth_that_merges_the_modules_is_not_covered(self):
        for files, depth in ((self.MODULES, "3"), (self.MODULES + ["docs/adr/1.md", "tests/unit/a.ts"], "3"),
                             (["src/shop/modules/a/x.py", "src/shop/modules/b/x.py", "tests/unit/x.py"], "4")):
            with self.subTest(files=files):
                code, _, err = run(repo(files), "1 year ago")
                self.assertEqual(code, 2, err)
                self.assertIn("not covered", err)
                self.assertIn(f"depth {depth}", err)

    def test_monorepo_measured_by_app_is_covered(self):
        files = ["apps/web/src/modules/a/x.ts", "apps/web/src/modules/b/x.ts", "apps/api/src/modules/a/x.ts"]
        code, out, err = run(repo(files), "1 year ago")
        self.assertEqual((code, out), (0, "6 apps/api apps/web\n"), err)

    def test_no_pair_says_what_was_measured(self):
        d = repo(["src/a/x.ts"])
        with open(os.path.join(d, "src", "y.ts"), "w", encoding="utf-8") as f:
            f.write("y")
        os.makedirs(os.path.join(d, "src", "b"))
        with open(os.path.join(d, "src", "b", "x.ts"), "w", encoding="utf-8") as f:
            f.write("b")
        git(d, "add", "-A")
        git(d, "commit", "-qm", "b")
        code, out, err = run(d, "1 year ago")
        self.assertEqual((code, out), (0, ""), err)
        self.assertIn("7 commit(s)", err)

    def test_nothing_in_the_window_is_not_covered(self):
        empty = tempfile.mkdtemp(prefix="coupling-")
        git(empty, "init", "-q")
        code, _, err = run(empty, "1 year ago")
        self.assertEqual(code, 2, err)
        self.assertIn("not covered", err)

    def test_usage_errors_exit_2(self):
        d = repo(self.MODULES, 1)
        for args in ((), ("1 year ago", "abc"), ("1 year ago", "5", "x"), ("1 year ago", "5", "0")):
            with self.subTest(args=args):
                self.assertEqual(run(d, *args)[0], 2)
        self.assertEqual(run(tempfile.mkdtemp(prefix="coupling-"), "1 year ago")[0], 2)


if __name__ == "__main__":
    unittest.main()
