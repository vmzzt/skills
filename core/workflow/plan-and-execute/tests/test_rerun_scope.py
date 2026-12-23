#!/usr/bin/env python3
"""rerun_scope.py: after a green full run, does the change since then ask for the full run again?

Real repositories and real records of heavy_run.py. Exit 0 `delta`, 1 `full`, 2 usage error. In doubt: `full`.

Run: python3 -I core/workflow/plan-and-execute/tests/test_rerun_scope.py
"""
import json
import os
import random
import shlex
import shutil
import string
import subprocess
import sys
import tempfile
import unittest

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(SKILL, "scripts")
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.test", "GIT_CONFIG_GLOBAL": os.devnull}
SIM = "tests/fakes/gateway_simulator.py"
START = {SIM: "import os\nimport sys\n\n\ndef reply(code):\n    l = code\n    return l\n",
         "tests/test_reply.py": "def test_ok():\n    assert True\n\n\ndef test_ko():\n    assert True\n",
         "src/auth/login.py": "LIMIT = 3\n", "src/report/table.py": "ROWS = 10\n", "README.md": "# App\n",
         "package.json": '{"name": "app"}\n', "src/shared.py": "A = 1\n"}


class RerunScope(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="scope-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.env = dict(os.environ, SKILLS_STATE_DIR=os.path.join(self.d, "state"), **GIT_ENV)
        self.env.pop("HEAVY_RUN_SLOT", None)
        self.register = os.path.join(self.d, "state", "heavy", "runs.jsonl")
        self.git(".", "init", "-q", "--bare", "-b", "main", "origin.git")
        self.git(".", "clone", "-q", "origin.git", "team")
        self.commit("team", START)
        self.git("team", "push", "-q", "origin", "HEAD:main")
        self.git(".", "clone", "-q", "origin.git", "wt")
        self.git("wt", "checkout", "-q", "-b", "feat/x")
        self.commit("wt", {"src/shared.py": "A = 2\n"})
        self.wt = os.path.join(self.d, "wt")

    def git(self, repo, *a):
        r = subprocess.run(["git", "-C", os.path.join(self.d, repo), *a], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, f"git {a}: {r.stderr}")
        return r.stdout.strip()

    def commit(self, repo, files):
        for rel, text in files.items():
            path = os.path.join(self.d, repo, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if text is None:
                os.remove(path)
                continue
            with open(path, "wb") as f:
                f.write(text if isinstance(text, bytes) else text.encode())
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", "x")

    def base_moves(self, files):
        self.commit("team", files)
        self.git("team", "push", "-q", "origin", "HEAD:main")
        self.git("wt", "fetch", "-q", "origin")

    def heavy(self, name="pre-pr", cmd=("true",), folder=".", again=("--again", "test")):
        r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "heavy_run.py"), "run", "--name", name, "--repo",
                            self.wt, "--base", "origin/main", *again, "--", *cmd], capture_output=True, text=True,
                           env=self.env, cwd=os.path.join(self.wt, folder))
        return r.returncode

    def green(self):
        self.assertEqual(self.heavy(), 0)
        return self.git("wt", "rev-parse", "HEAD")

    def call(self, *a):
        r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "rerun_scope.py"), *a], capture_output=True,
                           text=True, env=self.env)
        self.assertNotIn("Traceback", r.stdout + r.stderr)
        return r.returncode, r.stdout, r.stderr

    def scope(self, answer, *words, cmd=("true",)):
        code, out, err = self.call("--repo", self.wt, "--base", "origin/main", "--gate", "pre-pr", "--", *cmd)
        self.assertEqual((code, out.split(":")[0]), ({"delta": 0, "full": 1}[answer], answer), out + err)
        for w in words:
            self.assertIn(w, out)
        return out

    def after(self, files, answer, *words):
        """The answer for one more commit, which is then taken back."""
        self.commit("wt", files)
        try:
            return self.scope(answer, *words)
        finally:
            self.git("wt", "reset", "-q", "--hard", "HEAD~1")

    # ---- case C

    def test_two_style_fixes_in_a_test_simulator_are_a_delta(self):
        sha = self.green()
        out = self.after({SIM: "import sys\n\n\ndef reply(code):\n    return code\n"}, "delta", sha[:9], SIM)
        self.assertIn("tests of the area", out)
        self.assertIn("local linter", out)
        self.assertIn("quality server", out)

    def test_one_line_in_an_authentication_path_is_full(self):
        self.green()
        self.after({"src/auth/login.py": "LIMIT = 4\n"}, "full", "src/auth/login.py", "**/auth/**")
        self.after({"src/auth/login.py": "LIMIT = 4\n", SIM: "x = 1\n"}, "full", "src/auth/login.py")

    # ---- no green run to start from

    def test_with_no_green_run_on_record_it_is_full(self):
        self.scope("full", "no run of pre-pr")
        self.assertEqual(self.heavy("other"), 0)
        self.scope("full", "no run of pre-pr")

    def test_a_red_run_after_the_green_one_is_full(self):
        self.green()
        self.assertEqual(self.heavy(cmd=("false",)), 1)
        self.scope("full", "not green")

    def test_the_green_run_of_another_worktree_does_not_count(self):
        self.green()
        self.git(".", "clone", "-q", "origin.git", "other")
        self.wt = os.path.join(self.d, "other")
        self.scope("full", "no run of pre-pr")

    def test_a_record_with_no_commit_or_with_a_lost_one_is_full(self):
        self.green()
        with open(self.register, encoding="utf-8") as f:
            rec = json.loads(f.read().splitlines()[-1])
        for commit in (None, "0" * 40, "--output=x", 7):
            with open(self.register, "w", encoding="utf-8") as f:
                f.write(json.dumps({k: v for k, v in dict(rec, commit=commit).items() if v is not None}) + "\n")
            self.scope("full", "commit")

    # ---- what asks for the full run again

    def test_dependency_migration_build_test_and_ci_configuration_are_full(self):
        self.green()
        for path in ("package.json", "pnpm-lock.yaml", "web/yarn.lock", "pyproject.toml", "db/migrations/002_x.py", "db/x.sql",
                     "vite.config.ts", "tsconfig.build.json", "Makefile", "tests/conftest.py", "tests/jest.config.js", "pytest.ini",
                     "tests/package.json", ".github/workflows/ci.yml", ".gitlab-ci.yml", "Dockerfile", ".eslintrc.json",
                     "src/payments.py", "api/webhook_in.py", "AGENTS.md"):
            with self.subTest(path=path):
                self.after({path: "{}\n"}, "full", path)

    def test_a_name_never_hides_what_the_file_is(self):
        """Each of these was once read as plain code, a test or a licence."""
        self.green()
        for path in ("src/licenses/auth/check.py", "src/billing/license_payment.py", "src/licenses/run.sh", "mix.exs", "Package.swift",
                     "conanfile.py", "project/Dependencies.scala", "vendor/lib/x.go", "gulpfile.js", "Gruntfile.js", "esbuild.js",
                     "build.mjs", "scripts/build.js", "vitest.setup.ts", "vitest.workspace.ts", "cypress/support/e2e.ts",
                     "config/test.exs", "tests/compose.yaml", "tests/setup.sh", "tests/.env", "tests/fixtures/db.sql",
                     "db/schema.rb", "src/migration/0002.ts", "wdio.conf.ts", "src/test-setup.ts",
                     "src/testSetup.ts", "tests/settings.py", "tests/playwright.json", "buildSrc/src/main/kotlin/Deps.kt",
                     "third-party/x.js", "ci/run.py", "scripts/ci.js", "scripts/run_tests.py", "tasks.py", "dodo.py", "src/login.ts", "src/jwt.ts", "src/refund.ts"):
            with self.subTest(path=path):
                self.after({path: "x = 1\n"}, "full", path)
        self.base_moves({"mix.exs": "x\n"})
        self.scope("full", "origin/main", "mix.exs")

    def test_a_narrow_command_under_the_name_of_the_gate_is_no_green_full_run(self):
        self.assertEqual(self.heavy(cmd=("true", "only-one-test")), 0)
        self.scope("full", "another command")
        self.green()
        self.scope("delta")

    def test_a_type_nobody_listed_and_a_link_are_full(self):
        self.green()
        self.after({"config/settings.yaml": "a: 1\n"}, "full", "config/settings.yaml")
        self.after({"src/table.bin": b"\0\1\2"}, "full", "src/table.bin")
        self.after({"src/report/table.py": b"\0\1\2"}, "full", "src/report/table.py")
        self.after({"src/logo.png": b"\0\1\2"}, "full", "src/logo.png")
        os.symlink("shared.py", os.path.join(self.wt, "src/link.py"))
        self.after({}, "full", "src/link.py")

    def test_a_weaker_test_or_check_is_full(self):
        self.green()
        self.after({SIM: "import os  # noqa\n"}, "full", SIM)
        self.after({"tests/test_reply.py": "import pytest\n\n\ndef test_ok():\n    pytest.skip('later')\n\n\ndef test_ko():\n    pass\n"},
                   "full", "tests/test_reply.py")
        self.after({"tests/test_reply.py": "def test_ok():\n    assert True\n"}, "full", "tests/test_reply.py")
        self.after({"tests/test_reply.py": "def test_ok():\n    print()\n\n\ndef test_ko():\n    assert True\n"}, "full", "tests/test_reply.py")
        self.after({"tests/test_reply.py": None}, "full", "tests/test_reply.py")

    def test_a_destructive_statement_or_a_large_change_is_full(self):
        self.green()
        self.after({"src/report/table.py": 'q = "DROP TABLE x"\n'}, "full", "src/report/table.py")
        for line in ('run("DELETE FROM users")', 'op.drop_table("users")', 'run("rm -rf /data")'):
            self.after({"src/report/table.py": line + "\n"}, "full", "src/report/table.py")
        self.after({"src/report/table.py": "a = 1\n" * 301}, "full", "changed lines")

    def test_other_names_of_access_money_and_tools_are_full(self):
        self.green()
        for path in ("src/authentication/service.py", "src/authorization/service.py", "src/authz/service.py", "src/acl/rules.py",
                     "src/mfa/verify.py", "src/checkout/charge.py", "src/ledger/transfer.py", "src/totp.py", "src/oidc.py", "src/passkeys.py", "src/signature.py",
                     "src/signup.py", "src/withdraw.py", "src/db/versions/0002_x.py",
                     ".pnpmfile.cjs", ".yarn/releases/yarn-4.cjs", "external/zlib/inflate.c", ".storybook/main.ts", "src/plan.mdx"):
            with self.subTest(path=path):
                self.after({path: "x = 1\n"}, "full", path)
        self.after({"src/authors/list.py": "x = 1\n"}, "delta", "src/authors/list.py")
        for line in ("q = 'ALTER TABLE orders ADD COLUMN x int'", "run('rm -fr /data')", "shutil.rmtree(DATA)", "x = eval(a)  # nosemgrep",
                     "x = eval(a)  # pylint: disable=eval-used"):
            with self.subTest(line=line):
                self.after({"src/report/table.py": line + "\n"}, "full", "src/report/table.py")

    def test_an_assertion_that_leaves_and_does_not_come_back_the_same_is_full(self):
        js, two, py = "tests/total.test.ts", "tests/one.test.ts", "tests/test_total.py"
        old = {js: "it('sums', () => {\n  expect(total(1, 2)).toBe(3)\n})\n",
               two: "it('sums', () => {\n  expect(a()).toBe(1); expect(b()).toBe(2)\n})\n",
               py: "import pytest\n\n\n" "@pytest.mark.parametrize('a,b', [\n    (1, 1),\n    (2, 4),\n])\ndef test_sq(a, b):\n"
                   "    assert sq(a) == b\n\n\nclass TestTotal:\n    def test_sum(self):\n        assert total(1, 2) == 3\n",
               "tests/total_test.rs": "#[test]\nfn sums() {\n    assert_eq!(total(), 3);\n}\n",
               "tests/TotalTest.java": "class TotalTest {\n  @Test\n  void sums() { assertEquals(3, total()); }\n}\n",
               "tests/__snapshots__/a.snap": "total: 3\n", "spec/total_spec.rb": "it 'sums' do\n  expect(total(1, 2)).to eq(3)\nend\n",
               "e2e/cart.ts": "test('sums', () => {\n  expect(total()).toBe(3)\n})\n",
               "App.Tests/TotalTest.cs": "[Fact]\npublic void Sums() { Assert.Equal(3, T()); }\n"}
        self.commit("wt", old)
        self.green()
        for name, path, a, b in (
                ("commented out", js, "  expect", "  // expect"), ("whole test commented out", js, "it(", "// it("),
                ("block comment", js, "it(", "/*\nit("), ("one of two on a line", two, "; expect(b()).toBe(2)", ""),
                ("another expected value", js, "toBe(3)", "toBe(4)"), ("always true", py, "assert total(1, 2) == 3", "assert True"),
                ("commented out in Python", py, "assert total", "pass  # assert total"), ("rows of a table", py, "    (2, 4),\n", ""),
                ("a class no runner collects", py, "class TestTotal", "class Total"), ("an early return", py, "        assert", "        return\n        assert"),
                ("inside a string", py, "class TestTotal", '"""\nclass TestTotal'), ("this.skip", js, "  expect", "  this.skip()\n  expect"),
                ("@skip", py, "    def test_sum", "    @skip('later')\n    def test_sum"), ("#[ignore]", "tests/total_test.rs", "#[test]\n", "#[test]\n#[ignore]\n"),
                ("@Ignore", "tests/TotalTest.java", "  @Test\n", "  @Ignore\n  @Test\n"), ("snapshot", "tests/__snapshots__/a.snap", "3", "4"),
                ("spec of Ruby", "spec/total_spec.rb", "eq(3)", "eq(4)")):
            with self.subTest(name=name):
                self.assertIn(a, old[path])
                self.after({path: old[path].replace(a, b)}, "full", path)
        for path in ("spec/total_spec.rb", "e2e/cart.ts", "App.Tests/TotalTest.cs", "tests/__snapshots__/a.snap", "src/report/table.py"):
            with self.subTest(deleted=path):
                self.after({path: None}, "full", path)

    def test_the_paths_of_the_owner_count_in_tests_and_in_documents_too(self):
        rules = {"version": 1, "paths": {"T4": ["tests/contract/**"], "T7": ["docs/runbooks/**"]}, "pii_paths": ["tests/data/**"]}
        self.base_moves({".agent/risk-paths.json": json.dumps(rules)})
        self.git("wt", "merge", "-q", "origin/main")
        self.green()
        for path in ("tests/contract/api.py", "docs/runbooks/r.md", "tests/data/p.json"):
            with self.subTest(path=path):
                self.after({path: "x = 1\n"}, "full", path)

    def test_the_file_behind_a_link_has_the_risk_of_the_link(self):
        self.commit("wt", {"docs/rules.md": "a\n", "shared/fix.py": "x = 1\n", "shared/lib/a.py": "x = 1\n"})
        os.symlink("docs/rules.md", os.path.join(self.wt, "AGENTS.md"))
        os.symlink("../shared/fix.py", os.path.join(self.wt, "tests/conftest.py"))
        os.symlink("../shared/lib", os.path.join(self.wt, "src/crypto"))
        self.commit("wt", {})
        self.green()
        for path, link in (("docs/rules.md", "AGENTS.md"), ("shared/fix.py", "tests/conftest.py"), ("shared/lib/a.py", "src/crypto")):
            with self.subTest(path=path):
                self.after({path: "x = 2\n"}, "full", path, link)

    def test_a_green_run_of_a_subfolder_is_no_green_full_run(self):
        self.commit("wt", {"check.sh": "exit 1\n", "src/check.sh": "exit 0\n"})
        cmd = ("sh", "check.sh")
        self.assertEqual(self.heavy(cmd=cmd), 1)
        self.assertEqual(self.heavy(cmd=cmd, folder="src"), 0)
        self.scope("full", "src", cmd=cmd)

    def test_a_green_run_of_a_subfolder_does_not_stop_the_one_of_the_root(self):
        """heavy_run.py answers a green gate without running it: the folder is part of what was green."""
        self.assertEqual(self.heavy(folder="src"), 0)
        self.assertEqual(self.heavy(again=()), 0)
        with open(self.register, encoding="utf-8") as f:
            self.assertEqual([json.loads(line)["folder"] for line in f], ["src", "."])
        self.scope("delta")

    def test_a_record_after_a_cut_line_is_not_lost(self):
        self.green()
        with open(self.register, "a", encoding="utf-8") as f:
            f.write('{"name": "pre')
        self.assertEqual(self.heavy(cmd=("false",)), 1)
        self.scope("full", "register")

    def scan(self, out):
        """The scan for secrets that the answer prints, as a command."""
        line = next(x for x in out.splitlines() if "gitleaks git" in x)
        return shlex.split(line[line.index("gitleaks git"):].split(";")[0])

    def test_every_delta_with_new_commits_scans_them_for_secrets_from_any_folder(self):
        """Also when a commit takes the secret back: the push sends the history."""
        token = "gh" + "p_" + "".join(random.Random(7).choices(string.ascii_letters + string.digits, k=36))
        sha = self.green()
        self.commit("wt", {"tests/fixtures/u.json": f'{{"token": "{token}"}}\n'})
        first = self.scan(self.scope("delta"))
        self.commit("wt", {"tests/fixtures/u.json": None})
        undone = self.scan(self.scope("delta"))
        self.base_moves({"src/report/table.py": "ROWS = 11\n"})
        for cmd in (first, undone, self.scan(self.scope("delta"))):
            self.assertEqual(cmd, ["gitleaks", "git", "--redact", f"--log-opts={sha}..HEAD", os.path.realpath(self.wt)])
            if shutil.which("gitleaks"):
                self.assertEqual(subprocess.run(cmd, cwd=self.d, capture_output=True, env=self.env).returncode, 1)

    def test_a_file_name_in_the_line_of_the_linter_is_one_word(self):
        self.green()
        out = self.after({"tests/a;touch x;.py": "x = 1\n"}, "delta")
        self.assertIn("'tests/a;touch x;.py'", out)

    def test_a_record_with_no_folder_says_how_to_run_again(self):
        self.green()
        with open(self.register, encoding="utf-8") as f:
            rec = json.loads(f.read())
        del rec["folder"]
        with open(self.register, "w", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        self.scope("full", "--again")

    # ---- what does not

    def test_plain_code_tests_and_documents_are_a_delta(self):
        self.green()
        for path in ("src/report/table.py", "tests/auth/test_login.py", "tests/fixtures/reply.json", "docs/auth/guide.md",
                     "README.md", "tools/lint_names.py", "LICENSE"):
            with self.subTest(path=path):
                self.after({path: "x = 1\n"}, "delta", path)

    def test_a_renamed_test_is_a_delta(self):
        self.green()
        self.after({"tests/test_reply.py": "def test_ok():\n    assert True\n\n\ndef test_refused():\n    assert True\n"}, "delta")

    def test_the_same_content_is_a_delta_with_nothing_to_run(self):
        self.green()
        self.scope("delta", "nothing changed")

    def test_the_change_counts_from_the_green_commit_not_from_the_last_delta(self):
        self.green()
        self.commit("wt", {"src/auth/login.py": "LIMIT = 4\n"})
        self.after({SIM: "x = 1\n"}, "full", "src/auth/login.py")

    # ---- the base

    def test_a_base_that_moved_counts_only_in_those_files_or_in_ours(self):
        self.green()
        self.base_moves({"src/report/table.py": "ROWS = 11\n"})
        self.scope("delta")
        self.assertIn("1 file", self.scope("delta"))
        self.assertNotIn("Nothing to run", self.scope("delta"))
        self.base_moves({"src/shared.py": "A = 9\n"})
        self.scope("full", "origin/main", "src/shared.py")

    def test_a_base_that_moved_in_a_lockfile_is_full(self):
        self.green()
        self.base_moves({"yarn.lock": "x\n"})
        self.scope("full", "origin/main", "yarn.lock")

    def test_an_old_base_and_open_work_are_full(self):
        self.green()
        self.commit("team", {"README.md": "# New\n"})
        self.git("team", "push", "-q", "origin", "HEAD:main")
        self.scope("full", "fetch")
        self.git("wt", "fetch", "-q", "origin")
        self.scope("delta")
        with open(os.path.join(self.wt, SIM), "a", encoding="utf-8") as f:
            f.write("y = 1\n")
        self.scope("full", "uncommitted")

    # ---- the paths of the repository

    def test_the_risk_paths_come_from_the_base_never_from_the_branch(self):
        rules = {"version": 1, "paths": {"T5": ["src/report/**"]}, "exclude_defaults": ["**/models/**"]}
        self.base_moves({".agent/risk-paths.json": json.dumps(rules)})
        self.git("wt", "merge", "-q", "origin/main")
        self.commit("wt", {".agent/risk-paths.json": json.dumps({"version": 1, "exclude_defaults": ["**/auth/**"]})})
        self.green()
        self.after({"src/report/table.py": "ROWS = 12\n"}, "full", "src/report/table.py")
        self.after({"src/auth/login.py": "LIMIT = 5\n"}, "full", "src/auth/login.py")
        self.after({"src/models/name.py": "A = 1\n"}, "delta")

    def test_rules_that_cannot_be_read_are_full(self):
        self.base_moves({".agent/risk-paths.json": "{"})
        self.git("wt", "merge", "-q", "origin/main")
        self.green()
        self.after({SIM: "x = 1\n"}, "full")

    # ---- usage

    def test_bad_input_exits_2_with_no_answer(self):
        ok, cmd = ["--repo", self.wt, "--base", "origin/main", "--gate", "pre-pr"], ["--", "true"]
        for a in ([], ok, [*ok, "--"], [*ok[:4], *cmd], [*ok[2:], *cmd], [*ok, "--gate", "x", *cmd], [*ok, "--nope", *cmd],
                  ["--repo", self.d, *ok[2:], *cmd], ["--repo", self.wt + "/none", *ok[2:], *cmd],
                  [*ok[:2], "--base", "HEAD", *ok[4:], *cmd], [*ok[:-1], "", *cmd]):
            with self.subTest(a=a):
                code, out, err = self.call(*a)
                self.assertEqual((code, out), (2, ""), err)
                self.assertTrue(err.strip())


if __name__ == "__main__":
    unittest.main(verbosity=1)
