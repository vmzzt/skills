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
              "configuration": {"root_module": {}}, "applyable": False, "complete": True, "errored": False}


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
        code, out = run(dict(EMPTY_PLAN, resource_changes={"a": 1}))
        self.assertEqual(code, 2, out)
        self.assertNotIn("Traceback", out)

    def test_skeleton_with_empty_configuration_is_refused(self):
        # `show -json <planfile>` always writes configuration.root_module and planned_values.root_module
        code, out = run(dict(EMPTY_PLAN, configuration={}, planned_values={}), diff="")
        self.assertEqual(code, 2, out)

    def test_change_without_before_or_after_is_refused(self):
        # every resource_changes entry carries change.before and change.after (null for create or delete)
        for change in ({"actions": ["update"]}, {"actions": ["update"], "before": {"a": 1}},
                       {"actions": ["update"], "before": None, "after": {"a": 1}},
                       {"actions": ["create"], "before": None, "after": None}):
            with self.subTest(change=change):
                code, out = run(dict(EMPTY_PLAN, resource_changes=[{"address": "aws_s3_bucket.b",
                                                                    "type": "aws_s3_bucket", "change": change}]), diff="")
                self.assertEqual(code, 2, out)

    def test_change_without_actions_is_refused(self):
        code, out = run(dict(EMPTY_PLAN, resource_changes=[{"address": "aws_s3_bucket.b"}]))
        self.assertEqual(code, 2, out)
        self.assertNotIn("Traceback", out)

    def test_legit_empty_plan_with_diff_is_clean(self):
        code, out = run(EMPTY_PLAN, diff="")
        self.assertEqual(code, 0, out)
        self.assertIn("Plan: 0 create", out)
        self.assertNotIn("not covered", out)


class Skeleton(unittest.TestCase):
    """`show -json <planfile>` always writes terraform_version and configuration; a skeleton with only a
    format version proves no origin. Each action is one Terraform writes."""

    def test_skeleton_with_format_only_is_not_a_plan(self):
        for plan in ({"format_version": "1.2", "planned_values": {}},
                     {"format_version": "1.2", "terraform_version": "1.9.0", "planned_values": {}}):
            with self.subTest(plan=plan):
                code, out = run(plan, diff="")
                self.assertEqual(code, 2, out)

    def test_unknown_action_is_refused(self):
        plan = dict(EMPTY_PLAN, resource_changes=[{"address": "aws_s3_bucket.b", "type": "aws_s3_bucket",
                                                   "change": {"actions": ["destroy-later"], "after": {}}}])
        code, out = run(plan, diff="")
        self.assertEqual(code, 2, out)
        self.assertIn("destroy-later", out)


class ChangeThatShowsNothing(unittest.TestCase):
    """Terraform writes what an action changes: an update differs between before and after (or marks a
    value unknown in after_unknown), a create has after values or unknown ones. An entry that shows no
    change hides what it does: it is an incomplete plan (exit 2), never a clean one."""

    def plan(self, actions, before, after, unknown=None):
        change = {"actions": actions, "before": before, "after": after}
        if unknown is not None:
            change["after_unknown"] = unknown
        return dict(EMPTY_PLAN, resource_changes=[{"address": "aws_security_group.web", "type": "aws_security_group",
                                                   "mode": "managed", "change": change}])

    def test_update_with_empty_before_and_after_is_refused(self):
        code, out = run(self.plan(["update"], {}, {}), diff="")
        self.assertEqual(code, 2, out)
        self.assertIn("aws_security_group.web", out)

    def test_update_with_equal_before_and_after_is_refused(self):
        code, out = run(self.plan(["update"], {"name": "web"}, {"name": "web"}), diff="")
        self.assertEqual(code, 2, out)

    def test_create_with_no_value_is_refused(self):
        code, out = run(self.plan(["create"], None, {}), diff="")
        self.assertEqual(code, 2, out)

    def test_update_whose_change_is_unknown_until_apply_passes(self):
        code, out = run(self.plan(["update"], {"name": "web"}, {"name": "web"}, unknown={"arn": True}), diff="")
        self.assertEqual(code, 0, out)

    def test_create_with_only_unknown_values_passes(self):
        code, out = run(self.plan(["create"], None, {}, unknown={"id": True}), diff="")
        self.assertEqual(code, 0, out)


class PreventDestroy(unittest.TestCase):
    def test_without_tf_diff_prevent_destroy_is_not_covered(self):
        code, out = run(EMPTY_PLAN)
        self.assertEqual(code, 1, out)  # CONTRACT 8 (a): not covered is never a pass
        self.assertIn("not covered: prevent_destroy", out)
        self.assertNotIn("Risk: no flag;", out)

    def test_empty_tf_diff_says_no_tf_file_changed(self):
        code, out = run(EMPTY_PLAN, diff="")
        self.assertEqual(code, 0, out)
        self.assertIn("no .tf file changed", out)

    def test_block_moved_to_another_file_of_the_module_with_the_old_file_deleted_is_no_flag(self):
        block = ['resource "aws_db_instance" "r" {', "  lifecycle {", "    prevent_destroy = true", "  }", "}"]
        diff = ("--- a/modules/db/old.tf\n+++ /dev/null\n@@ -1,5 +0,0 @@\n" + "".join(f"-{l}\n" for l in block)
                + "--- /dev/null\n+++ b/modules/db/new.tf\n@@ -0,0 +1,5 @@\n" + "".join(f"+{l}\n" for l in block))
        code, out = run(EMPTY_PLAN, diff=diff)
        self.assertEqual(code, 0, out)
        self.assertNotIn("/dev/null", out)

    def test_deleted_file_that_held_the_block_is_a_flag(self):
        block = ['resource "aws_db_instance" "r" {', "  lifecycle {", "    prevent_destroy = true", "  }", "}"]
        diff = "--- a/modules/db/old.tf\n+++ /dev/null\n@@ -1,5 +0,0 @@\n" + "".join(f"-{l}\n" for l in block)
        code, out = run(EMPTY_PLAN, diff=diff)
        self.assertEqual(code, 1, out)
        self.assertIn("modules/db/old.tf (aws_db_instance.r)", out)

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
