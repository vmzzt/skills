#!/usr/bin/env python3
"""find_consumers.sh groups hits by kind (impact-map Step 2: code, test, docs, ...): a test in a folder
at the root of the repository is a `test`, with git (relative paths) and without it, and a
contract or doc with `spec` in its folder or name is not.

Run: python3 -I core/workflow/impact-map/tests/test_find_consumers.py
"""
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "find_consumers.sh")
KINDS = {
    "tests/orders.py": "test", "test/orders.js": "test", "__tests__/orders.js": "test",
    "tests/test_orders.py": "test", "pkg/tests/orders.py": "test", "src/test_orders.py": "test",
    "spec/orders_spec.rb": "test", "src/orders.test.ts": "test",
    "app/orders.py": "code", "src/latest/orders.py": "code", "spec/openapi.yaml": "config",
    "docs/test_plan.md": "docs", "api/openapi_spec.yaml": "config", "docs/product_spec.md": "docs",
}


def kinds(git):
    with tempfile.TemporaryDirectory() as d:
        for path in KINDS:
            f = os.path.join(d, path)
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "w") as fh:
                fh.write("order_status\n")
        if git:
            subprocess.run(["git", "init", "-q", d], check=True)
        r = subprocess.run(["bash", SCRIPT, d, "order_status"], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        rows = [line.split("\t") for line in r.stdout.split("---\n")[0].splitlines()]
        return {where.rsplit(":", 1)[0]: kind for kind, where, _ in rows}


class Kinds(unittest.TestCase):
    maxDiff = None

    def test_root_folders_in_a_git_repository(self):
        self.assertEqual(kinds(git=True), KINDS)

    def test_the_same_kinds_outside_git(self):
        self.assertEqual(kinds(git=False), KINDS)

    def test_usage_error(self):
        r = subprocess.run(["bash", SCRIPT, "/nonexistent", "x"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
