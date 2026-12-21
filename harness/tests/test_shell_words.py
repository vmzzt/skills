"""Tests of harness/shell_words.py: which commands a Bash line runs, and in which folder.

Sources: the review of PR 111 (a text or a heredoc that cites a command is not that command; `cd` of the
same line decides the folder; `bash -c` runs its text) and the shell grammar of bash(1).

Run: python3 -I harness/tests/test_shell_words.py
"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shell_words import commands  # noqa: E402


def words(text, cwd="/w"):
    return [c.words for c in commands(text, cwd)]


def where(text, name, cwd="/w"):
    return [c.cwd for c in commands(text, cwd) if c.words[0] == name]


class ShellWords(unittest.TestCase):
    def test_separators_and_quotes(self):
        self.assertEqual(words("a 1 && b '2; c' | d \"3 && e\"; f"),
                         [["a", "1"], ["b", "2; c"], ["d", "3 && e"], ["f"]])
        self.assertEqual(words("a 1\nb 2 # c 3\nd"), [["a", "1"], ["b", "2"], ["d"]])
        self.assertEqual(words("a \\\n b"), [["a", "b"]])
        self.assertEqual(words("a x#y"), [["a", "x#y"]])
        self.assertEqual(words("a $'x\\'y; z'"), [["a", "x'y; z"]])

    def test_heredoc_text_is_not_a_command(self):
        for head in ("cat <<'EOF' > f", "cat <<EOF > f"):
            self.assertEqual([w[0] for w in words(head + "\ngit commit -m x\n\tEOF\nEOF\nls")], ["cat", "ls"], head)
        # bash(1): with <<- the leading tabs of the closing line are dropped
        self.assertEqual([w[0] for w in words("cat <<-EOF\n\tgit commit\n\tEOF\nls")], ["cat", "ls"])

    def test_heredoc_read_by_a_shell_is_a_script(self):
        self.assertIn(["git", "commit"], words("bash <<'EOF'\ngit commit\nEOF"))

    def test_two_heredocs_and_a_here_string(self):
        self.assertEqual([w[0] for w in words("a <<X <<Y\ngit 1\nX\ngit 2\nY\nb <<< 'git 3'\nc")], ["a", "b", "c"])

    def test_substitutions_run(self):
        self.assertIn(["git", "commit"], words("echo \"$(git commit)\""))
        self.assertIn(["git", "commit"], words("echo `git commit`"))
        self.assertIn(["git", "commit"], words("cat <<EOF\n$(git commit)\nEOF"))
        self.assertNotIn(["git", "commit"], words("echo '$(git commit)'"))
        self.assertNotIn(["git", "commit"], words("cat <<'EOF'\n$(git commit)\nEOF"))
        self.assertEqual(words("echo $((1 + 2))"), [["echo", "$((1 + 2))"]])

    def test_wrappers_and_nested_shells(self):
        for text in ("sudo -u me git commit", "FOO=1 git commit", "env A=1 git commit", "timeout 5 git commit",
                     "bash -c 'git commit'", "bash -lc \"cd x && git commit\"", "eval 'git commit'",
                     "if true; then git commit; fi", "( git commit )", "{ git commit; }", "! git commit",
                     "nohup git commit", "time git commit", "nice -n 5 git commit", "/usr/bin/git commit"):
            self.assertTrue(any(os.path.basename(w[0]) == "git" and w[1:] == ["commit"] for w in words(text)), text)

    def test_redirections_are_not_words(self):
        self.assertEqual(words("a > f 2>&1 b < g"), [["a", "b"]])
        self.assertEqual(words("a &> f"), [["a"]])

    def test_folder_follows_cd(self):
        self.assertEqual(where("cd /r && git x", "git"), ["/r"])
        self.assertEqual(where("cd sub; git x", "git"), ["/w/sub"])
        self.assertEqual(where("D=/r; cd \"$D/a\" && git x", "git"), ["/r/a"])
        self.assertEqual(where("(cd /r && git x); git y", "git"), ["/r", "/w"])
        self.assertEqual(where("cd /r && bash -c 'git x'", "git"), ["/r"])
        self.assertEqual(where("x=$(cd /r && git a); git b", "git"), ["/r", "/w"])
        # a folder only the shell knows
        self.assertEqual(where("cd \"$(mktemp -d)\" && git x", "git"), [None])
        self.assertEqual(where("cd $UNSET && git x", "git"), [None])
        self.assertEqual(where("cd $UNSET && cd /r && git x", "git"), ["/r"])

    def test_unclosed_text_never_raises(self):
        for text in ("a 'b", "a \"b $(c", "a <<EOF\nb", "a `b", "a (b", ")", "", "a $(("):
            commands(text, "/w")

    def test_cost_is_linear(self):
        t = time.time()
        commands("echo \"" + "$(a " * 60 + "x" + ")" * 60 + "\"; " + "git status; " * 5000, "/w")
        commands("cat <<'EOF'\n" + "line of text\n" * 20000 + "EOF\n", "/w")
        self.assertLess(time.time() - t, 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
