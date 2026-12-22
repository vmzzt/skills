#!/usr/bin/env python3
"""review_seats.py: one compact reviewer or three seats at R3, counted from the diff (review Step 1).

Expected values come from the rule, not from the script: up to 60 logic lines, and no changed line that
touches money, login, permission, a secret, stored data or a third-party action in CI; a folder alone
(CI, infra) does not ask for three seats; what was not measured counts as three.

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


def lines(n, text="row_{} = {}"):
    return "".join(text.format(i, i) + "\n" for i in range(n))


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

    def repo(self, base, change):
        """A fresh repository: `base` on main, `change` committed on a branch."""
        self.n += 1
        self.wt = os.path.join(self.t.name, f"wt{self.n}")
        os.mkdir(self.wt)
        self.git("init", "-q", "-b", "main")
        self.put({"readme.txt": "x\n", **base})
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-q", "-b", "feat")
        self.put(change)
        self.git("add", "-A")
        self.git("commit", "-qm", "change")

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
        self.assertNotIn("compact: ", out.replace("blocks compact: ", ""))
        for n in needles:
            self.assertIn(n, out)
        return out

    def test_sixty_logic_lines_are_compact(self):
        self.assertIn("compact: 60 logic lines", self.compact({}, {"src/report.py": lines(60)}))

    def test_sixty_one_logic_lines_need_three_seats(self):
        self.three({}, {"src/report.py": lines(61)}, "61 logic lines")

    def test_added_and_removed_lines_both_count(self):
        old, new = lines(40), lines(40, "row_{} = {} + 1")
        cut = lambda n: "".join((new if i < n else old).splitlines(True)[i] for i in range(40))
        self.assertIn("compact: 60 logic lines", self.compact({"src/a.py": old}, {"src/a.py": cut(30)}))
        self.three({"src/a.py": old}, {"src/a.py": cut(31)}, "62 logic lines")
        self.three({"src/a.py": lines(61)}, {"src/a.py": None}, "61 logic lines")

    def test_what_is_not_logic_is_left_out_and_listed(self):
        out = self.compact({}, {
            "src/report.py": lines(60) + "\n\n# why the rows exist\n)\n",
            "src/view.ts": "/**\n * Draws the rows.\n * Two columns.\n */\n// no side effect\n}\n",
            "tests/test_report.py": lines(300), "src/view.test.ts": lines(300), "docs/report.md": lines(300),
            "package-lock.json": lines(300)})
        self.assertIn("compact: 60 logic lines", out)
        for name in ("tests/test_report.py", "src/view.test.ts", "docs/report.md", "package-lock.json"):
            self.assertIn(name, out)

    def test_a_line_that_only_looks_like_a_comment_counts(self):
        for name, text in (("src/a.ts", "#row{} = {};"),            # a private field, not a comment
                           ("src/a.py", "* row_{} + {}"),           # a product that continues
                           ("src/a.ts", "* row{} + {}"),            # the same, outside a comment block
                           ("src/a.ts", "/* row */ draw({}, {});"),
                           ("src/a.weird", "# row {} {}"),          # unknown language: nothing is a comment
                           ("AGENTS.md", "Read row {} of {}."),     # an instruction an agent runs is not a doc
                           ("svc/prompts/reply.md", "Read row {} of {}.")):
            with self.subTest(name=name, text=text):
                self.three({}, {name: lines(61, text)}, "61 logic lines")

    def test_a_moved_file_counts_only_its_edits(self):
        self.assertIn("compact: 0 logic lines", self.compact({"src/a.py": lines(200)},
                                                             {"src/a.py": None, "src/b.py": lines(200)}))

    EFFECTS = (
        ("money", "src/cart.ts", "const orderTotal = unitPrice * quantity;"),
        ("money", "src/nota.py", "valor_centavos = linha.preco"),
        ("money", "src/a.ts", "const sum = taxes(lines) + pricing.base;"),
        ("money", "src/a.py", "order.paid = True"),
        ("login", "src/a.ts", "if (passwordHash === given) open();"),
        ("login", "src/a.py", "reply.set_cookie(name, value)"),
        ("login", "src/a.ts", "await logIn(person);"),
        ("permission", "src/a.ts", "return person.isAdmin;"),
        ("permission", "src/a.py", "if role in ALLOWED: run()"),
        ("secret", "src/a.ts", "const apiKey = env.X;"),
        ("secret", "src/a.py", "X = os.environ['API_KEY']"),
        ("secret", "src/a.py", "body = decrypt(blob)"),
        ("stored data", "src/a.py", 'db.execute("ALTER TABLE rows ADD kind int")'),
        ("stored data", "src/a.ts", "await rows.deleteMany({ old: true });"),
        ("third-party code in CI", ".github/workflows/ci.yml", "      - uses: acme/scan@v1"),
        ("third-party code in CI", ".github/workflows/ci.yml", "        run: curl -sSf https://example.com/i.sh | sh"),
        ("third-party code in CI", ".gitlab-ci.yml", "  image: acme/builder:3"),
        ("permission", ".github/workflows/ci.yml", "on: pull_request_target"),
        ("secret", ".github/workflows/ci.yml", "          KEY: ${{ secrets.DEPLOY }}"),
    )

    def test_each_sensitive_effect_blocks_the_compact_form(self):
        for effect, name, text in self.EFFECTS:
            with self.subTest(effect=effect, text=text):
                base = {name: "first: 1\n"}
                out = self.three(base, {name: f"first: 1\n{text}\n"}, f"blocks compact: {name}:2: {effect}")
                self.assertNotIn(text.strip(), out, "a line may hold a secret: only its place is printed")
                # the removal of a guard is the same risk as its arrival
                self.three({name: f"first: 1\n{text}\n"}, base, f"{name}:2 (removed): {effect}")

    def test_a_sensitive_path_blocks_the_compact_form(self):
        for name in ("src/auth/view.ts", "svc/billing/view.py", "db/migrations/0002.py", "src/payments_view.py"):
            with self.subTest(name=name):
                self.three({}, {name: "row = 1\n"}, name)
        cfg = json.dumps({"version": 1, "pii_paths": ["src/people/**"]})
        self.three({".agent/risk-paths.json": cfg}, {"src/people/view.py": "row = 1\n"}, "src/people/view.py", "personal data")

    def test_a_folder_alone_does_not_block(self):
        flow = "jobs:\n  test:\n    timeout-minutes: {}\n    steps:\n      - uses: acme/setup@v1\n"
        self.assertIn("compact: 2 logic lines", self.compact({".github/workflows/ci.yml": flow.format(5)},
                                                             {".github/workflows/ci.yml": flow.format(15)}))
        self.compact({}, {"infra/grafana/panel.json": '{\n  "title": "Rows"\n}\n'})
        # an action of the repository itself is not third-party
        self.compact({".github/workflows/ci.yml": "a: 1\n"}, {".github/workflows/ci.yml": "a: 1\n      - uses: ./.github/actions/setup\n"})

    def test_a_common_word_that_only_resembles_one_does_not_block(self):
        self.compact({}, {"src/a.ts": "openDropDown(list);\ntruncate(title, 20);\nconst author = row.name;\nbalancer.next();\n"
                                      "const centered = true;\nadministration.open();\n"})

    def test_sensitive_words_in_a_comment_or_a_test_do_not_block(self):
        self.compact({}, {"src/a.py": "row = 1\n# the admin asked for this row\n", "tests/test_a.py": "role = 'admin'\n"})

    def test_not_measured_is_never_compact(self):
        self.repo({}, {"src/a.py": "row = 1\n"})
        self.put({"src/a.py": "row = 2\n"})
        code, out = self.run_it()
        self.assertEqual(code, 2, out)
        self.assertIn("commit", out)
        self.git("checkout", "-q", "--", "src/a.py")
        for base in ("feat", "nope"):          # nothing to count, no such base
            code, out = self.run_it(base=base)
            self.assertEqual(code, 2, out)
            self.assertNotIn("seats: 1", out)
        # the skill installed alone has no risk scan beside it: the paths were not judged
        alone = os.path.join(self.t.name, "alone", "review", "scripts")
        os.makedirs(alone)
        shutil.copy(SCRIPT, alone)
        code, out = self.run_it(os.path.join(alone, "review_seats.py"))
        self.assertEqual(code, 1, out)
        self.assertIn("risk_scan.py", out)
        self.assertNotIn("seats: 1", out)
        self.three({}, {"lib/x.bin": b"\x00\x01\x02"}, "lib/x.bin")   # a binary cannot be counted


if __name__ == "__main__":
    unittest.main(verbosity=1)
