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


if __name__ == "__main__":
    unittest.main()
