#!/usr/bin/env python3
"""review_record.py: a verdict recorded with a patch id survives a rebase (new diff hash, same patch)
and dies when the patch changes. Rule: review step 7 and ship-wave `patch_id_check.py`.

Run: python3 -I core/workflow/review/tests/test_review_record_patch.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "review_record.py")


def run(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class PatchBound(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.d = self.t.name

    def tearDown(self):
        self.t.cleanup()

    def rec(self, **kw):
        a = ["record", "--hash", kw.get("hash", "h1"), "--verdict", kw.get("verdict", "merge"),
             "--round", "1", "--risk", "R1"]
        if "patch" in kw:
            a += ["--patch-id", kw["patch"]]
        return run(self.d, *a)

    def test_rebase_same_patch_keeps_the_verdict(self):
        self.assertEqual(self.rec(patch="p1")[0], 0)
        code, out = run(self.d, "check", "--hash", "h2-after-rebase", "--patch-id", "p1")
        self.assertEqual(code, 0, out)
        self.assertIn("patch", out)

    def test_changed_patch_voids_the_verdict(self):
        self.rec(patch="p1")
        code, out = run(self.d, "check", "--hash", "h2", "--patch-id", "p2")
        self.assertEqual(code, 1, out)

    def test_record_without_patch_id_still_binds_to_the_hash_only(self):
        self.rec()
        self.assertEqual(run(self.d, "check", "--hash", "h1")[0], 0)
        self.assertEqual(run(self.d, "check", "--hash", "h2", "--patch-id", "p1")[0], 1)

    def test_a_blocking_verdict_does_not_survive_by_patch(self):
        self.rec(verdict="block", patch="p1")
        self.assertEqual(run(self.d, "check", "--hash", "h2", "--patch-id", "p1")[0], 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
