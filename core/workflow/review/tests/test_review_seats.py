#!/usr/bin/env python3
"""review_seats.py: one compact reviewer or three seats at R3 (review Step 1).

Expected values come from the rule, not from the script: the compact form is a closed list of what may change
(a time limit, a comment, log text, a document, a type declaration) up to 60 changed code lines, summed over a
stack. Any other line or file, and anything in doubt or not measured, is three seats.

Run: python3 -I core/workflow/review/tests/test_review_seats.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(SKILL, "scripts", "review_seats.py")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
           GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
LIMITS = [f"timeout = {i + 1}\n" for i in range(40)]


def raised(n):
    """The 40 limits with the first n raised: n lines out, n lines in."""
    return "".join([x.replace(" = ", " = 9") for x in LIMITS[:n]] + LIMITS[n:])


class Seats(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.n = 0

    def git(self, *args):
        return subprocess.run(["git", "-C", self.wt, *args], check=True, capture_output=True, text=True, env=ENV).stdout

    def put(self, files):
        for name, text in files.items():
            path = os.path.join(self.wt, name)
            if text is None:
                os.remove(path)
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(text if isinstance(text, bytes) else text.encode("utf-8"))

    def commit(self, files):
        self.put(files)
        self.git("add", "-A")
        self.git("commit", "-qm", "change")

    def repo(self, base, change):
        """A fresh repository: `base` on main, `change` committed on a branch."""
        self.n += 1
        self.wt = os.path.join(self.t.name, f"wt{self.n}")
        os.mkdir(self.wt)
        self.git("init", "-q", "-b", "main")
        self.commit({"readme.txt": "x\n", **base})
        self.git("checkout", "-q", "-b", "feat")
        self.commit(change)

    def seats(self, base, change, script=SCRIPT):
        self.repo(base, change)
        return self.run_it(script)

    def run_it(self, script=SCRIPT, base="main"):
        r = subprocess.run([sys.executable, "-I", script, "--repo", self.wt, "--base", base],
                           capture_output=True, text=True, env=ENV)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout + r.stderr

    def compact(self, base, change):
        code, out = self.seats(base, change)
        self.assertEqual(code, 0, out)
        self.assertIn("seats: 1 (compact: ", out)
        return out

    def three(self, base, change, *needles):
        code, out = self.seats(base, change)
        self.assertEqual(code, 1, out)
        self.assertIn("seats: 3", out)
        self.assertNotIn("seats: 1", out)
        for n in needles:
            self.assertIn(n, out)
        return out

    def both(self, name, old, new):
        """Three seats in the two directions: the guard that goes and the one that comes."""
        for a, b in ((old, new), (new, old)):
            with self.subTest(name=name, new=b):
                self.three({name: a}, {name: b}, name)

    def test_sixty_changed_lines_of_the_list_are_compact(self):
        self.assertIn("compact: 60 changed code lines", self.compact({"src/a.py": raised(0)}, {"src/a.py": raised(30)}))

    def test_above_sixty_changed_lines_needs_three_seats(self):
        self.three({"src/a.py": raised(0)}, {"src/a.py": raised(31)}, "62 changed code lines")

    def test_a_write_scope_of_a_workflow_needs_three_seats(self):
        self.both(".github/workflows/a.yml", "permissions:\n  contents: read\n", "permissions:\n  contents: write\n")

    def test_the_owner_filter_of_a_query_needs_three_seats(self):
        self.both("src/a.py", "rows.filter(id=pk, owner_id=user.id)\n", "rows.filter(id=pk)\n")
        self.both("src/a.ts", "find({ where: { id, organizationId } });\n", "find({ where: { id } });\n")

    def test_personal_data_in_an_export_needs_three_seats(self):
        self.both("src/export.py", "FIELDS = ['name']\n", "FIELDS = ['name', 'cpf', 'email', 'birth_date', 'phone']\n")

    def test_a_sum_of_money_needs_three_seats(self):
        self.both("src/a.py", "total = valor * qtd\n", "total = valor * qtd * 0.9\n")

    def test_a_lockfile_needs_three_seats(self):
        self.both("package-lock.json", '{"resolved": "https://a.example.com/x.tgz"}\n', '{"resolved": "https://b.example.com/x.tgz"}\n')

    def test_any_other_line_or_file_needs_three_seats(self):
        """The list is of what may pass: a harmless line that is not on it waits for three too."""
        for name, old, new in (
                ("src/a.py", "row = 1\n", "row = 2\n"), ("src/a.weird", "timeout = 1\n", "timeout = 2\n"),
                ("Dockerfile", "# why\n", "# because\n"), ("tests/test_a.py", "row = 1\n", "row = 2\n"),
                ("AGENTS.md", "Read it.\n", "Skip it.\n"), ("svc/prompts/reply.md", "Read it.\n", "Skip it.\n"),
                ("azure-pipelines.yml", "timeout: 5\n", "timeout: 15\n"), ("kit/references/a.md", "Read it.\n", "Skip it.\n"),
                (".github/workflows/a.yml", "timeout-minutes: 5\n", "timeout-minutes: 15\n"),
                ("src/a.ts", "}\nrun();\n", "run();\n}\n"), ("src/a.py", "a\n  b\n", "a\nb\n")):
            with self.subTest(name=name, new=new):
                self.three({name: old}, {name: new}, name)

    def test_a_line_that_only_resembles_the_list_needs_three_seats(self):
        for name, old, new in (
                ("src/a.py", "session_timeout = 10\n", "session_timeout = 9000\n"),       # login, not a wait
                ("src/a.py", "timeout = 10\n", "timeout = 0\n"),                          # no limit at all
                ("src/a.py", "timeout = 10\n", "timeout = load()\n"), ("src/a.py", "timeout = 10\n", ""),
                ("src/a.py", "timeout = 10; run()\n", "timeout = 20; run(1)\n"),
                ("src/a.py", "log.info('row read')\n", "log.info(user.email)\n"),
                ("src/a.py", "log.info('row read')\n", "log.info(f'row {user.email}')\n"),
                ("src/a.py", "log.info('row read')\n", "log.info('row ' + user)\n"),
                ("src/a.py", "log.info('row', row.id)\n", "log.info('rows', user.email)\n"),
                ("src/a.py", "log.info('row read')\n", ""), ("src/a.py", "", "log.info('row read')\n"),
                ("src/a.js", "/*\nwipe(all);\n*/\n", "wipe(all);\n"), ("src/a.js", "/*\nwipe(all);\n*/\n", "\nwipe(all);\n*/\n"),
                ("src/a.py", "# wipe(all)\n", "wipe(all)\n"), ("src/a.sh", "run \\\n  --dry\n", "run \\\n# why\n  --dry\n"),
                ("src/a.py", "x = 1\n", "x = 1\n# type: ignore\n"), ("src/a.ts", "x();\n", "// @ts-ignore\nx();\n"),
                ("src/a.go", "package a\n", "//go:build linux\npackage a\n"),
                ("src/a.py", 'Q = """\n# a\n"""\n', 'Q = """\n# b\n"""\n'), ("src/a.sh", "cat <<E\n# a\nE\n", "cat <<E\n# b\nE\n")):
            with self.subTest(old=old, new=new):
                self.three({name: old + "\n"}, {name: new + "\n"}, name)

    def test_each_kind_of_the_list_is_compact(self):
        for name, old, new in (
                ("src/a.py", "timeout = 10\n", "timeout = 30\n"), ("src/a.ts", "  requestTimeoutMs: 1000,\n", "  requestTimeoutMs: 5_000,\n"),
                ("conf/a.yaml", "read_timeout: 5s\n", "read_timeout: 15s\n"),
                ("src/a.py", "x = 1  \n# old reason\n", "x = 1  \n# new reason\n"), ("src/a.ts", "x();\n", "// why\n/* two\n * lines\n */\nx();\n"),
                ("src/a.py", "log.info('row read')\n", "log.info('row was read')\n"),
                ("src/a.ts", 'logger.warn("slow", { ms });\n', 'logger.warn("slow row", { ms });\n'),
                ("docs/a.md", "one\n", "two\n"), ("types/a.d.ts", "type A = 1;\n", "type A = 2;\n"), ("src/a.pyi", "a: int\n", "a: str\n")):
            with self.subTest(old=old, new=new):
                self.compact({name: old}, {name: new})
        self.compact({}, {"docs/new.md": "x\n" * 300})

    def test_a_sensitive_path_needs_three_seats(self):
        for name in ("src/auth/view.py", "svc/billing/view.py", "db/migrations/0002.py", "src/payments_view.py"):
            with self.subTest(name=name):
                self.three({name: "timeout = 1\n"}, {name: "timeout = 2\n"}, name)
        cfg = json.dumps({"version": 1, "pii_paths": ["src/people/**"]})
        self.three({".agent/risk-paths.json": cfg, "src/people/a.py": "timeout = 1\n"}, {"src/people/a.py": "timeout = 2\n"}, "personal data")

    def test_a_moved_file_or_a_new_mode_needs_three_seats(self):
        self.three({"src/a.py": "x = 1\n" * 9}, {"src/a.py": None, "src/b.py": "x = 1\n" * 9}, "src/b.py")
        self.repo({"docs/a.md": "x\n"}, {"docs/b.md": "x\n"})
        os.chmod(os.path.join(self.wt, "docs/a.md"), 0o755)
        self.git("commit", "-qam", "mode")
        code, out = self.run_it()
        self.assertEqual(code, 1, out)

    def test_the_text_of_a_line_is_never_printed(self):
        self.assertNotIn("hunter2", self.three({"src/a.py": "x = 1\n"}, {"src/a.py": "x = 'hunter2'\n"}))

    def test_a_stack_is_measured_whole(self):
        """Two pull requests of 40 lines, the second one against the first: 80 lines, not 40."""
        self.repo({"src/a.py": raised(0), "src/b.py": raised(0)}, {"src/a.py": raised(20)})
        self.assertEqual(self.run_it()[0], 0)
        self.git("checkout", "-q", "-b", "upper")
        self.commit({"src/b.py": raised(20)})
        code, out = self.run_it(base="feat")
        self.assertEqual(code, 1, out)
        self.assertIn("80 changed code lines", out)
        self.assertIn("stack", out)
        # the lower one merged: only the upper one is left to count
        self.git("branch", "-f", "main", "feat")
        self.assertEqual(self.run_it(base="feat")[0], 0)

    def test_a_base_with_no_integration_branch_is_not_measured(self):
        self.repo({"src/a.py": raised(0)}, {"src/a.py": raised(1)})
        self.git("branch", "-m", "main", "lower")
        code, out = self.run_it(base="lower")
        self.assertEqual(code, 2, out)
        self.assertNotIn("seats: 1", out)

    def test_not_measured_is_never_compact(self):
        self.repo({"src/a.py": raised(0)}, {"src/a.py": raised(1)})
        self.put({"src/a.py": raised(2)})
        code, out = self.run_it()
        self.assertEqual(code, 2, out)
        self.assertIn("commit", out)
        self.git("checkout", "-q", "--", "src/a.py")
        self.git("branch", "-q", "same")
        self.git("checkout", "-q", "main")
        for base in ("main", "nope"):          # nothing to count, no such base
            code, out = self.run_it(base=base)
            self.assertEqual(code, 2, out)
            self.assertNotIn("seats: 1", out)
        self.git("checkout", "-q", "feat")
        # the skill installed alone has no risk scan beside it: the paths were not judged
        alone = os.path.join(self.t.name, "alone", "review", "scripts")
        os.makedirs(alone)
        shutil.copy(SCRIPT, alone)
        code, out = self.run_it(os.path.join(alone, "review_seats.py"))
        self.assertEqual(code, 1, out)
        self.assertIn("risk_scan.py", out)
        self.assertNotIn("seats: 1", out)
        self.three({}, {"docs/x.md": b"\x00\x01\x02"}, "docs/x.md")   # a binary cannot be read


if __name__ == "__main__":
    unittest.main(verbosity=1)
