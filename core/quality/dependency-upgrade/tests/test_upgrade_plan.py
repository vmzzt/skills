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


def pip_plan(rows):
    p = os.path.join(TMP, "pip.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump([{"name": n, "version": c, "latest_version": t} for n, c, t in rows], f)
    r = subprocess.run([sys.executable, "-I", PLAN, "--pip", p, "--json"], capture_output=True, text=True)
    return r.returncode, (json.loads(r.stdout) if r.stdout.strip() else None), r.stderr


class PipVersions(unittest.TestCase):
    """--pip versions follow PEP 440 (the pip ecosystem), not semver: 2.0 -> 2.1 is a known minor."""

    def test_pep440_releases_are_classified(self):
        code, data, err = pip_plan([("a", "2.0", "2.1"), ("b", "1.26.4", "1.26.5"), ("c", "2024.1", "2025.1"),
                                    ("d", "1.0.post1", "1.0.post2"), ("e", "1.0rc1", "1.0"), ("f", "3.1", "3.1.1")])
        self.assertEqual(code, 0, err)
        rows = planned(data)
        self.assertEqual({n: rows[n]["kind"] for n in rows},
                         {"a": "minor", "b": "patch", "c": "major", "d": "patch", "e": "major", "f": "patch"})

    def test_pep440_order(self):
        code, data, err = pip_plan([("a", "1.0", "1.0rc1"), ("b", "1.0.dev1", "1.0a1")])
        self.assertIn("a", [s["name"] for s in data["skipped"]])  # 1.0rc1 is older than 1.0
        self.assertIn("b", planned(data))                          # 1.0a1 is newer than 1.0.dev1

    def test_unknown_format_is_not_an_executable_batch(self):
        code, data, err = pip_plan([("a", "1.0", "1.1"), ("odd", "nightly", "latest-build")])
        self.assertNotIn("odd", planned(data))
        self.assertIn("odd", [m["name"] for m in data.get("manual", [])])

    def test_epoch_change_is_its_own_major_never_a_post_release(self):
        # PEP 440: the epoch restarts the version scheme; 2!1.0 to 3!1.0 changes no release number
        code, data, err = pip_plan([("a", "2!1.0", "3!1.0"), ("b", "1.0", "1!0.5")])
        rows = planned(data)
        self.assertEqual((rows["a"]["kind"], rows["b"]["kind"]), ("major", "major"), data)
        self.assertNotIn("post", rows["a"].get("why", "") + rows["a"].get("reason", ""))

    def test_local_version_label_is_decided_by_hand(self):
        # PEP 440: a local label (+01, +2) is a build of someone's own; it orders, but no batch covers it
        code, data, err = pip_plan([("a", "1.0+01", "1.0+2")])
        self.assertIn("a", [m["name"] for m in data.get("manual", [])], data)


def npm_plan(data, *args):
    p = os.path.join(TMP, "npm.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f)
    r = subprocess.run([sys.executable, "-I", PLAN, "--npm", p, "--json", *args], capture_output=True, text=True)
    return r.returncode, (json.loads(r.stdout) if r.stdout.strip() else None), r.stderr


class NpmOutdated(unittest.TestCase):
    """`npm outdated --json`: an object per package, or a list with one entry per workspace that uses it."""

    def test_each_workspace_version_is_planned(self):
        code, data, err = npm_plan({"ms": [
            {"current": "1.0.0", "wanted": "1.0.0", "latest": "2.1.3", "dependent": "api"},
            {"current": "2.0.0", "wanted": "2.0.0", "latest": "2.1.3", "dependent": "web"},
            {"current": "2.0.0", "wanted": "2.0.0", "latest": "2.1.3", "dependent": "jobs"}]})
        self.assertEqual(code, 0, err)
        self.assertEqual([(b["kind"], p["current"]) for b in data["batches"] for p in b["packages"]],
                         [("minor", "2.0.0"), ("major", "1.0.0")])
        self.assertEqual([p["note"] for b in data["batches"] for p in b["packages"]], ["used by jobs, web", "used by api"])

    def test_malformed_entry_is_a_usage_error(self):
        for bad in ({"a": "b"}, {"a": []}, {"a": ["b"]}, {"a": None}, {"error": {"code": "ENOTFOUND"}}):
            code, _, err = npm_plan(bad)
            self.assertEqual(code, 2, bad)
            self.assertNotIn("Traceback", err)

    def test_package_not_installed_is_never_planned_as_current(self):
        code, data, err = npm_plan({"a": {"wanted": "1.2.3", "latest": "1.2.9"},
                                    "b": {"current": "1.0.0", "wanted": "1.0.1", "latest": "1.0.1"}})
        self.assertEqual(code, 0, err)
        self.assertEqual(list(planned(data)), ["b"])
        self.assertIn("not installed", data["manual"][0]["note"])

    def test_nothing_installed_is_an_error_never_nothing_to_upgrade(self):
        code, _, err = npm_plan({"a": {"wanted": "1.2.3", "latest": "1.2.9"}})
        self.assertEqual(code, 2, err)
        self.assertIn("install", err)


if __name__ == "__main__":
    unittest.main(verbosity=1)
