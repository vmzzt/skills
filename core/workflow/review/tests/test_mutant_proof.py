#!/usr/bin/env python3
"""A change of tests alone, after a verdict, closes with no new reviewer only by proof: no production file
changed, and each changed test fails under a mutant the author names (review Step 3). Anything else goes to a
reviewer (exit 3) and records nothing. Run on real repositories, with a real test runner.

Run: python3 -I core/workflow/review/tests/test_mutant_proof.py
"""
import glob
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
RECORD = os.path.join(SCRIPTS, "review_record.py")
PROOF = os.path.join(SCRIPTS, "mutant_proof.py")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
           GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null", PYTHONDONTWRITEBYTECODE="1")
CODE = "def over(total, limit):\n    return total > limit\n\n\ndef label(n):\n    return 'row %d' % n\n"
HEAD = ("import os, sys, unittest\nsys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))\n"
        "from limits import label, over\n\n\nclass T(unittest.TestCase):\n")
OVER = "    def test_over(self):\n        self.assertTrue(over(4, 3))\n"
EQUAL = "\n    def test_equal_is_not_over(self):\n        self.assertFalse(over(3, 3))\n"
LABEL = "\n    def test_label(self):\n        self.assertEqual(label(2), 'row 2')\n"
EMPTY = "\n    def test_label(self):\n        label(2)\n"
END = "\n\nif __name__ == '__main__':\n    unittest.main()\n"


def mutant(test, find="total > limit", replace="total >= limit", **more):
    return {"test": f"tests/test_limits.py::{test}", "file": "src/limits.py", "find": find, "replace": replace,
            "run": [sys.executable, "tests/test_limits.py", f"T.{test}"], **more}


LABEL_MUTANT = mutant("test_label", "'row %d'", "'line %d'")


