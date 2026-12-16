"""Input tests of scripts/fidelity.mjs that need no browser: the prototype opened is the approved one
(SKILL.md step 7: "it refuses another sha256"; references/fidelity.md), in every form the input takes.

Run: python3 -I core/design/design-first/tests/test_fidelity_input.py
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIDELITY = os.path.join(HERE, "scripts", "fidelity.mjs")
TMP = tempfile.mkdtemp(prefix="fidelity-")
NODE = shutil.which("node")


def write(name, text):
    p = os.path.join(TMP, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


APPROVED = "<h1>Title A</h1>\n"
SHA = hashlib.sha256(APPROVED.encode()).hexdigest()
PROTO = write("proto.html", "<h1>Title B</h1>\n")  # edited after the approval


def run(prototype, sha=SHA):
    spec = {"url": "http://127.0.0.1:9/", "prototype": prototype,
            "elements": [{"name": "title", "selector": "h1", "props": ["font-size"]}]}
    if sha is not None:
        spec["prototypeSha256"] = sha
    r = subprocess.run([NODE, FIDELITY, "--spec", write("spec.json", json.dumps(spec)), "--out",
                        os.path.join(TMP, "out")], capture_output=True, text=True, cwd=TMP,
                       env=dict(os.environ, NODE_PATH=""), timeout=60)
    return r.returncode, r.stdout + r.stderr


@unittest.skipUnless(NODE, "node not installed")
class PrototypeHash(unittest.TestCase):
    def test_plain_path_of_an_edited_prototype_is_refused(self):
        code, out = run(PROTO)
        self.assertEqual(code, 2, out)
        self.assertIn("not the approved prototype", out)

    def test_file_url_of_an_edited_prototype_is_refused(self):
        code, out = run(pathlib.Path(PROTO).as_uri())
        self.assertEqual(code, 2, out)
        self.assertIn("not the approved prototype", out)

    def test_file_url_with_a_state_query_is_checked_too(self):
        code, out = run(pathlib.Path(PROTO).as_uri() + "?state=empty")
        self.assertEqual(code, 2, out)
        self.assertIn("not the approved prototype", out)

    def test_prototype_without_the_approved_hash_is_refused(self):
        code, out = run(PROTO, sha=None)
        self.assertEqual(code, 2, out)
        self.assertIn("prototypeSha256", out)

    def test_approved_file_passes_the_hash_check(self):
        ok = write("approved.html", APPROVED)
        code, out = run(pathlib.Path(ok).as_uri() + "?state=empty")
        self.assertNotIn("not the approved prototype", out)
        self.assertNotIn("prototypeSha256", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
