"""Tests of scripts/upgrade_plan.py: version order follows semver 2.0 precedence (item 11: a
pre-release has lower precedence than its release), and a pre-release is never a quiet patch.

Run: python3 -I core/quality/dependency-upgrade/tests/test_upgrade_plan.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAN = os.path.join(HERE, "scripts", "upgrade_plan.py")
TMP = tempfile.mkdtemp(prefix="upgrade-plan-")


def plan(lines):
    p = os.path.join(TMP, "list.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write(lines)
    r = subprocess.run([sys.executable, "-I", PLAN, "--list", p, "--json"], capture_output=True, text=True)
    return r.returncode, (json.loads(r.stdout) if r.returncode in (0, 1) and r.stdout.strip() else None), r.stderr


def planned(data):
    return {p["name"]: p for b in data["batches"] for p in b["packages"]}


class UpgradePlan(unittest.TestCase):
    def test_release_after_its_release_candidate_is_an_upgrade(self):
        code, data, err = plan("demo 1.2.3-rc.1 1.2.3\nother 1.2.3 1.2.4\n")
        self.assertEqual(code, 0, err)
        rows = planned(data)
        self.assertIn("demo", rows)
        self.assertNotEqual(rows["demo"]["kind"], "patch")  # leaving a pre-release has no compatibility promise
        self.assertEqual(rows["other"]["kind"], "patch")

    def test_prerelease_order_follows_semver(self):
        code, data, err = plan("a 1.0.0-alpha.1 1.0.0-alpha.beta\nb 1.0.0-rc.1 1.0.0-beta.11\n")
        self.assertIn("a", planned(data))
        self.assertEqual([s["name"] for s in data["skipped"]], ["b"])

    def test_build_metadata_does_not_order(self):
        code, data, err = plan("a 1.0.0+build.1 1.0.0+build.2\n")
        self.assertEqual(code, 1, err)


if __name__ == "__main__":
    unittest.main(verbosity=1)
