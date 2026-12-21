"""Tests of scripts/risk_scan.py against throwaway git repositories.

Run: python3 -I core/workflow/fast-lane/tests/test_risk_scan.py
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "risk_scan.py")
CFG = ".agent/risk-paths.json"
ENV = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null",
           GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
os.environ.update({k: ENV[k] for k in ENV if k.startswith("GIT_")})

spec = importlib.util.spec_from_file_location("risk_scan", SCRIPT)
risk_scan = importlib.util.module_from_spec(spec)
sys.modules["risk_scan"] = risk_scan
spec.loader.exec_module(risk_scan)


def triggers(result, hint=False):
    return {s["trigger"] for s in result["signals"] if (s["origin"] == "hint") == hint}


class Base(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp(prefix="risk-scan-")
        self.addCleanup(shutil.rmtree, self.repo, True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "commit.gpgsign", "false")
        self.write("README.md", "base\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("switch", "-qc", "work")

    def git(self, *args):
        return subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True,
                              text=True, env=ENV).stdout

    def write(self, path, text="x\n"):
        f = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w") as fh:
            fh.write(text)

    def commit(self, files):
        for p, t in files.items():
            self.write(p, t)
        self.git("add", "-A")
        self.git("commit", "-qm", "change")
        return risk_scan.scan(self.repo, "main", "HEAD")

    def reset(self):
        """Back to a clean work branch at main, so a subTest sees only its own change."""
        self.git("switch", "-q", "main")
        self.git("switch", "-qC", "work")

    def advance_main(self):
        """Fast-forward main to the current work branch, then come back."""
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--ff-only", "work")
        self.git("switch", "-q", "work")

    def set_base_config(self, raw, branch, commit_change=True):
        self.git("switch", "-q", "main")
        self.write(CFG, raw)
        self.git("add", "-A")
        self.git("commit", "-qm", "config")
        self.git("switch", "-qc", branch)
        if commit_change:
            self.write("src/a.py", "x\n")
            self.git("add", "-A")
            self.git("commit", "-qm", "c")

    def scan_main(self, *args, base="main"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = risk_scan.main(["--repo", self.repo, "--base", base, *args])
        return code, json.loads(out.getvalue())


class Levels(Base):
    def test_docs_only_is_r0(self):
        r = self.commit({"docs/guide.md": "hello\n"})
        self.assertEqual(r["minimum"], "R0")
        self.assertEqual(r["signals"], [])
        self.assertNotIn("n", r["minimum"])

    def test_plain_code_is_r1(self):
        r = self.commit({"src/util/format.py": "def f():\n    return 1\n"})
        self.assertEqual(r["minimum"], "R1")

    def test_sensitive_path_forces_r3(self):
        cases = [
            ("app/migrations/0042_add_cpf.py", "T3"),
            ("src/auth/jwt.py", "T4"),
            ("app/core/tenant_filter.py", "T4"),
            ("src/guards/admin.ts", "T4"),
            ("app/permissions/roles.py", "T4"),
            (".github/workflows/ci.yml", "T7"),
            ("deploy/Dockerfile", "T7"),
            ("CLAUDE.md", "T7"),
            ("skills/brief/SKILL.md", "T7"),
            ("prompts/reviewer.md", "T7"),
            (".agent/profile.md", "T7"),
            ("config/secrets.py", "T4"),
            ("api/.env.production", "T4"),
            ("app/billing/calc.py", "T5"),
        ]
        for path, trigger in cases:
            with self.subTest(path=path):
                self.reset()
                r = self.commit({path: "change\n"})
                self.assertIn(trigger, triggers(r))
                self.assertEqual(r["minimum"], "R3")

    def test_review_md_is_not_a_default(self):
        for path in ("REVIEW.md", "docs-config.yaml"):
            with self.subTest(path=path):
                self.reset()
                r = self.commit({path: "change\n"})
                self.assertNotIn("T7", triggers(r))

    def test_platform_hotspot_is_a_hint_that_asks_for_the_platform_job(self):
        # a Linux-green diff that touches paths, line endings, file locks or git plumbing is not proof
        # for a product that installs on Windows or macOS (Akita pr-post-audit; review Step 0)
        cases = {
            "path join with a separator constant": "import os\nx = os.sep.join(parts)\n",
            "realpath": "p = os.path.realpath(user)\n",
            "file lock": "fcntl.flock(fd, fcntl.LOCK_EX)\n",
            "git plumbing": "subprocess.run(['git', 'update-ref', ref, sha])\n",
            "crlf line ending": "line one\r\nline two\r\n",
        }
        for name, body in cases.items():
            with self.subTest(name):
                self.reset()
                r = self.commit({"src/io.py": body})
                self.assertIn("PLATFORM", triggers(r, hint=True), r["signals"])
                self.assertNotIn("PLATFORM", triggers(r), r["signals"])
                self.assertEqual(r["minimum"], "R1", "a hint never raises the level")

    def test_plain_code_has_no_platform_hint(self):
        r = self.commit({"src/calc.py": "def add(a, b):\n    return a + b\n"})
        self.assertNotIn("PLATFORM", triggers(r, hint=True))

    def test_hint_is_reported_but_does_not_raise(self):
        for path, trigger in [("api/payments/refund.py", "T5"), ("app/webhooks/stripe.py", "T11")]:
            with self.subTest(path=path):
                self.reset()
                r = self.commit({path: "change\n"})
                self.assertIn(trigger, triggers(r, hint=True))
                self.assertEqual(r["minimum"], "R1")

    def test_large_change_by_lines_and_lockfile_not_counted(self):
        r = self.commit({"package-lock.json": "l\n" * 5000, "src/a.py": "a\n" * 100})
        self.assertEqual(r["lines_changed"], 100)
        self.assertNotIn("T10", triggers(r))
        r = self.commit({"src/b.py": "b\n" * 250})
        self.assertIn("T10", triggers(r))
        self.assertEqual(r["minimum"], "R2")

    def test_large_diff_asks_to_split(self):
        r = self.commit({"src/big.py": "a\n" * 450})
        self.assertTrue(any("split" in w for w in r["warnings"]))

    def test_glob_semantics(self):
        g = risk_scan.glob_to_regex
        self.assertTrue(g("**/auth/**").match("auth/x.py"))
        self.assertTrue(g("**/auth/**").match("a/b/auth/c/d.py"))
        self.assertFalse(g("src/*.py").match("src/a/b.py"))
        self.assertTrue(g("**/Dockerfile*").match("Dockerfile.prod"))
        self.assertTrue(g("CLAUDE.md").match("claude.md"))


class Config(Base):
    def test_repo_config_comes_from_base_not_head(self):
        # The branch tries to declare its own rules: they must not apply, and the edit is T7.
        cfg = {"version": 1, "paths": {"T4": ["src/core/**"]}}
        r = self.commit({CFG: json.dumps(cfg), "src/core/access.py": "x\n"})
        self.assertIn("T7", triggers(r))
        self.assertFalse(any(s["trigger"] == "T4" for s in r["signals"]))

    def test_repo_config_on_base_adds_paths_and_services(self):
        cfg = {"version": 1, "paths": {"T4": ["src/core/**"]}, "pii_paths": ["app/models/person*.py"],
               "services": ["api/**", "worker/**"]}
        self.set_base_config(json.dumps(cfg), "work2", commit_change=False)
        r = self.commit({"src/core/access.py": "x\n", "app/models/person_doc.py": "x\n",
                         "api/x.py": "x\n", "worker/y.py": "y\n"})
        self.assertIn("T4", triggers(r))
        self.assertIn("T6", triggers(r, hint=True))
        services = [s for s in r["signals"] if s["trigger"] == "T10"]
        self.assertTrue(services and services[0]["forces"] == "R3")

    def test_bad_config_fails_closed(self):
        self.set_base_config(json.dumps({"paths": {"T4": "not-a-list"}}), "work3")
        code, out = self.scan_main()
        self.assertEqual(code, 2)
        self.assertEqual(out["minimum"], "R3")

    def test_any_bad_config_fails_closed_with_json(self):
        raws = [
            '{"paths": ["a"]}', '{"large_lines": null}', '{"large_lines": true}',
            '{"generated": [123]}', '{"services": "api/**"}', '{"version": 2}',
            '{"paths": {"T9": ["x/**"]}}', '{"paths": {"T4": ["src/{auth,guards}/**"]}}',
            '{"paths": {"T4": ["./src/**"]}}', '[1, 2]', 'not json',
        ]
        for i, raw in enumerate(raws):
            with self.subTest(raw=raw):
                self.reset()
                self.set_base_config(raw, f"bad{i}")
                code, out = self.scan_main()
                self.assertEqual(code, 2)
                self.assertEqual(out["minimum"], "R3")
                self.assertTrue(out["error"])

    def test_unknown_base_fails_closed(self):
        code, out = self.scan_main(base="no-such-ref")
        self.assertEqual(code, 2)
        self.assertEqual(out["minimum"], "R3")

    def test_agent_config_cannot_be_excluded(self):
        for i, glob in enumerate([CFG, ".agent/profile.md", ".github/**", "CLAUDE.md", "**/SKILL.md"]):
            with self.subTest(glob=glob):
                self.reset()
                self.set_base_config(json.dumps({"exclude_defaults": [glob]}), f"w11{i}")
                code, out = self.scan_main()
                self.assertEqual(code, 2)
                self.assertEqual(out["minimum"], "R3")

    def test_config_t8_path_forces_r3(self):
        self.set_base_config(json.dumps({"paths": {"T8": ["deps/manifest.lst"]}}), "w12",
                             commit_change=False)
        r = self.commit({"deps/manifest.lst": "newlib==1.0\n"})
        self.assertIn("T8", triggers(r))
        self.assertEqual(r["minimum"], "R3")

    def test_config_hint_trigger_paths_are_verified(self):
        self.set_base_config(json.dumps({"paths": {"T5": ["app/billing2/**"]}}), "w5",
                             commit_change=False)
        r = self.commit({"app/billing2/invoice.py": "x\n"})
        self.assertIn("T5", triggers(r))
        self.assertEqual(r["minimum"], "R3")

    def test_one_service_is_not_large(self):
        self.set_base_config(json.dumps({"services": ["api/**", "worker/**"]}), "w6",
                             commit_change=False)
        r = self.commit({"api/a.py": "x\n", "api/b.py": "y\n"})
        self.assertNotIn("T10", triggers(r))

    def test_generated_files_from_config_are_not_counted(self):
        self.set_base_config(json.dumps({"generated": ["**/*.gen.ts"]}), "w7", commit_change=False)
        r = self.commit({"web/api.gen.ts": "g\n" * 900, "web/a.ts": "a\n" * 10})
        self.assertEqual(r["lines_changed"], 10)
        self.assertNotIn("T10", triggers(r))

    def test_exclude_defaults_drops_a_default_glob(self):
        self.set_base_config(json.dumps({"exclude_defaults": ["skills/**"]}), "w8",
                             commit_change=False)
        r = self.commit({"skills/catalog/list.py": "x\n"})
        self.assertNotIn("T7", triggers(r))
        self.assertEqual(r["minimum"], "R1")

    def test_exclude_defaults_rejects_unknown_glob(self):
        self.set_base_config(json.dumps({"exclude_defaults": ["src/**"]}), "w9")
        code, out = self.scan_main()
        self.assertEqual(code, 2)
        self.assertEqual(out["minimum"], "R3")

    def test_brackets_are_literal_for_dynamic_routes(self):
        self.set_base_config(json.dumps({"paths": {"T4": ["app/admin/[id]/**"]}}), "w10",
                             commit_change=False)
        r = self.commit({"app/admin/[id]/page.tsx": "x\n"})
        self.assertIn("T4", triggers(r))

    def test_pii_path_is_a_hint_with_floor_r1(self):
        self.set_base_config(json.dumps({"pii_paths": ["app/schemas/person.py"]}), "w13",
                             commit_change=False)
        r = self.commit({"app/schemas/person.py": "email: str\n"})
        self.assertIn("T6", triggers(r, hint=True))
        self.assertNotIn("T6", triggers(r))
        self.assertEqual(r["minimum"], "R1")


class Completeness(Base):
    def test_empty_diff_and_uncommitted_work_warn(self):
        self.write("src/auth/login.py", "x\n")  # not committed
        r = risk_scan.scan(self.repo, "main", "HEAD")
        self.assertEqual(r["files"], 0)
        self.assertTrue(any("empty diff" in w for w in r["warnings"]))
        self.assertTrue(any("untracked" in w for w in r["warnings"]))
        self.assertTrue(r["incomplete"])
        self.assertEqual(r["minimum"], "R3")

    def test_uncommitted_work_exits_3(self):
        self.commit({"src/a.py": "x\n"})
        self.write("src/a.py", "changed but not committed\n")
        code, out = self.scan_main()
        self.assertEqual(code, 3)
        self.assertEqual(out["minimum"], "R3")

    def test_untracked_file_only_warns(self):
        self.commit({"src/a.py": "x\n"})
        self.write("docs/draft.md", "notes\n")
        code, out = self.scan_main()
        self.assertEqual(code, 0)
        self.assertFalse(out["incomplete"])
        self.assertTrue(any("untracked" in w for w in out["warnings"]))

    def test_untracked_non_doc_file_is_incomplete_but_untracked_doc_only_warns(self):
        self.commit({"src/a.py": "x\n"})
        self.write("src/new_feature.py", "x\n")
        code, out = self.scan_main()
        self.assertEqual(code, 3)
        self.assertEqual(out["minimum"], "R3")
        os.remove(os.path.join(self.repo, "src", "new_feature.py"))
        self.write("notes/todo.md", "x\n")
        code, out = self.scan_main()
        self.assertEqual(code, 0)
        self.assertTrue(any("untracked" in w for w in out["warnings"]))

    def test_untracked_sensitive_file_is_incomplete(self):
        self.commit({"src/util.py": "x\n"})
        self.write("src/auth/login.py", "x\n")
        code, out = self.scan_main()
        self.assertEqual(code, 3)
        self.assertTrue(out["incomplete"])
        self.assertEqual(out["minimum"], "R3")

    def test_binary_files_are_reported(self):
        os.makedirs(os.path.join(self.repo, "assets"))
        with open(os.path.join(self.repo, "assets", "big.bin"), "wb") as f:
            f.write(bytes(range(256)) * 10)
        self.git("add", "-A")
        self.git("commit", "-qm", "bin")
        r = risk_scan.scan(self.repo, "main", "HEAD")
        self.assertEqual(r["binary_files"], 1)
        self.assertTrue(any("binary" in w for w in r["warnings"]))

    def test_path_with_tab_and_rename_as_delete_plus_add(self):
        r = self.commit({"src/odd\tname.py": "x\n"})
        self.assertEqual(r["files"], 1)
        os.makedirs(os.path.join(self.repo, "src", "auth"))
        self.git("mv", "README.md", "src/auth/README.md")
        self.git("commit", "-qm", "move")
        r = risk_scan.scan(self.repo, "main", "HEAD")
        self.assertIn("T4", triggers(r))

    def test_user_diff_config_cannot_hide_lines(self):
        self.git("config", "diff.noprefix", "true")
        self.git("config", "core.quotepath", "true")
        r = self.commit({"app/test_a.py": "@pytest.mark.skip\n",
                         "tools/limpa_ção.sql": "DROP TABLE clientes;\n"})
        self.assertIn("T14", triggers(r))
        self.assertIn("T13", triggers(r))
        self.assertEqual(r["minimum"], "R3")

    def test_content_line_starting_with_plus_plus_is_not_a_header(self):
        r = self.commit({"src/x.py": "a = 1\n++ b\nDROP TABLE y;\n"})
        self.assertIn("T13", triggers(r))


class Snapshot(Base):
    def test_empty_and_duplicate_json_manifests_fail_closed(self):
        for manifest in ("", '{"dependencies": {}, "dependencies": {}}'):
            with self.subTest(manifest=manifest):
                self.write("package.json", manifest)
                self.git("add", "package.json")
                self.git("commit", "-qm", "invalid manifest")
                code, result = self.scan_main()
                self.assertEqual((code, result["minimum"]), (2, "R3"))

    def test_binary_diff_is_not_a_clean_scan(self):
        self.commit({"src/check.py": "value = 1\n"})
        self.advance_main()
        self.commit({".gitattributes": "*.py -diff\n", "src/check.py": "value = 2\n"})
        code, result = self.scan_main()
        self.assertEqual((code, result["minimum"]), (3, "R3"))

    def test_deleted_install_script_still_changes_install_behavior(self):
        self.commit({"package.json": '{"scripts": {"install": "node setup.js"}}'})
        self.advance_main()
        result = self.commit({"package.json": '{"scripts": {}}'})
        self.assertIn("T8", triggers(result))

    def test_manifest_must_be_a_regular_blob(self):
        self.commit({"package.json": '{}\n'})
        os.unlink(os.path.join(self.repo, "package.json"))
        os.symlink("{}", os.path.join(self.repo, "package.json"))
        self.git("add", "package.json")
        self.git("commit", "-qm", "change manifest type")
        code, result = self.scan_main()
        self.assertEqual((code, result["minimum"]), (2, "R3"))

    def test_report_keeps_the_head_it_scanned_when_head_moves(self):
        from unittest.mock import patch
        self.commit({"src/auth/check.py": "x\n"})
        original = self.git("rev-parse", "HEAD").strip()
        load = risk_scan.load_config

        def after_resolution(repo, base):
            self.git("update-ref", "HEAD", "main")
            return load(repo, base)

        with patch.object(risk_scan, "load_config", after_resolution):
            result = risk_scan.scan(self.repo, "main", "HEAD")
        self.assertEqual(result["head_sha"], original)
        self.assertIn("T4", triggers(result))
        self.assertTrue(result["incomplete"])

    def test_git_dir_does_not_redirect_explicit_repo(self):
        from unittest.mock import patch
        self.commit({"src/auth/check.py": "x\n"})
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        subprocess.run(["git", "init", "-q", other.name], check=True)
        with patch.dict(os.environ, {"GIT_DIR": os.path.join(other.name, ".git")}):
            code, result = self.scan_main()
        self.assertEqual((code, result["minimum"]), (0, "R3"))

    def test_explicit_current_commit_still_checks_dirty_worktree(self):
        self.commit({"src/util.py": "x\n"})
        self.write("src/util.py", "y\n")
        for ref in ("@", "work", self.git("rev-parse", "HEAD").strip()):
            with self.subTest(ref=ref):
                code, result = self.scan_main("--head", ref)
                self.assertEqual((code, result["minimum"]), (3, "R3"))

    def test_ambiguous_base_is_refused(self):
        self.commit({"src/util.py": "x\n"})
        self.git("tag", "main", "HEAD")
        code, result = self.scan_main()
        self.assertEqual((code, result["minimum"]), (2, "R3"))

    def test_hidden_worktree_file_makes_head_incomplete(self):
        self.commit({"src/util.py": "x\n"})
        self.git("update-index", "--assume-unchanged", "src/util.py")
        self.write("src/util.py", "y\n")
        code, result = self.scan_main()
        self.assertEqual((code, result["minimum"]), (3, "R3"))


class HardToReverse(Base):
    def test_irreversible_sql_forces_r3(self):
        for line in ("DROP TABLE clientes;", "ALTER TABLE cliente DROP COLUMN cpf;",
                     "TRUNCATE TABLE eventos;"):
            with self.subTest(line=line):
                self.reset()
                r = self.commit({"scripts/cleanup.sql": line + "\n"})
                self.assertIn("T13", triggers(r))
                self.assertEqual(r["minimum"], "R3")

    def test_bulk_delete_is_a_hint(self):
        r = self.commit({"app/services/purge.py": "Customer.query.filter(x).delete()\n"})
        self.assertIn("T13", triggers(r, hint=True))
        self.assertEqual(r["minimum"], "R1")

    def test_tailwind_truncate_is_not_irreversible(self):
        r = self.commit({"web/card.tsx": '<p className="truncate text-sm">{name}</p>\n'})
        self.assertNotIn("T13", triggers(r))
        self.assertNotIn("T13", triggers(r, hint=True))

    def test_sql_truncate_is_irreversible(self):
        for i, line in enumerate(["TRUNCATE eventos;", "truncate table logs cascade", "TRUNCATE public.x"]):
            with self.subTest(line=line):
                self.reset()
                r = self.commit({f"db/clean{i}.sql": line + "\n"})
                self.assertIn("T13", triggers(r))

    def test_docs_mentioning_sql_or_noqa_do_not_fire(self):
        r = self.commit({"docs/restore.md": "Run DROP TABLE x then # noqa\n"})
        self.assertNotIn("T13", triggers(r))
        self.assertNotIn("T14", triggers(r))
        self.assertEqual(r["minimum"], "R0")

    def test_truncate_word_is_not_irreversible(self):
        cases = [
            ("src/x.py", "x = 1  # truncate output"),
            ("web/a.ts", "// truncate names"),
            ("web/b.tsx", '<p className="truncate block">'),
            ("src/y.py", "def truncate(text):"),
            ("src/z.py", "    Truncate names."),
        ]
        for i, (path, line) in enumerate(cases):
            with self.subTest(line=line):
                self.reset()
                r = self.commit({f"{i}/{path}": line + "\n"})
                self.assertNotIn("T13", triggers(r))

    def test_truncate_statement_in_code_is_irreversible(self):
        lines = [
            'cursor.execute("TRUNCATE TABLE eventos")',
            "  TRUNCATE eventos, logs RESTART IDENTITY;",
            '"TRUNCATE eventos;"',
            'cur.execute("TRUNCATE eventos")',
            'db.query("TRUNCATE users CASCADE")',
            'cur.execute(f"TRUNCATE {tabela}")',
            "db.query(`TRUNCATE ${t}`)",
            'cur.execute("TRUNCATE %s" % nome)',
        ]
        for i, line in enumerate(lines):
            with self.subTest(line=line):
                self.reset()
                r = self.commit({f"app/jobs/clean{i}.py": line + "\n"})
                self.assertIn("T13", triggers(r))

    def test_root_file_with_space_is_still_a_doc(self):
        r = self.commit({"deploy notes.md": "DROP TABLE old\n"})
        self.assertNotIn("T13", triggers(r))
        self.assertEqual(r["minimum"], "R0")

    def test_bare_upper_truncate_is_a_hint(self):
        r = self.commit({"db/notes.sql": "-- TRUNCATE logs after the export\n"})
        self.assertIn("T13", triggers(r, hint=True))
        self.assertNotIn("T13", triggers(r))

    def test_sql_text_inside_a_test_file_is_only_a_hint(self):
        r = self.commit({"tests/test_cleanup.py": 'SQL = "DROP TABLE clientes;"\n'})
        self.assertNotIn("T13", triggers(r))
        self.assertIn("T13", triggers(r, hint=True))

    def test_destructive_script_under_tests_is_a_hint(self):
        r = self.commit({"tests/e2e/reset_stage.py": 'cur.execute("DROP DATABASE stage")\n'})
        self.assertIn("T13", triggers(r, hint=True))

    def test_routine_version_bump_is_not_verified(self):
        cases = [("go", "v0.0.0-20240101000000-abcdef123456", "v0.0.0-20240301000000-123456abcdef", "go.mod"),
                 ("py", "1.0rc1", "1.0rc2", "requirements.txt"),
                 ("npm", "1.0.0-rc.1+b.5", "1.0.0-rc.2+b.6", "package.json")]
        for kind, old, new, path in cases:
            def body(v):
                if kind == "go":
                    return f"module m\n\nrequire golang.org/x/sys {v}\n"
                if kind == "py":
                    return f"lib=={v}\n"
                return json.dumps({"dependencies": {"lib": v}})
            with self.subTest(kind=kind):
                self.reset()
                self.commit({path: body(old)})
                self.advance_main()
                r = self.commit({path: body(new)})
                self.assertNotIn("T8", triggers(r))


class WeakenedCheck(Base):
    def test_weakened_check_forces_r2(self):
        cases = [
            ("tests/test_calc.py", "@pytest.mark.skip(reason='flaky')"),
            ("src/calc.py", "x = f()  # noqa"),
            ("src/calc.py", "y = g()  # type: ignore"),
            ("web/calc.test.ts", "it.skip('sum', () => {})"),
            ("web/calc.ts", "// @ts-ignore"),
        ]
        for i, (path, line) in enumerate(cases):
            with self.subTest(line=line):
                self.reset()
                r = self.commit({path: line + "\n"})
                self.assertIn("T14", triggers(r))
                self.assertEqual(r["minimum"], "R2")

    def test_removed_test_file_forces_r2(self):
        self.commit({"tests/test_old.py": "def test_x():\n    assert True\n"})
        self.advance_main()
        self.git("rm", "-q", "tests/test_old.py")
        self.git("commit", "-qm", "remove test")
        r = risk_scan.scan(self.repo, "main", "HEAD")
        self.assertIn("T14", triggers(r))
        self.assertEqual(r["minimum"], "R2")

    def test_more_weakened_forms(self):
        lines = [
            "        pytest.skip('later')",
            "        self.skipTest('later')",
            "x = 1  # pragma: no cover",
            "/* istanbul ignore next */",
            "fit('sum', () => {})",
            "it.todo('sum')",
            '[Fact(Skip = "flaky")]',
            '    t.Skipf("later %d", 1)',
        ]
        for i, line in enumerate(lines):
            with self.subTest(line=line):
                self.reset()
                r = self.commit({f"tests/test_more{i}.py": line + "\n"})
                self.assertIn("T14", triggers(r))


class Dependencies(Base):
    def test_new_dependency_is_verified_r3(self):
        self.commit({"package.json": json.dumps({"name": "x", "scripts": {"test": "jest"},
                                                 "dependencies": {"left-pad": "^1.0.0"}})})
        self.advance_main()
        r = self.commit({"package.json": json.dumps({"name": "x", "scripts": {"test": "vitest"},
                                                     "dependencies": {"left-pad": "^1.3.0",
                                                                      "axios": "^1.7.0"}})})
        t8 = [s for s in r["signals"] if s["trigger"] == "T8" and s["origin"] == "verified"]
        self.assertEqual([s["evidence"] for s in t8], ["package.json: axios (new dependency)"])
        self.assertEqual(r["minimum"], "R3")

    def test_manifest_without_dependency_change_is_only_a_hint(self):
        self.commit({"requirements.txt": "django==5.1\n"})
        self.advance_main()
        r = self.commit({"requirements.txt": "django==5.2  # minor bump\n"})
        self.assertIn("T8", triggers(r, hint=True))
        self.assertNotIn("T8", triggers(r))
        self.assertEqual(r["minimum"], "R1")

    def test_major_upgrade_is_verified_r3(self):
        self.commit({"requirements.txt": "django==4.2\n"})
        self.advance_main()
        r = self.commit({"requirements.txt": "django==5.0\n"})
        self.assertTrue(any("major" in s["evidence"] for s in r["signals"] if s["trigger"] == "T8"))
        self.assertEqual(r["minimum"], "R3")

    def test_broken_manifest_fails_closed(self):
        self.write("package.json", "{not json")
        self.git("add", "-A")
        self.git("commit", "-qm", "broken manifest")
        code, out = self.scan_main()
        self.assertEqual(code, 2)
        self.assertEqual(out["minimum"], "R3")

    def test_poetry_list_version_does_not_crash(self):
        base = '[tool.poetry.dependencies]\npython = "^3.11"\nfoo = "^1.0"\n'
        self.commit({"pyproject.toml": base})
        self.advance_main()
        r = self.commit({"pyproject.toml": base.replace(
            'foo = "^1.0"', 'foo = [{version = "^2.0", python = ">=3.11"}]')})
        self.assertTrue(any("foo (major" in s["evidence"] for s in r["signals"]))

    def test_pep508_direct_reference_url_change_is_verified(self):
        for name, base, new in [
            ("requirements.txt", "foo @ https://example.com/a/foo-1.0.tar.gz\n",
             "foo @ https://example.org/b/foo-1.0.tar.gz\n"),
            ("pyproject.toml", '[project]\nname = "x"\ndependencies = ["foo[extra] @ https://example.com/a.whl"]\n',
             '[project]\nname = "x"\ndependencies = ["foo[extra] @ https://example.org/b.whl"]\n'),
        ]:
            with self.subTest(name=name):
                self.reset()
                self.commit({name: base})
                self.advance_main()
                r = self.commit({name: new})
                self.assertTrue(any("foo (major" in s["evidence"] for s in r["signals"]
                                    if s["origin"] == "verified"), r["signals"])
                self.assertEqual(r["minimum"], "R3")

    def test_cargo_workspace_and_target_dependencies_are_read(self):
        base = '[workspace]\nmembers = ["a"]\n'
        self.commit({"Cargo.toml": base})
        self.advance_main()
        r = self.commit({"Cargo.toml": base + '[workspace.dependencies]\nserde = "1"\n'
                         '[target.\'cfg(unix)\'.dependencies]\nlibc = "0.2"\n'
                         '[target.x86_64-pc-windows-gnu.build-dependencies]\ncc = "1"\n'})
        ev = {s["evidence"] for s in r["signals"] if s["origin"] == "verified"}
        for name in ("serde", "libc", "cc"):
            self.assertIn(f"Cargo.toml: {name} (new dependency)", ev)
        self.assertEqual(r["minimum"], "R3")

    def test_destructive_word_in_a_comment_line_is_a_hint(self):
        for path, line in [("scripts/run.sh", "# DROP TABLE users"), ("src/a.py", "# TRUNCATE TABLE t"),
                           ("src/a.js", "// DROP TABLE users"), ("src/a.sql", "-- DROP TABLE users"),
                           ("src/b.sql", "/* DROP TABLE users */"), ("src/c.sql", " * DROP TABLE users")]:
            with self.subTest(path=path):
                self.reset()
                r = self.commit({path: line + "\n"})
                self.assertNotIn("T13", triggers(r), r["signals"])
                self.assertIn("T13", triggers(r, hint=True))
        self.reset()
        r = self.commit({"src/a.py": "x = 1  # then DROP TABLE users\n"})
        self.assertIn("T13", triggers(r))


class HiddenAndIndirect(Base):
    def test_line_separators_cannot_hide_a_signal(self):
        for line, trig in [("pass  # \f noqa", "T14"), ("q = 'a DROP TABLE t'", "T13"),
                           ("y = 1 #\rnoqa", "T14")]:
            with self.subTest(line=repr(line)):
                self.reset()
                r = self.commit({"src/odd.py": line + "\n"})
                self.assertIn(trig, triggers(r))

    def test_more_irreversible_forms_are_hints(self):
        for line in ["await db.users.deleteMany({})", "db.dropDatabase()",
                     "ALTER TABLE t DROP CONSTRAINT fk_x;", "rm -rf /var/data/uploads"]:
            with self.subTest(line=line):
                self.reset()
                r = self.commit({"app/jobs/clean.ts": line + "\n"})
                self.assertIn("T13", triggers(r, hint=True))

    def test_accept_data_loss_is_verified(self):
        r = self.commit({"scripts/deploy_db.sh": "npx prisma db push --accept-data-loss\n"})
        self.assertIn("T13", triggers(r))
        self.assertEqual(r["minimum"], "R3")

    def test_dependency_source_change_is_verified(self):
        for i, spec in enumerate(["npm:evil-lib@1.2.0", "git+https://example.com/x.git#1.2.0", "file:../x"]):
            with self.subTest(spec=spec):
                self.reset()
                name = f"x{i}"
                self.commit({"package.json": json.dumps({"dependencies": {name: "^1.2.0"}})})
                self.advance_main()
                r = self.commit({"package.json": json.dumps({"dependencies": {name: spec}})})
                self.assertTrue(any("source change" in s["evidence"] for s in r["signals"]
                                    if s["trigger"] == "T8"))
                self.assertEqual(r["minimum"], "R3")

    def test_install_script_change_is_verified(self):
        self.commit({"package.json": json.dumps({"scripts": {"test": "jest"}})})
        self.advance_main()
        r = self.commit({"package.json": json.dumps({"scripts": {"test": "jest", "postinstall": "node x.js"}})})
        self.assertTrue(any("install script" in s["evidence"] for s in r["signals"] if s["trigger"] == "T8"))

    def test_coverage_threshold_change_is_a_hint(self):
        r = self.commit({"pyproject.toml": "[tool.coverage.report]\nfail_under = 60\n"})
        self.assertIn("T14", triggers(r, hint=True))

    def test_removed_test_function_is_a_hint(self):
        self.commit({"tests/test_calc.py": "def test_a():\n    assert 1\n\ndef test_b():\n    assert 2\n"})
        self.advance_main()
        r = self.commit({"tests/test_calc.py": "def test_a():\n    assert 1\n"})
        self.assertIn("T14", triggers(r, hint=True))


class NotComments(Base):
    def test_flags_and_statements_are_not_taken_for_comments(self):
        for text in ["npx prisma db push \\\n  --accept-data-loss\n", "*/ DROP TABLE users;\n",
                     "; TRUNCATE TABLE t;\n"]:
            with self.subTest(text=text):
                self.reset()
                r = self.commit({"scripts/deploy_db.sh": text})
                self.assertIn("T13", triggers(r))
                self.assertEqual(r["minimum"], "R3")


class ConfigReadFailsClosed(Base):
    """A versioned risk config that exists but cannot be read is an error (exit 2, R3), never the
    defaults: CONTRACT section 8 (a) and the fail-closed rule of main()."""
    def test_unreadable_config_is_not_absent(self):
        self.set_base_config('{"version": 1}', "cfg")
        real = risk_scan.git

        def broken(repo, *args):
            if args[:1] == ("show",) and args[1].endswith(":" + CFG):
                raise subprocess.CalledProcessError(128, ["git", "show"], b"", b"fatal: unable to read")
            return real(repo, *args)
        risk_scan.git = broken
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = risk_scan.main(["--repo", self.repo, "--base", "main"])
        finally:
            risk_scan.git = real
        self.assertEqual(code, 2, out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["minimum"], "R3")

    def test_absent_config_still_uses_defaults(self):
        r = self.commit({"src/a.py": "x\n"})
        self.assertEqual(r["minimum"], "R1")


class DocumentedGlobs(Base):
    """references/risk-paths.md tells the owner to copy a glob of its table into `exclude_defaults`
    "written exactly": the table and the protected list hold the same text as the script."""
    DOC = open(os.path.join(HERE, "references", "risk-paths.md"), encoding="utf-8").read()

    def row(self, n):
        table = self.DOC.split("## Default sensitive paths")[1]
        cell = next(l for l in table.splitlines() if l.startswith(f"| {n} |")).split("|", 2)[2]
        return set(re.findall(r"`([^`]+)`", cell.split(": a new name")[0]))

    def test_table_equals_the_script(self):
        for n in (3, 4, 5, 7, 8, 11):
            with self.subTest(row=n):
                want = {*risk_scan.DEFAULTS.get(f"T{n}", []), *risk_scan.HINTS.get(f"T{n}", [])}
                self.assertEqual(self.row(n), want)

    def test_protected_list_equals_the_script(self):
        text = self.DOC.split("can never be\n  excluded:")[1].split("\n- `version`")[0]
        self.assertEqual(set(re.findall(r"`([^`]+)`", text)), risk_scan.PROTECTED)

    def test_install_scripts_are_all_named(self):
        for name in risk_scan.INSTALL_SCRIPTS:
            self.assertTrue(f"`{name}`" in self.DOC, name)

    def test_a_manifest_glob_copied_from_the_table_loads(self):
        glob = next(g for g in self.row(8) if "package.json" in g)
        self.set_base_config(json.dumps({"version": 1, "exclude_defaults": [glob]}), "cfg")
        self.assertEqual(risk_scan.load_config(self.repo, "main")["exclude_defaults"], [glob])


if __name__ == "__main__":
    unittest.main()
