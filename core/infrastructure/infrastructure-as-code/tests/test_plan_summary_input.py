"""plan_summary.py fails closed on what it cannot read.

Sources of the expected values:
- CONTRACT.md section 8 (a): a tool that read nothing is "not covered", never clean.
- plan_summary.py docstring: exit 2 for "not a plan JSON"; with --tf-diff, `prevent_destroy = true`
  removed is a safety-net flag (exit 1, R3).
- Terraform JSON output format: a plan always carries `format_version` (major 1) and
  `planned_values`; `resource_changes` is omitted when nothing changes.

Run: python3 -I core/infrastructure/infrastructure-as-code/tests/test_plan_summary_input.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "plan_summary.py")
EMPTY_PLAN = {"format_version": "1.2", "terraform_version": "1.9.0", "planned_values": {"root_module": {}},
              "applyable": False, "complete": True, "errored": False}


def run(plan, diff=None, raw=False):
    d = tempfile.mkdtemp(prefix="plan-in-")
    p = os.path.join(d, "plan.json")
    with open(p, "w", encoding="utf-8") as f:
        f.write(plan if raw else json.dumps(plan))
    cmd = [sys.executable, "-I", SCRIPT, p]
    if diff is not None:
        dp = os.path.join(d, "tf.diff")
        with open(dp, "w", encoding="utf-8") as f:
            f.write(diff)
        cmd += ["--tf-diff", dp]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def hunk(path, minus=(), plus=(), header=""):
    lines = [f"--- a/{path}", f"+++ b/{path}", f"@@ -1 +1 @@ {header}".rstrip()]
    return "\n".join(lines + [f"-{m}" for m in minus] + [f"+{p}" for p in plus]) + "\n"


class Structure(unittest.TestCase):
    def test_planned_values_alone_is_not_a_plan(self):
        code, out = run({"planned_values": {}})
        self.assertEqual(code, 2, out)
        self.assertIn("format_version", out)

    def test_unknown_major_format_is_refused(self):
        code, out = run({**EMPTY_PLAN, "format_version": "2.0"})
        self.assertEqual(code, 2, out)

    def test_resource_changes_must_be_a_list(self):
        code, out = run({"format_version": "1.2", "resource_changes": {"a": 1}})
        self.assertEqual(code, 2, out)
        self.assertNotIn("Traceback", out)

    def test_change_without_actions_is_refused(self):
        code, out = run({"format_version": "1.2", "resource_changes": [{"address": "aws_s3_bucket.b"}]})
        self.assertEqual(code, 2, out)
        self.assertNotIn("Traceback", out)

    def test_legit_empty_plan_with_diff_is_clean(self):
        code, out = run(EMPTY_PLAN, diff="")
        self.assertEqual(code, 0, out)
        self.assertIn("Plan: 0 create", out)
        self.assertNotIn("not covered", out)


class PreventDestroy(unittest.TestCase):
    def test_without_tf_diff_prevent_destroy_is_not_covered(self):
        code, out = run(EMPTY_PLAN)
        self.assertIn("not covered: prevent_destroy", out)
        self.assertNotIn("Risk: no flag;", out)

    def test_removal_in_one_file_is_not_offset_by_addition_in_another(self):
        diff = hunk("a.tf", minus=["    prevent_destroy = true"]) + hunk("b.tf", plus=["    prevent_destroy = true"])
        code, out = run(EMPTY_PLAN, diff=diff)
        self.assertEqual(code, 1, out)
        self.assertIn("a.tf", out)
        self.assertIn("prevent_destroy = true removed", out)

    def test_removal_in_one_resource_is_not_offset_by_another_resource_of_the_same_file(self):
        diff = "\n".join([
            "--- a/main.tf", "+++ b/main.tf", "@@ -1,8 +1,8 @@",
            ' resource "aws_s3_bucket" "logs" {',
            "   lifecycle {",
            "-    prevent_destroy = true",
            "   }", " }",
            ' resource "aws_s3_bucket" "tmp" {',
            "   lifecycle {",
            "+    prevent_destroy = true",
            "   }", " }"]) + "\n"
        code, out = run(EMPTY_PLAN, diff=diff)
        self.assertEqual(code, 1, out)
        self.assertIn("main.tf (aws_s3_bucket.logs)", out)

    def test_reindented_line_in_the_same_resource_is_no_flag(self):
        diff = hunk("main.tf", minus=["  prevent_destroy = true"], plus=["    prevent_destroy = true"],
                    header='resource "aws_s3_bucket" "logs" {')
        code, out = run(EMPTY_PLAN, diff=diff)
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
