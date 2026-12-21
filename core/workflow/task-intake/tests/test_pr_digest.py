#!/usr/bin/env python3
"""pr_digest.py: a malformed list is a usage error (AGENTS.md: short message on stderr, exit 2, never a
traceback); the shape `gh pr list --json` prints is a digest.

Run: python3 -I core/workflow/task-intake/tests/test_pr_digest.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "pr_digest.py")
GOOD = {"number": 1, "title": "t", "state": "MERGED", "createdAt": "2026-11-01T10:00:00Z",
        "mergedAt": "2026-11-03T10:00:00Z", "mergeable": "UNKNOWN", "files": [{"path": "src/a.py"}],
        "comments": [{"body": "keep it"}], "reviews": [{"state": "APPROVED", "body": ""}]}


def run(data):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "prs.json")
        with open(p, "w") as f:
            json.dump(data, f)
        return subprocess.run([sys.executable, "-I", SCRIPT, p, "--now", "2026-12-01"],
                              capture_output=True, text=True)


class Shape(unittest.TestCase):
    def test_malformed_items_are_usage_errors(self):
        bad = {
            "item is text": "a", "bad date": {**GOOD, "createdAt": "yesterday"},
            "date is a number": {**GOOD, "mergedAt": 5}, "files are text": {**GOOD, "files": ["a.py"]},
            "path is null": {**GOOD, "files": [{"path": None}]}, "reviews is a number": {**GOOD, "reviews": 5},
            "comment is text": {**GOOD, "comments": ["x"]}, "body is a number": {**GOOD, "comments": [{"body": 5}]},
            "title is a number": {**GOOD, "title": 5},
        }
        for name, item in bad.items():
            with self.subTest(name):
                r = run([GOOD, item])
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn("item 2", r.stderr)
                self.assertNotIn("Traceback", r.stderr)
                self.assertEqual(r.stdout, "")

    def test_the_gh_shape_and_null_fields_pass(self):
        r = run([GOOD, {**GOOD, "number": 2, "mergedAt": None, "files": None, "comments": [{"body": None}], "reviews": None}])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("| #1 | MERGED | 2 |", r.stdout)
        self.assertIn("prs=2", r.stdout)


if __name__ == "__main__":
    unittest.main()
