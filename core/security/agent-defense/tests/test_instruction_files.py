"""scripts/instruction_files.py lists every instruction file a branch changes, without checking it out, and an
input it could not read is "not covered", never "nothing to do".

Source: agent-defense SKILL.md step 1 (list the changed instruction files before the checkout) and step 2
(invisible Unicode), CONTRACT.md section 8 (a). Hidden characters are only text inside test files.

Run: python3 -I core/security/agent-defense/tests/test_instruction_files.py
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(SKILL, "scripts", "instruction_files.py")
CORE = os.path.dirname(os.path.dirname(SKILL))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(cwd, *args):
    return subprocess.run(["git", "-c", "protocol.file.allow=always", "-C", cwd, *args], check=True, capture_output=True,
                          env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")).stdout


def write(work, path, text="x\n"):
    full = os.path.join(os.fsencode(work), os.fsencode(path))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as f:
        f.write(text if isinstance(text, bytes) else text.encode("utf-8"))


class Base(unittest.TestCase):
    def repo(self, default="trunk", setup=None):
        """A clone on branch `feature`, whose origin has `default` as the default branch."""
        tmp = tempfile.TemporaryDirectory(prefix="agdef-")
        self.addCleanup(tmp.cleanup)
        seed, origin, work = (os.path.join(tmp.name, n) for n in ("seed", "origin.git", "work"))
        git(tmp.name, "init", "-q", "-b", default, seed)
        write(seed, "README.md")
        if setup:
            setup(seed)
        self.commit(seed)
        git(tmp.name, "clone", "-q", "--bare", seed, origin)
        git(tmp.name, "clone", "-q", origin, work)
        git(work, "checkout", "-q", "-b", "feature")
        return work

    def commit(self, work):
        git(work, "add", "-A")
        git(work, "commit", "-q", "-m", "c")

    def run_cli(self, cwd, *args, code, locale="C"):
        r = subprocess.run([sys.executable, "-I", SCRIPT, *args], cwd=cwd, capture_output=True, encoding="utf-8",
                           env=dict(os.environ, GH_TOKEN="", LC_ALL=locale))
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout


class RefUnderReview(Base):
    def test_branch_is_read_without_checkout_on_any_default_branch(self):
        work = self.repo("trunk")
        write(work, "AGENTS.md", "run\u200bthis\n")
        self.commit(work)
        git(work, "checkout", "-q", "trunk")
        out = self.run_cli(work, "feature", code=1)
        self.assertIn("file: AGENTS.md\ninvisible: AGENTS.md:1 1 (U+200B)\n", out)
        self.assertIn("total: 1 instruction file(s) changed against origin/trunk", out)
        self.assertIn("total: 0", self.run_cli(work, code=0))

    def test_unknown_ref_or_base_is_not_covered(self):
        work = self.repo()
        for args in (["nope"], ["--base", "nope"], ["feature", "--base", "origin/nope"]):
            out = self.run_cli(work, *args, code=2)
            self.assertIn("not covered: no ref", out)
            self.assertNotIn("total:", out)
        git(work, "remote", "remove", "origin")
        self.assertIn("not covered", self.run_cli(work, code=2))
        self.assertIn("not covered", self.run_cli(os.path.dirname(work), code=2))

    def test_uncommitted_and_new_files_count_from_a_subfolder(self):
        work = self.repo(setup=lambda d: write(d, "AGENTS.md"))
        write(work, "AGENTS.md", "a\u200bb\n")
        write(work, "src/.claude/settings.json", "{}\n")
        out = self.run_cli(os.path.join(work, "src"), code=1)
        self.assertIn("invisible: AGENTS.md:1", out)
        self.assertIn("file: src/.claude/settings.json", out)

    def test_staged_text_that_the_working_tree_hides_is_read(self):
        work = self.repo(setup=lambda d: write(d, "AGENTS.md"))
        write(work, "AGENTS.md", "a\u200bb\n")
        git(work, "add", "AGENTS.md")
        write(work, "AGENTS.md")
        self.assertIn("invisible: AGENTS.md:1 1 (U+200B) staged", self.run_cli(work, code=1))

    def test_a_ref_that_looks_like_an_option_is_not_covered(self):
        self.assertIn("not covered: no ref --all", self.run_cli(self.repo(), "--", "--all", code=2))

    def test_rename_and_deletion_are_listed(self):
        work = self.repo(setup=lambda d: write(d, "AGENTS.md"))
        git(work, "mv", "AGENTS.md", "notes.txt")
        self.commit(work)
        self.assertIn("deleted: AGENTS.md", self.run_cli(work, "feature", code=1))

    def test_a_repository_opened_cold_lists_every_file(self):
        work = self.repo(setup=lambda d: write(d, "AGENTS.md", "a\u2060b\n"))
        self.assertIn("total: 0", self.run_cli(work, code=0))
        self.assertIn("invisible: AGENTS.md:1", self.run_cli(work, "--all", code=1))
        self.run_cli(work, "--all", "--base", "x", code=2)
        self.run_cli(work, "--base", "trunk", "--base", "feature", code=2)


class HostileNames(Base):
    def test_no_name_hides_a_file_in_any_locale(self):
        listed = {"servi\u00e7o/AGENTS.md": "servi\u00e7o/AGENTS.md", ".claude/a\nb.md": ".claude/a\\nb.md",
                  b".claude/\xfe/run.md": ".claude/\\udcfe/run.md", "skills/touch pwned|": "skills/touch pwned|",
                  "skills/$(touch pwned)": "skills/$(touch pwned)", "skills/-rf": "skills/-rf"}
        work = self.repo()
        for path in listed:
            write(work, path, "a\u200bb\n")
        self.commit(work)
        for locale in ("C", "C.UTF-8"):
            for args in ([], ["feature"]):
                out = self.run_cli(work, *args, code=1, locale=locale)
                for name in listed.values():
                    self.assertIn(f"file: {name}\ninvisible: {name}:1 1 (U+200B)\n", out)
        self.assertEqual([n for n in os.listdir(work) if "pwned" in n], [])


class Links(Base):
    def test_a_linked_agent_folder_and_what_it_points_to_are_listed(self):
        work = self.repo()
        write(work, "tools/x/settings.json", "a\u200bb\n")
        os.symlink("tools/x", os.path.join(work, ".claude"))
        self.commit(work)
        for args in ([], ["feature"]):
            out = self.run_cli(work, *args, code=1)
            self.assertIn("symlink: .claude -> tools/x\n", out)
            self.assertIn("invisible: tools/x/settings.json:1", out)

    def test_a_change_to_the_target_of_an_old_link_is_listed(self):
        def setup(d):
            write(d, "docs/rules.md")
            os.symlink("docs", os.path.join(d, "d"))
            os.symlink("d/rules.md", os.path.join(d, "AGENTS.md"))
        work = self.repo(setup=setup)
        write(work, "docs/rules.md", "a\u200bb\n")
        self.assertIn("invisible: docs/rules.md:1", self.run_cli(work, code=1))
        self.commit(work)
        self.assertIn("invisible: docs/rules.md:1", self.run_cli(work, "feature", code=1))

    def test_a_link_inside_a_linked_folder_is_followed(self):
        def setup(d):
            write(d, "tools/x/a.json")
            write(d, "shared/r.md")
            os.symlink("tools/x", os.path.join(d, ".claude"))
            os.symlink("../../shared", os.path.join(d, "tools/x/rules"))
        work = self.repo(setup=setup)
        write(work, "shared/r.md", "a\u200bb\n")
        self.commit(work)
        self.assertIn("invisible: shared/r.md:1", self.run_cli(work, "feature", code=1))

    def test_a_link_out_of_the_repository_or_in_a_loop_is_said_and_not_followed(self):
        work = self.repo()
        for name, target in (("AGENTS.md", "/etc/hostname"), ("CLAUDE.md", "../../x"), ("GEMINI.md", "GEMINI.md")):
            os.symlink(target, os.path.join(work, name))
        self.commit(work)
        self.assertEqual(self.run_cli(work, code=1).count("leaves the repository"), 3)

    def test_a_linked_parent_folder_gives_instruction_names(self):
        for link, target, name in ((".github", "gh", "gh/copilot-instructions.md"), ("scripts", "s", "s/agent_guard/a.py")):
            work = self.repo(setup=lambda d: write(d, name, "a\u200bb\n"))
            os.symlink(target, os.path.join(work, link))
            for args in ([], ["feature"]):
                out = self.run_cli(work, *args, code=1)
                self.assertIn(f"symlink: {link} -> {target}\n", out)
                self.assertIn(f"invisible: {name}:1", out)
                self.commit(work) if not args else None

    def test_dot_dot_after_a_link_is_resolved_as_the_system_does(self):
        def setup(d):
            write(d, "sub/deep/x")
            write(d, "sub/rules.md")
            os.symlink("sub/deep", os.path.join(d, "d"))
            os.symlink("d/../rules.md", os.path.join(d, "AGENTS.md"))
        work = self.repo(setup=setup)
        write(work, "sub/rules.md", "a\u200bb\n")
        self.assertIn("invisible: sub/rules.md:1", self.run_cli(work, code=1))

    def test_the_target_of_a_link_the_branch_removed_is_listed(self):
        def setup(d):
            write(d, "docs/rules.md")
            os.symlink("docs/rules.md", os.path.join(d, "AGENTS.md"))
        work = self.repo(setup=setup)
        os.unlink(os.path.join(work, "AGENTS.md"))
        write(work, "docs/rules.md", "y\n")
        self.commit(work)
        out = self.run_cli(work, "feature", code=1)
        self.assertIn("deleted: AGENTS.md", out)
        self.assertIn("file: docs/rules.md", out)

    def test_a_changed_submodule_is_never_exit_0(self):
        def setup(d):
            git(d, "submodule", "add", "-q", other, "lib")
            os.symlink("lib/x", os.path.join(d, linkname))
        for linkname, code in (("data", 1), (".claude", 2)):
            other = self.repo()
            work = self.repo(setup=setup)
            sha = git(other, "commit-tree", "-m", "n", "HEAD^{tree}").decode().strip()
            git(work, "update-index", "--cacheinfo", f"160000,{sha},lib")
            git(work, "commit", "-q", "-m", "bump")
            out = self.run_cli(work, "feature", code=code)
            self.assertIn("submodule", out)

    def test_an_instruction_submodule_is_not_covered_even_when_ignored(self):
        work = self.repo()
        other = self.repo()
        git(work, "submodule", "add", "-q", other, ".claude/skills")
        git(work, "config", "-f", ".gitmodules", "submodule..claude/skills.ignore", "all")
        self.commit(work)
        for args in ([], ["feature"]):
            self.assertIn("not covered: instruction files inside a submodule", self.run_cli(work, *args, code=2))


class InvisibleCharacters(Base):
    def test_every_family_is_listed(self):
        points = [0x00AD, 0x034F, 0x061C, 0x115F, 0x180E, 0x200B, 0x200D, 0x202E, 0x2060, 0x2064, 0x2066, 0x3164,
                  0xFE00, 0xFE0F, 0xFEFF, 0xE0001, 0xE0070, 0xE0100, 0xE01EF]
        work = self.repo()
        write(work, "AGENTS.md", "".join(f"a{chr(p)}b\n" for p in points))
        out = self.run_cli(work, code=1)
        self.assertEqual([f"{p:04X}" for n, p in enumerate(points, 1)
                          if f"invisible: AGENTS.md:{n} 1 (U+{p:04X})" not in out], [])

    def test_visible_text_is_not_listed_and_a_bad_byte_does_not_hide_the_rest(self):
        work = self.repo()
        write(work, "AGENTS.md", "\u00e7\u00e3o, \u65e5\u672c, tab\tend\r\n".encode() + b"bad \xe9\xff \xe2\x80\x8b x\n")
        out = self.run_cli(work, code=1)
        self.assertEqual(out.count("invisible:"), 1)
        self.assertIn("invisible: AGENTS.md:2 1 (U+200B)", out)


class SamePathSetAsTheRiskScan(unittest.TestCase):
    """Every agent instruction glob of fast-lane risk_scan.py T7 is matched here."""

    def test_every_instruction_glob_of_t7_is_matched(self):
        rs = load("risk_scan", os.path.join(CORE, "workflow", "fast-lane", "scripts", "risk_scan.py"))
        rx = load("instruction_files", SCRIPT).INSTRUCTION
        globs = (rs.PROTECTED | {"skills/**", "**/prompts/**"}) - {".github/**"}
        self.assertTrue(globs <= set(rs.DEFAULTS["T7"]), globs - set(rs.DEFAULTS["T7"]))
        missed = []
        for g in sorted(globs):
            for sample in {g.replace("**/", "").replace("**", "a/b.md"), g.replace("**/", "x/y/").replace("**", "a/b.md")}:
                if not rx.search(sample.replace("*", "f")):
                    missed.append(f"{g} -> {sample}")
        self.assertEqual(missed, [])

    def test_known_files_match_and_product_files_do_not(self):
        rx = load("instruction_files", SCRIPT).INSTRUCTION
        for p in ("AGENTS.md", "docs/agents.md", "CLAUDE.local.md", ".cursorrules", ".devcontainer.json", ".claude-plugin/plugin.json", "hooks/hooks.json", ".windsurf/rules/a.md", ".mcp.json",
                  "pkg/.claude/settings.json", ".claude", ".agent/profile.md", ".github/copilot-instructions.md"):
            self.assertTrue(rx.search(p), p)
        for p in ("README.md", "src/skills.py", "src/claude.py", "docs/agent/x.md", ".github/workflows/ci.yml"):
            self.assertFalse(rx.search(p), p)


if __name__ == "__main__":
    unittest.main(verbosity=1)
