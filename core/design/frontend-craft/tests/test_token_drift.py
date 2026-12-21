"""Check the token-drift gate against repository diffs (cases.md design-system token guard)."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "token-drift.sh"


class TokenDrift(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        (self.repo / "tokens").mkdir()
        (self.repo / "ui").mkdir()
        (self.repo / "tokens" / "palette.css").write_text("a { color: #abcdef; }\n")
        (self.repo / "ui" / "panel.css").write_text("a { display: block; }\n")
        self.git("add", ".")
        self.git("-c", "commit.gpgsign=false", "commit", "-qm", "base")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

    def scan(self, cwd, *args, env=None):
        return subprocess.run([SCRIPT, "--base", "main", "--tokens", "tokens", *args],
                              cwd=cwd, env=env, capture_output=True, text=True)

    def test_moving_a_token_value_outside_tokens_counts_as_an_addition(self):
        self.git("config", "diff.renames", "true")
        self.git("mv", "tokens/palette.css", "ui/palette.css")
        result = self.scan(self.repo)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("raw design values added outside tokens: 1", result.stdout)

    def test_rename_into_a_checked_extension_counts_as_an_addition(self):
        self.git("config", "diff.renames", "true")
        (self.repo / "ui" / "palette.txt").write_text("a { color: #abcdef; }\n")
        self.git("add", ".")
        self.git("-c", "commit.gpgsign=false", "commit", "-qm", "add palette")
        self.git("mv", "ui/palette.txt", "ui/palette.css")
        result = self.scan(self.repo)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("raw design values added outside tokens: 1", result.stdout)

    def test_hidden_paths_prevent_an_ok_verdict(self):
        self.git("update-index", "--assume-unchanged", "ui/panel.css")
        (self.repo / "ui" / "panel.css").write_text("a { color: #abcdef; }\n")
        result = self.scan(self.repo)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("OK", result.stdout)

    def test_subdirectory_and_diff_relative_do_not_hide_other_changes(self):
        self.git("config", "diff.relative", "true")
        (self.repo / "ui" / "panel.css").write_text("a { color: #abcdef; }\n")
        result = self.scan(self.repo / "tokens")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_git_dir_does_not_replace_the_worktree(self):
        (self.repo / "ui" / "panel.css").write_text("a { color: #abcdef; }\n")
        result = self.scan(self.repo, env=dict(os.environ, GIT_DIR=str(self.repo / "missing")))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_git_diff_failure_cannot_produce_ok(self):
        rev = self.git("rev-parse", "HEAD:ui/panel.css").stdout.decode().strip()
        (self.repo / ".git" / "objects" / rev[:2] / rev[2:]).unlink()
        (self.repo / "ui" / "panel.css").write_text("a { color: #abcdef; }\n")
        result = self.scan(self.repo)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("OK", result.stdout)

    def panel(self, text, name="ui/panel.css"):
        (self.repo / name).write_text(text)
        self.git("add", "-N", ".")
        return self.scan(self.repo)

    def test_untracked_file_prevents_an_ok_verdict(self):
        (self.repo / "ui" / "new.css").write_text("a { color: #ff0000; padding: 13px; }\n")
        result = self.scan(self.repo)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("OK", result.stdout)
        self.assertIn("ui/new.css", result.stderr)
        self.assertIn("git add -N", result.stderr)
        self.git("add", "-N", ".")
        result = self.scan(self.repo)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("outside tokens: 2", result.stdout)

    def test_untracked_file_the_gate_does_not_measure_is_not_a_stop(self):
        (self.repo / "ui" / "notes.txt").write_text("#ff0000\n")
        (self.repo / "tokens" / "dark.css").write_text("a { color: #ff0000; }\n")
        self.assertEqual(self.scan(self.repo).returncode, 0)

    def test_what_the_design_system_allows_is_not_drift(self):
        # design-system.md section 3: borders 1 px; a media or container query cannot read var()
        for line in ("a { border:1px solid var(--border); }", "a { border-bottom-width: 1px; }",
                     "@media (min-width: 768px) {", "@container card (width > 420.5px) {"):
            result = self.panel(line + "\n")
            self.assertEqual(result.returncode, 0, line + result.stdout + result.stderr)
        result = self.panel("const s = { borderTop: '1px solid var(--border)' };\n", "ui/a.tsx")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_raw_values_next_to_what_is_allowed_still_count(self):
        for line, n in (("a { padding:13px; }", 1), ("a { border: 2px solid var(--b); }", 1), ("a { border: 1px solid #ff0000; }", 1),
                        ("a { border-radius: 1px; }", 1), ("@media (min-width: 768px) { a { padding: 13px; } }", 1),
                        ("a { border: 11px solid var(--b); }", 1)):
            result = self.panel(line + "\n")
            self.assertEqual(result.returncode, 1, line + result.stdout + result.stderr)
            self.assertIn(f"outside tokens: {n} ", result.stdout, line)

    def test_every_color_notation_counts(self):
        for value in ("oklch(0.7 0.1 200)", "lab(50% 40 59)", "color(display-p3 1 0 0)", "hwb(194 0% 0%)", "#333", "#000000",
                      "oklch(from var(--a) l c h)"):
            result = self.panel(f"a {{ color: {value}; }}\n")
            self.assertEqual(result.returncode, 1, value + result.stdout + result.stderr)
        result = self.panel("const a = { color: '#333' };\n", "ui/a.tsx")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        for name, text in (("ui/a.vue", "<style> a { color: #000000; } </style>\n"), ("ui/b.tsx", "  border: 2em solid #333;\n")):
            result = self.panel(text, name)
            self.assertIn(f"b/{name}: #", result.stdout, name)

    def test_a_filter_that_fails_is_never_ok(self):
        fake = self.repo / ".git" / "bin"
        fake.mkdir()
        (fake / "sed").write_text("#!/bin/sh\nexit 1\n")
        (fake / "sed").chmod(0o755)
        (self.repo / "ui" / "panel.css").write_text("a { color: #ff0000; }\n")
        result = self.scan(self.repo, env=dict(os.environ, PATH=f"{fake}:{os.environ['PATH']}"))
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("OK", result.stdout)

    def test_an_issue_number_is_not_a_color(self):
        self.assertEqual(self.panel("a { display: flex; } /* see #1234 */\n").returncode, 0)
        self.assertEqual(self.panel("// see #1234, colab(x)\n", "ui/a.tsx").returncode, 0)


if __name__ == "__main__":
    unittest.main()
