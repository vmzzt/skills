"""flags_check.py checks what the skill says every flag has.

Source: delivery-pipeline SKILL.md step 5 ("Every flag in the registry has name, type, owner, created
and remove-by dates and a default per environment ... removed by its date") and AGENTS.md (bad input
exits 2, no traceback). A blank owner, an empty default or a flag with no date is a problem, whatever
its type.

Run: python3 -I core/architecture/delivery-pipeline/tests/test_flags_check.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "flags_check.py")
GOOD = {"name": "new-routing", "type": "ops", "owner": "platform", "created": "2026-11-01",
        "remove_by": "2027-05-01", "default": {"production": False, "staging": True}}


def run(registry, *extra, envs=("--envs", "production,staging")):
    """Runs the gate as step 5 does (--envs of the profile) unless the test passes its own --envs."""
    if "--envs" in extra:
        envs = ()
    d = tempfile.mkdtemp(prefix="flags-")
    p = os.path.join(d, "flags.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(registry, f)
    r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--today", "2026-12-15", *envs, *extra],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Fields(unittest.TestCase):
    def test_finding_case_blank_owner_empty_default_no_date(self):
        code, out = run({"flags": [{"name": "roteamento", "type": "ops", "owner": " ", "created": "2026-11-01",
                                    "default": {}}]})
        self.assertEqual(code, 1, out)
        self.assertIn("owner", out)
        self.assertIn("default", out)
        self.assertIn("remove_by", out)

    def test_blank_name_is_a_problem(self):
        code, out = run({"flags": [dict(GOOD, name="  ")]})
        self.assertEqual(code, 1, out)

    def test_default_values_must_be_booleans(self):
        code, out = run({"flags": [dict(GOOD, default={"production": "maybe"})]})
        self.assertEqual(code, 1, out)

    def test_required_environment_missing(self):
        code, out = run({"flags": [dict(GOOD, default={"staging": True})]}, "--envs", "production,staging")
        self.assertEqual(code, 1, out)
        self.assertIn("production", out)

    def test_every_type_has_a_date_and_a_past_date_fails(self):
        for t in ("ops", "permission"):
            with self.subTest(type=t):
                code, out = run({"flags": [dict(GOOD, type=t, remove_by="2026-12-01")]})
                self.assertEqual(code, 1, out)

    def test_not_a_list_is_bad_input(self):
        for reg in ({"flags": {"a": 1}}, {"flags": ["x"]}):
            with self.subTest(reg=reg):
                code, out = run(reg)
                self.assertEqual(code, 2, out)
                self.assertNotIn("Traceback", out)

    def test_gate_needs_the_environment_list(self):
        """Step 5 runs with --envs <environments>; without it a default naming only production passes."""
        for extra in ((), ("--envs", ""), ("--envs", " , ")):
            with self.subTest(extra=extra):
                code, out = run({"flags": [dict(GOOD, default={"production": False})]}, *extra, envs=())
                self.assertEqual(code, 2, out)
                self.assertIn("--envs", out)

    def test_repeated_envs_is_a_usage_error(self):
        code, out = run({"flags": [dict(GOOD, default={"production": False})]},
                        "--envs", "production,staging", "--envs", "production")
        self.assertEqual(code, 2, out)

    def test_good_flag_passes(self):
        code, out = run({"flags": [GOOD]}, "--envs", "production,staging")
        self.assertEqual(code, 0, out)
        self.assertIn("0 problems", out)


class NothingRead(unittest.TestCase):
    """CONTRACT.md section 8 (a): a code folder that was not read never says a live flag is dead."""

    def test_code_dir_missing_or_without_source_is_bad_input(self):
        empty = tempfile.mkdtemp(prefix="flags-code-")
        for folder in ("/nonexistent/src", empty):
            with self.subTest(folder=folder):
                code, out = run({"flags": [GOOD]}, "--code-dir", folder)
                self.assertEqual(code, 2, out)
                self.assertNotIn("not referenced", out)

    def test_code_dir_with_the_flag_passes_and_without_it_fails(self):
        d = tempfile.mkdtemp(prefix="flags-code-")
        for text, want in (("on('new-routing')", 0), ("nothing", 1)):
            with open(os.path.join(d, "a.ts"), "w", encoding="utf-8") as f:
                f.write(text)
            code, out = run({"flags": [GOOD]}, "--code-dir", d)
            self.assertEqual(code, want, out)

    def test_type_that_is_not_text_is_a_problem_without_traceback(self):
        code, out = run({"flags": [dict(GOOD, type=["ops"], remove_by="2026-12-01")]})
        self.assertEqual(code, 1, out)
        self.assertIn("unknown type", out)
        self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
