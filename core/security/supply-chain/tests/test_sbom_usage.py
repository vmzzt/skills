"""sbom.sh: an option without its value is a usage error (exit 2), never an endless loop.

Source: the script header ("Exit: ... 2 usage error") and AGENTS.md (usage error: short message on
stderr, exit 2). `sbom.sh . --out` used to loop forever: `shift 2` fails with one word left.

Run: python3 -I core/security/supply-chain/tests/test_sbom_usage.py
"""
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "sbom.sh")


def run(*args):
    d = tempfile.mkdtemp(prefix="sbom-")
    try:
        r = subprocess.run(["bash", SCRIPT, *args], capture_output=True, text=True, timeout=5, cwd=d)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    return r.returncode, r.stdout + r.stderr


class Usage(unittest.TestCase):
    def test_option_without_value_exits_2(self):
        for opt in ("--out", "--format", "--image"):
            with self.subTest(opt=opt):
                code, out = run(".", opt)
                self.assertEqual(code, 2, out)
                self.assertIn(opt, out)

    def test_option_with_empty_value_exits_2(self):
        for opt in ("--out", "--image"):
            with self.subTest(opt=opt):
                code, out = run(".", opt, "")
                self.assertEqual(code, 2, out)

    def test_unknown_option_exits_2(self):
        code, _ = run(".", "--nope")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
