"""Regression tests of scripts/control_plan.py and scripts/controls.json.

Run: python3 -I -m unittest discover -s core/security/secure-coding/tests -v
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "control_plan.py")
CONTROLS = os.path.join(HERE, "scripts", "controls.json")


def plan(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, "--json", *args], capture_output=True, text=True)
    if r.returncode:
        raise AssertionError(r.stderr)
    return {p["theme"]: p for p in json.loads(r.stdout)["plan"]}


class Themes(unittest.TestCase):
    def test_money_brings_race_csrf_resource_and_session(self):
        p = plan("--risk", "R3", "--traits", "money")
        self.assertEqual(list(p), ["input", "authz", "concurrency", "csrf", "resource", "errors-logs", "session"])
        self.assertIn("Idempotency-Key", p["concurrency"]["test"])
        self.assertIn("parallel", p["concurrency"]["test"])

    def test_csrf_is_in_asvs_chapter_3_not_8(self):
        p = plan("--risk", "R1", "--themes", "csrf,authz")
        self.assertIn("CWE-352", p["csrf"]["cwe"])
        self.assertTrue({"3.5.1", "3.5.2", "3.5.3"} <= set(p["csrf"]["asvs"]))
        self.assertNotIn("CWE-352", p["authz"]["cwe"])
        self.assertIn("403", p["csrf"]["test"])

    def test_oauth_has_v10_ids(self):
        p = plan("--risk", "R2", "--themes", "oauth-oidc")
        ids = set(p["oauth-oidc"]["asvs"])
        self.assertTrue({"10.4.1", "10.4.6", "10.5.1", "10.3.1"} <= ids)
        self.assertIn("state", p["oauth-oidc"]["test"])

    def test_resource_is_cwe_770(self):
        p = plan("--risk", "R2", "--themes", "resource")
        self.assertIn("CWE-770", p["resource"]["cwe"])
        self.assertIn("429", p["resource"]["test"])

    def test_pii_brings_privacy(self):
        p = plan("--risk", "R2", "--traits", "pii")
        self.assertIn("privacy", p)
        self.assertIn("legal basis", p["privacy"]["test"])

    def test_every_theme_has_do_error_and_test_in_the_skill_or_reference(self):
        data = json.load(open(CONTROLS, encoding="utf-8"))
        skill = open(os.path.join(HERE, "SKILL.md"), encoding="utf-8").read()
        refs = open(os.path.join(HERE, "references", "controls.md"), encoding="utf-8").read()
        for name, theme in data["themes"].items():
            self.assertTrue(theme["test"].strip(), name)
            self.assertIn(f"`{name}`", skill + refs, f"theme {name} has no row in SKILL.md or references/controls.md")
        for title in ("CSRF", "OAuth", "Concurrency", "Resource limits", "Privacy"):
            self.assertIn(f"## {title}", refs)
        for trait, themes in data["traits"].items():
            for t in themes:
                self.assertIn(t, data["themes"], f"trait {trait} names unknown theme {t}")


if __name__ == "__main__":
    unittest.main()
