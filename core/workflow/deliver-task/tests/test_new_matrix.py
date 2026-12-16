"""Tests of scripts/new_matrix.py: where the matrix goes, from every profile form the templates document.

Run: python3 -I core/workflow/deliver-task/tests/test_new_matrix.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "new_matrix.py")


class NewMatrix(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def profile(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def run_script(self, *args):
        return subprocess.run([sys.executable, "-I", SCRIPT, *args], cwd=self.dir,
                              capture_output=True, text=True)

    def created(self, rel):
        return os.path.isfile(os.path.join(self.dir, rel))

    def test_block_form(self):
        p = self.profile("profile.md", "```yaml\nrecords:\n  matrix: \"docs/{card}/req.md\"\n```\n")
        r = self.run_script("T1", "--profile", p)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.created("docs/T1/req.md"))

    def test_inline_form_of_the_minimal_template(self):
        p = self.profile("profile.md", "```yaml\nproject: {name: \"x\"}\n"
                         "records: {matrix: \"notes/<task>/matrix.md\"}   # comment\n```\n")
        r = self.run_script("T2", "--profile", p)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.created("notes/T2/matrix.md"))
        self.assertFalse(self.created(".agent/matrix/T2.md"))

    def test_inline_form_with_other_keys_first(self):
        p = self.profile("profile.md", "records: {decisions: \"d\", matrix: 'm/{task}.md'}\n")
        r = self.run_script("T3", "--profile", p)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.created("m/T3.md"))

    def test_profile_section_of_agents_md(self):
        text = ("# Agents\n\nmatrix: \"wrong/outside.md\"\n\n## Profile\n\n```yaml\n"
                "records: {matrix: \"inside/<task>.md\"}\n```\n\n## Other\n\nmatrix: \"wrong2.md\"\n")
        p = self.profile("AGENTS.md", text)
        r = self.run_script("T4", "--profile", p)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.created("inside/T4.md"))

    def test_profile_section_of_claude_md_block_form(self):
        p = self.profile("CLAUDE.md", "## Profile\n```yaml\nrecords:\n  matrix: \"c/<task>.md\"\n```\n")
        r = self.run_script("T5", "--profile", p)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.created("c/T5.md"))

    def test_no_matrix_key_uses_the_default(self):
        p = self.profile("profile.md", "records: {decisions: \"d\"}\n")
        r = self.run_script("T6", "--profile", p)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.created(".agent/matrix/T6.md"))

    def test_unreadable_profile_fails_with_a_message(self):
        r = self.run_script("T7", "--profile", os.path.join(self.dir, "missing.md"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("cannot read profile", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertFalse(self.created(".agent/matrix/T7.md"))

    def test_agents_md_without_profile_section_fails(self):
        p = self.profile("AGENTS.md", "# Agents\n\nno profile here\n")
        r = self.run_script("T8", "--profile", p)
        self.assertEqual(r.returncode, 2)
        self.assertIn("## Profile", r.stderr)
        self.assertFalse(self.created(".agent/matrix/T8.md"))

    def test_an_option_given_twice_is_a_usage_error(self):
        r = self.run_script("T12", "--out", "a.md", "--out", "b.md")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertFalse(self.created("b.md"))

    def test_existing_matrix_is_never_overwritten(self):
        p = self.profile("profile.md", "records: {matrix: \"x/<task>.md\"}\n")
        self.assertEqual(self.run_script("T9", "--profile", p).returncode, 0)
        r = self.run_script("T9", "--profile", p)
        self.assertEqual(r.returncode, 1)
        self.assertIn("already exists", r.stderr)


class NewMatrixAtTheBase(unittest.TestCase):
    """START.md section 3 and deliver-task Step 0: the profile is read as the base has it; the
    matrix of a task goes where the base profile says, never where the branch moved it."""

    def test_records_matrix_comes_from_the_base_not_the_branch(self):
        GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(GIT + ["init", "-q", d], check=True)
            os.makedirs(os.path.join(d, ".agent"))
            prof = os.path.join(d, ".agent", "profile.md")
            open(prof, "w").write('records:\n  matrix: "A/<task>.md"\n')
            subprocess.run(GIT + ["-C", d, "add", "-A"], check=True)
            subprocess.run(GIT + ["-C", d, "commit", "-qm", "base"], check=True)
            base = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            open(prof, "w").write('records:\n  matrix: "B/<task>.md"\n')
            r = subprocess.run([sys.executable, "-I", SCRIPT, "T10", "--base", base], cwd=d,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(os.path.isfile(os.path.join(d, "A", "T10.md")))
            self.assertFalse(os.path.exists(os.path.join(d, "B")))
            r = subprocess.run([sys.executable, "-I", SCRIPT, "T11", "--profile", prof], cwd=d,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("--base", r.stderr)


class OneRecipe(unittest.TestCase):
    """deliver-task Step 1 item 7 and task-intake Step 2 create the same file: every recipe of
    new_matrix.py in the skills reads records.matrix of the profile at the base (--base <base>), so two
    skills never write the matrix in two places."""

    def test_every_new_matrix_recipe_reads_the_profile_at_the_base(self):
        import re
        core = os.path.dirname(os.path.dirname(HERE))
        bad = []
        for dp, _, fs in os.walk(core):
            for f in fs:
                if not f.endswith(".md"):
                    continue
                path = os.path.join(dp, f)
                for cmd in re.findall(r"`([^`]*new_matrix\.py[^`]*)`", open(path, encoding="utf-8").read()):
                    if "<task" in cmd and "--base <base>" not in cmd:
                        bad.append(f"{os.path.relpath(path, core)}: {cmd}")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