class TestOnlyDelta(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.d = os.path.join(self.t.name, "records")
        self.wt = os.path.join(self.t.name, "wt")
        os.mkdir(self.wt)
        self.git("init", "-q", "-b", "main")
        self.commit({"readme.txt": "x\n"})
        self.git("checkout", "-q", "-b", "feat")
        self.commit({"src/limits.py": CODE, "tests/test_limits.py": HEAD + OVER + END})
        self.reviewed = self.git("rev-parse", "HEAD").strip()
        code, out = self.run_it("record", "--hash", "h1", "--verdict", "merge", "--round", "1", "--risk", "R1",
                                "--reviewers", "r1", "--repo", self.wt, "--base", "main", "--except", "tests/**")
        self.assertEqual(code, 0, out)

    def git(self, *args):
        return subprocess.run(["git", "-C", self.wt, *args], check=True, capture_output=True, text=True, env=ENV).stdout

    def commit(self, files, msg="change"):
        for name, text in files.items():
            path = os.path.join(self.wt, name)
            if text is None:
                os.remove(path)
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", msg)

    def run_it(self, *args, script=RECORD, where=None):
        r = subprocess.run([sys.executable, "-I", script, *([self.d] if script == RECORD else []), *args],
                           capture_output=True, text=True, env=ENV)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout + r.stderr

    def close(self, mutants, *extra, since=None, risk="R1"):
        path = os.path.join(self.t.name, "mutants.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(mutants if isinstance(mutants, str) else json.dumps(mutants))
        return self.run_it("record", "--hash", "h2", "--verdict", "merge", "--round", "2", "--risk", risk,
                           "--repo", self.wt, "--base", "main", "--since", since or self.reviewed, "--mutants", path, *extra)

    def records(self):
        with open(os.path.join(self.d, "reviews.jsonl"), encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def refused(self, mutants, *needles, **kw):
        code, out = self.close(mutants, **kw)
        self.assertEqual(code, 3, out)
        self.assertIn("reviewer", out)
        for n in needles:
            self.assertIn(n, out)
        self.assertEqual(len(self.records()), 1, "a delta sent to a reviewer leaves no record")
        self.assertEqual(self.git("status", "--porcelain"), "", "the mutant stays out of the tree")
        with open(os.path.join(self.wt, "src/limits.py"), encoding="utf-8") as f:
            self.assertIn("total > limit", f.read())

    def test_a_test_only_delta_closes_with_its_mutant(self):
        self.commit({"tests/test_limits.py": HEAD + OVER + EQUAL + END})
        check = ("check", "--hash", "h2", "--repo", self.wt, "--base", "main")
        self.assertEqual(self.run_it(*check)[0], 3)
        code, out = self.close([mutant("test_equal_is_not_over")])
        self.assertEqual(code, 0, out)
        self.assertIn("killed: tests/test_limits.py::test_equal_is_not_over", out)
        self.assertEqual(self.git("status", "--porcelain"), "")
        last = self.records()[-1]
        self.assertEqual((last["reviewers"], last["round"]), ([], 2))
        self.assertRegex(last["seats"], r"^0 \(tests only: 1 ")
        code, out = self.run_it(*check)
        self.assertEqual(code, 0, out)
        self.assertIn("tests only", out)

    def test_a_changed_test_without_a_mutant_goes_to_a_reviewer(self):
        self.commit({"tests/test_limits.py": HEAD + OVER + EQUAL + LABEL + END})
        self.refused([mutant("test_equal_is_not_over")], "tests/test_limits.py::test_label")
        self.refused([], "tests/test_limits.py::test_equal_is_not_over", "tests/test_limits.py::test_label")
        code, out = self.close([mutant("test_equal_is_not_over"), LABEL_MUTANT])
        self.assertEqual(code, 0, out)

    def test_a_surviving_or_broken_mutant_goes_to_a_reviewer(self):
        self.commit({"tests/test_limits.py": HEAD + OVER + EMPTY + END})
        self.refused([LABEL_MUTANT], "survived")
        # a file that no longer loads fails every test, the empty one too: it proves nothing
        self.refused([mutant("test_label", "def label(n):", "def label(n:")], "another reason")
        self.refused([mutant("test_label", "def label(n):", "def renamed(n):")], "another reason")
        # the mutant kills a neighbor, and the changed test did not run
        other = mutant("test_label")
        other["run"] = [sys.executable, "tests/test_limits.py", "T.test_over"]
        other.update(find="total > limit", replace="total < limit")
        self.refused([other], "test_label")

    def test_a_test_red_without_the_mutant_goes_to_a_reviewer(self):
        self.commit({"tests/test_limits.py": HEAD + OVER + LABEL.replace("'row 2'", "'row 3'") + END})
        self.refused([LABEL_MUTANT], "without the mutant")

    def test_a_production_file_in_the_delta_is_refused(self):
        self.commit({"tests/test_limits.py": HEAD + OVER + EQUAL + END, "src/limits.py": CODE + "\nX = 1\n"})
        self.refused([mutant("test_equal_is_not_over")], "src/limits.py")
        self.git("reset", "-q", "--hard", self.reviewed)
        for name in ("jest.config.js", "conftest.py", ".github/workflows/ci.yml", "docs/readme.md"):
            with self.subTest(name=name):
                self.commit({name: "x\n"})
                self.refused([], name)
                # a mutant that kills some test does not make this file a test
                self.refused([mutant("test_over", "total > limit", "total < limit", covers=name)], name, "not a test")
                self.git("reset", "-q", "--hard", self.reviewed)

    def test_a_weaker_or_removed_test_goes_to_a_reviewer(self):
        self.commit({"tests/test_limits.py": HEAD + OVER.replace("    def", "    @unittest.skip('later')\n    def") + END})
        self.refused([mutant("test_over", "total > limit", "total < limit")], "skip")
        self.git("reset", "-q", "--hard", self.reviewed)
        self.commit({"tests/test_limits.py": HEAD + EQUAL + END})
        self.refused([mutant("test_equal_is_not_over")], "test_over", "removed")
        self.git("reset", "-q", "--hard", self.reviewed)
        self.commit({"tests/test_limits.py": None})
        self.refused([], "tests/test_limits.py", "removed")

    def read_and_change(self, before, after, *mutants):
        """The reviewer read `before`; the author then commits `after`."""
        self.commit({"tests/test_limits.py": HEAD + before + END})
        self.reviewed = self.git("rev-parse", "HEAD").strip()
        self.run_it("record", "--hash", "h1", "--verdict", "merge", "--round", "1", "--risk", "R1", "--repo", self.wt, "--base", "main")
        n = len(self.records())
        self.commit({"tests/test_limits.py": HEAD + after + END})
        code, out = self.close(list(mutants))
        self.assertEqual(code, 3, out)
        self.assertEqual(len(self.records()), n)
        return out

    def test_a_looser_assertion_goes_to_a_reviewer(self):
        out = self.read_and_change(LABEL, LABEL.replace("assertEqual(label(2), 'row 2')", "assertTrue(label(2))"),
                                   mutant("test_label", "'row %d' % n", "''"))
        self.assertIn("test_limits.py", out)

    def test_a_changed_expected_value_goes_to_a_reviewer(self):
        self.read_and_change(LABEL, LABEL.replace("'row 2')", "'row 2', 'why')"), LABEL_MUTANT)

    def test_a_lost_table_row_goes_to_a_reviewer(self):
        table = "\n    def test_over(self):\n        for a, b in (\n            (4, 3),\n            (9, 1),\n        ):\n            self.assertTrue(over(a, b))\n"
        self.read_and_change(table, table.replace("            (4, 3),\n", ""), mutant("test_over", "total > limit", "total < limit"))

    def test_a_line_added_to_a_test_already_read_goes_to_a_reviewer(self):
        self.read_and_change(OVER, OVER.replace("(self):\n", "(self):\n        return\n"), mutant("test_over", "total > limit", "total < limit"))

    def test_shared_code_or_a_shadowed_name_goes_to_a_reviewer(self):
        """An added line outside a new test, or a second test of the same name, changes the tests already read."""
        self.read_and_change(OVER, OVER + LABEL + "\n    def over(self):\n        return True\n", LABEL_MUTANT)
        self.read_and_change(OVER, "    limit = 3\n\n" + OVER + LABEL, LABEL_MUTANT)
        self.read_and_change(OVER, OVER + "\n    def test_over(self):\n        self.assertFalse(over(3, 3))\n", mutant("test_over"))

    def test_a_new_test_file_closes_and_a_new_support_file_does_not(self):
        self.commit({"tests/test_more.py": HEAD + LABEL + END})
        more = dict(LABEL_MUTANT, test="tests/test_more.py::test_label", run=[sys.executable, "tests/test_more.py", "T.test_label"])
        self.commit({"tests/conftest.py": "X = 1\n"})
        self.refused([more], "tests/conftest.py: not a test")
        self.commit({"tests/conftest.py": None})
        self.assertEqual(self.close([more])[0], 0)

    def test_the_mutant_never_touches_the_worktree(self):
        """The run sees the mutant in a copy; the file of the author keeps its bytes and its time."""
        self.commit({"tests/test_limits.py": HEAD + OVER + LABEL + END})
        seen, code = os.path.join(self.t.name, "seen"), os.path.join(self.wt, "src/limits.py")
        spy = (f"import os, sys; open({seen!r}, 'a').write(open({code!r}).read() + os.getcwd() + '\\n'); "
               "os.execv(sys.executable, [sys.executable, 'tests/test_limits.py', 'T.test_label'])")
        before = os.stat(code).st_mtime_ns
        out = self.close([dict(LABEL_MUTANT, run=[sys.executable, "-c", spy])])
        self.assertEqual(out[0], 0, out[1])
        with open(seen, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(text.count("'row %d'"), 2, "both runs see the file of the author as it is")
        self.assertNotIn(self.wt + "\n", text)
        self.assertEqual(os.stat(code).st_mtime_ns, before)

    def test_two_proofs_at_once_leave_the_code_as_it_was(self):
        self.commit({"tests/test_limits.py": HEAD + OVER + LABEL + END})
        path = os.path.join(self.t.name, "m.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump([LABEL_MUTANT], f)
        args = [sys.executable, "-I", PROOF, "--repo", self.wt, "--base", "main", "--since", self.reviewed, "--mutants", path]
        runs = [subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=ENV) for _ in range(2)]
        self.assertEqual([p.wait(timeout=60) for p in runs], [0, 0])
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_a_removed_assertion_goes_to_a_reviewer(self):
        two = OVER + "\n        self.assertFalse(over(3, 3))\n"
        self.commit({"tests/test_limits.py": HEAD + two + LABEL + END})
        self.reviewed = self.git("rev-parse", "HEAD").strip()
        self.run_it("record", "--hash", "h1", "--verdict", "merge", "--round", "1", "--risk", "R1", "--repo", self.wt, "--base", "main")
        self.commit({"tests/test_limits.py": HEAD + OVER + LABEL + END})
        self.assertEqual(len(self.records()), 2)
        code, out = self.close([mutant("test_over", "total > limit", "total < limit"), LABEL_MUTANT])
        self.assertEqual(code, 3, out)
        self.assertIn("changed or removed", out)

    def test_the_line_after_a_blank_one_belongs_to_its_test(self):
        """The line left above a removed one may be blank: the changed test is still the one around it."""
        long = OVER + "\n        print('row')\n"
        self.commit({"tests/test_limits.py": HEAD + long + LABEL + END})
        self.reviewed = self.git("rev-parse", "HEAD").strip()
        self.run_it("record", "--hash", "h1", "--verdict", "merge", "--round", "1", "--risk", "R1", "--repo", self.wt, "--base", "main")
        self.commit({"tests/test_limits.py": HEAD + OVER + "\n" + LABEL + END})
        code, out = self.close([LABEL_MUTANT])
        self.assertEqual(code, 3, out)
        self.assertIn("changed or removed", out)

    def test_type_declarations_need_no_mutant(self):
        self.commit({"types/api.d.ts": "export type Row = { id: string };\n", "src/limits.pyi": "def over(total: int, limit: int) -> bool: ...\n"})
        code, out = self.close([])
        self.assertEqual(code, 0, out)
        self.assertRegex(self.records()[-1]["seats"], r"^0 \(types only")

    def test_a_rebase_brings_no_file_of_the_base_into_the_delta(self):
        self.commit({"tests/test_limits.py": HEAD + OVER + EQUAL + END})
        self.git("checkout", "-q", "main")
        self.commit({"src/other.py": "row = 1\n"})
        self.git("checkout", "-q", "feat")
        self.git("rebase", "-q", "main")
        code, out = self.close([mutant("test_equal_is_not_over")])
        self.assertEqual(code, 0, out)

    def test_the_delta_starts_at_a_reviewed_commit(self):
        self.commit({"src/limits.py": CODE + "\nX = 1\n"})
        unread = self.git("rev-parse", "HEAD").strip()
        self.commit({"tests/test_limits.py": HEAD + OVER + EQUAL + END})
        self.refused([mutant("test_equal_is_not_over")], "no merge verdict", since=unread)
        self.git("reset", "-q", "--hard", self.reviewed)
        self.commit({"tests/test_limits.py": HEAD + OVER + EQUAL + END})
        self.refused([mutant("test_equal_is_not_over")], "R1", risk="R0")
        # the last verdict on that patch is the one that counts
        self.git("checkout", "-q", self.reviewed)
        code, out = self.run_it("record", "--hash", "h1", "--verdict", "block", "--round", "1", "--risk", "R1", "--repo", self.wt, "--base", "main")
        self.assertEqual(code, 0, out)
        self.git("checkout", "-q", "feat")
        code, out = self.close([mutant("test_equal_is_not_over")])
        self.assertEqual(code, 3, out)
        self.assertIn("no merge verdict", out)

    def test_a_stuck_test_is_stopped_and_the_file_restored(self):
        self.commit({"tests/test_limits.py": HEAD + OVER + LABEL + END})
        slow = mutant("test_label", "    return 'row %d' % n", "    while True: pass")
        self.refused([dict(slow, timeout=2)], "2 s")

    def test_two_new_tests_of_one_name_go_to_a_reviewer(self):
        self.commit({"tests/test_limits.py": HEAD + OVER + EMPTY + LABEL + END})
        self.refused([LABEL_MUTANT], "two tests with this name")

    def test_a_bytecode_cache_does_not_hide_the_mutant(self):
        """The first run writes the cache, keyed by time and size, and this mutant has the same size."""
        self.commit({"tests/test_limits.py": HEAD + OVER + LABEL + END})
        cached = ("import compileall, os, sys; compileall.compile_dir('src', quiet=1); "
                  "os.execv(sys.executable, [sys.executable, 'tests/test_limits.py', 'T.test_label'])")
        code, out = self.close([mutant("test_label", "'row %d'", "'raw %d'", run=[sys.executable, "-c", cached])])
        self.assertEqual(code, 0, out)

    def test_a_signal_takes_the_mutant_out(self):
        self.commit({"tests/test_limits.py": HEAD + OVER + LABEL + END})
        path = os.path.join(self.t.name, "m.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump([mutant("test_label", "    return 'row %d' % n", "    while True: pass")], f)
        tmp = os.path.join(self.t.name, "tmp")
        os.mkdir(tmp)
        p = subprocess.Popen([sys.executable, "-I", RECORD, self.d, "record", "--hash", "h2", "--verdict", "merge", "--round", "2", "--risk",
                              "R1", "--repo", self.wt, "--base", "main", "--since", self.reviewed, "--mutants", path],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(ENV, TMPDIR=tmp))
        end = time.monotonic() + 60
        while not any("while True" in open(x, encoding="utf-8").read() for x in glob.glob(tmp + "/*/src/limits.py")):
            self.assertLess(time.monotonic(), end, "the mutant never came")
            time.sleep(0.02)
        p.terminate()
        self.assertNotEqual(p.wait(timeout=60), 0)
        self.assertEqual(os.listdir(tmp), [], "the copy goes away too")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_usage_errors_are_short(self):
        self.commit({"tests/test_limits.py": HEAD + OVER + EQUAL + END})
        good = mutant("test_equal_is_not_over")
        for bad, needle in (("not json", "JSON"), ({"a": 1}, "list"), ([{"test": "x"}], "file"),
                            ([dict(good, run="python3 x")], "run"), ([dict(good, timeout="soon")], "timeout"), ([dict(good, find="no such text")], "once"),
                            ([dict(good, find="n")], "once"), ([dict(good, replace="total > limit")], "same"),
                            ([dict(good, file="tests/test_limits.py", find="over(3, 3)")], "production"),
                            ([dict(good, file="../wt/src/limits.py")], "src/limits.py"), ([dict(good, file="/etc/hostname")], "/etc/hostname")):
            with self.subTest(needle=needle):
                code, out = self.close(bad)
                self.assertEqual(code, 2, out)
                self.assertIn(needle, out)
        code, out = self.close([good], since="0" * 40)
        self.assertEqual(code, 2, out)
        self.assertIn("reviewer", out)
        self.assertEqual(len(self.records()), 1)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_the_proof_runs_alone_before_the_record(self):
        self.commit({"tests/test_limits.py": HEAD + OVER + EQUAL + END})
        path = os.path.join(self.t.name, "m.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump([mutant("test_equal_is_not_over")], f)
        args = ("--repo", self.wt, "--base", "main", "--since", self.reviewed, "--mutants", path)
        self.assertEqual(self.run_it(*args, script=PROOF)[0], 0)
        with open(path, "w", encoding="utf-8") as f:
            f.write("[]")
        self.assertEqual(self.run_it(*args, script=PROOF)[0], 1)


class Declarations(unittest.TestCase):
    """The name of a changed test is read in the runners the adapters name."""

    def test_names_per_language(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("mutant_proof", PROOF)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for text, names in (("def test_a():\n    x\nasync def test_b(c):\n", ["test_a", "test_b"]),
                            ("it('adds one', () => {\n});\ntest.each(rows)(\"row %s\", f);\n", ["adds one", "row %s"]),
                            ("func TestRow(t *testing.T) {\n", ["TestRow"]),
                            ("[Fact]\npublic async Task Adds_one()\n{\n}\nprivate int Help() {\n", ["Adds_one"]),
                            ("#[tokio::test]\nasync fn adds_one() {\n", ["adds_one"]),
                            ("@Test\nvoid addsOne() {\n", ["addsOne"])):
            with self.subTest(text=text):
                self.assertEqual([n for _, n in mod.declared(text.splitlines())], names)


if __name__ == "__main__":
    unittest.main(verbosity=1)
