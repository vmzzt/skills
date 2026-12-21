"""Usage tests of scripts/shot.mjs and scripts/board.mjs: an option the script does not know is bad
input (exit 2, AGENTS.md), never a capture that is not the one asked. No browser: the check comes first.

Run: python3 -I core/communication/work-communication/tests/test_capture_args.py
"""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
SHOT = ["--url", "http://127.0.0.1:9/", "--name", "before", "--build", "abc1234", "--build-url", "/version"]
BOARD = ["--dir", "none", "--title", "t", "--left", "a.png", "--left-label", "BEFORE"]


@unittest.skipUnless(NODE, "node not installed")
class Options(unittest.TestCase):
    def test_unknown_repeated_or_empty_option_is_refused(self):
        out = os.path.join(tempfile.mkdtemp(prefix="capture-args-"), "out")
        for script, base in (("shot.mjs", SHOT), ("board.mjs", BOARD)):
            for extra, name in ((["--theme", "light"], "--theme"), (["--Out", "x"], "--Out"), (["--out", out], "--out"), (["light"], "light")):
                r = subprocess.run([NODE, os.path.join(HERE, "scripts", script), *base, "--out", out, *extra],
                                   capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 2, f"{script} {extra}: {r.stdout}{r.stderr}")
                self.assertIn(name, r.stderr.splitlines()[0], script)
            r = subprocess.run([NODE, os.path.join(HERE, "scripts", script), *base, "--out"], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 2, r.stderr)


if __name__ == "__main__":
    unittest.main()
