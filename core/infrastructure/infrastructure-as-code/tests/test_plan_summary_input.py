"""plan_summary.py fails closed on what it cannot read.

Sources of the expected values:
- CONTRACT.md section 8 (a): a tool that read nothing is "not covered", never clean.
- plan_summary.py docstring: exit 2 for "not a plan JSON"; with --repo and --base, `prevent_destroy = true`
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



GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]


def repo_from_diff(diff, untracked=False):
    """A worktree whose .tf files differ from its base commit by `diff` (a unified diff written for the
    test): the old side is committed as the base, the new side is written on top. plan_summary.py reads
    the diff from git itself (--repo --base), never from a file."""
    wt = tempfile.mkdtemp(prefix="plan-repo-")
    files, cur = {}, None
    for line in diff.splitlines():
        if line.startswith("--- "):
            old = line[4:].strip()
            cur = {"old": None if old == "/dev/null" else old[2:], "a": [], "b": []}
        elif line.startswith("+++ ") and cur is not None:
            new = line[4:].strip()
            cur["new"] = None if new == "/dev/null" else new[2:]
            files[cur["old"] or cur["new"], cur["new"] or cur["old"]] = cur
        elif line.startswith("@@") or cur is None:
            continue
        elif line.startswith("-"):
            cur["a"].append(line[1:])
        elif line.startswith("+"):
            cur["b"].append(line[1:])
        else:
            cur["a"].append(line[1:])
            cur["b"].append(line[1:])

    def put(rel, lines):
        p = os.path.join(wt, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write("".join(l + "\n" for l in lines))
    subprocess.run(GIT + ["init", "-q", wt], check=True)
    put("README.md", ["base"])
    for f in files.values():
        if f["old"]:
            put(f["old"], f["a"])
    subprocess.run(GIT + ["-C", wt, "add", "-A"], check=True)
    subprocess.run(GIT + ["-C", wt, "commit", "-qm", "base"], check=True)
    base = subprocess.run(["git", "-C", wt, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    for f in files.values():
        if f["old"] and not f["new"]:
            os.remove(os.path.join(wt, f["old"]))
        if f["new"]:
            put(f["new"], f["b"])
    if not untracked:
        subprocess.run(GIT + ["-C", wt, "add", "-A"], check=True)
        subprocess.run(GIT + ["-C", wt, "commit", "-qm", "change", "--allow-empty"], check=True)
    return wt, base

def run(plan, diff=None, raw=False):
    d = tempfile.mkdtemp(prefix="plan-in-")
    p = os.path.join(d, "plan.json")
    with open(p, "w", encoding="utf-8") as f:
        f.write(plan if raw else json.dumps(plan))
    cmd = [sys.executable, "-I", SCRIPT, p]
    if diff is not None:
        wt, base = repo_from_diff(diff)
        cmd += ["--repo", wt, "--base", base]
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

    def test_a_diff_file_is_refused(self):
        # a tf.diff from another revision (empty) would hide a removal: the script reads the tree itself
        d = tempfile.mkdtemp(prefix="plan-file-")
        p, dp = os.path.join(d, "plan.json"), os.path.join(d, "tf.diff")
        with open(p, "w") as f:
            json.dump(EMPTY_PLAN, f)
        open(dp, "w").close()
        r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--tf-diff", dp], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("--repo", r.stderr)

    def test_removal_in_the_tree_is_read_whatever_was_said_before(self):
        block = ['resource "aws_db_instance" "r" {', "  lifecycle {", "    prevent_destroy = true", "  }", "}"]
        diff = ("--- a/db.tf\n+++ b/db.tf\n@@ -1,5 +1,3 @@\n" + "".join(f" {l}\n" for l in block[:1])
                + "".join(f"-{l}\n" for l in block[1:4]) + " }\n")
        wt, base = repo_from_diff(diff, untracked=True)       # the removal is not even committed yet
        d = tempfile.mkdtemp(prefix="plan-tree-")
        p = os.path.join(d, "plan.json")
        with open(p, "w") as f:
            json.dump(EMPTY_PLAN, f)
        r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--repo", wt, "--base", base], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("aws_db_instance.r", r.stdout)

    def test_gitattributes_of_the_branch_never_hides_the_removal(self):
        # the branch marks *.tf as binary (-diff) or gives it a textconv driver: git would print "Binary
        # files differ" or the converted text, and the removal would vanish. The script reads the bytes.
        block = ['resource "aws_db_instance" "r" {', "  lifecycle {", "    prevent_destroy = true", "  }", "}"]
        diff = ("--- a/db.tf\n+++ b/db.tf\n@@ -1,5 +1,3 @@\n" + "".join(f" {l}\n" for l in block[:1])
                + "".join(f"-{l}\n" for l in block[1:4]) + " }\n")
        for attr in ("*.tf -diff", "*.tf diff=hide"):
            with self.subTest(attr=attr):
                wt, base = repo_from_diff(diff, untracked=True)
                with open(os.path.join(wt, ".gitattributes"), "w") as f:
                    f.write(attr + "\n")
                subprocess.run(GIT + ["-C", wt, "config", "diff.hide.textconv", "true"], check=True)
                subprocess.run(GIT + ["-C", wt, "add", "-A"], check=True)
                subprocess.run(GIT + ["-C", wt, "commit", "-qm", "task"], check=True)
                d = tempfile.mkdtemp(prefix="plan-attr-")
                p = os.path.join(d, "plan.json")
                with open(p, "w") as f:
                    json.dump(EMPTY_PLAN, f)
                r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--repo", wt, "--base", base],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("aws_db_instance.r", r.stdout)

    def test_a_new_untracked_tf_file_counts_as_added(self):
        block = ['resource "aws_db_instance" "r" {', "  lifecycle {", "    prevent_destroy = true", "  }", "}"]
        diff = ("--- a/modules/db/old.tf\n+++ /dev/null\n@@ -1,5 +0,0 @@\n" + "".join(f"-{l}\n" for l in block)
                + "--- /dev/null\n+++ b/modules/db/new.tf\n@@ -0,0 +1,5 @@\n" + "".join(f"+{l}\n" for l in block))
        wt, base = repo_from_diff(diff, untracked=True)
        d = tempfile.mkdtemp(prefix="plan-untr-")
        p = os.path.join(d, "plan.json")
        with open(p, "w") as f:
            json.dump(EMPTY_PLAN, f)
        r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--repo", wt, "--base", base], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_repo_without_base_is_a_usage_error(self):
        d = tempfile.mkdtemp(prefix="plan-usage-")
        p = os.path.join(d, "plan.json")
        with open(p, "w") as f:
            json.dump(EMPTY_PLAN, f)
        r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--repo", d], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--repo", d, "--base", "HEAD"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)   # not a git worktree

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


class TerraformJsonAndOverrides(unittest.TestCase):
    """Terraform reads *.tf.json as well as *.tf, and merges override files (override.tf,
    *_override.tf, and their .tf.json forms) over the module (Terraform docs, Override Files). A
    removal of prevent_destroy written in JSON, or any override file the branch adds or changes, is R3."""

    def repo(self, base_files, new_files):
        wt = tempfile.mkdtemp(prefix="plan-json-")
        subprocess.run(GIT + ["init", "-q", wt], check=True)
        for rel, text in base_files.items():
            with open(os.path.join(wt, rel), "w") as f:
                f.write(text)
        subprocess.run(GIT + ["-C", wt, "add", "-A"], check=True)
        subprocess.run(GIT + ["-C", wt, "commit", "-qm", "base"], check=True)
        base = subprocess.run(["git", "-C", wt, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        for rel, text in new_files.items():
            if text is None:
                os.remove(os.path.join(wt, rel))
            else:
                with open(os.path.join(wt, rel), "w") as f:
                    f.write(text)
        p = os.path.join(wt, "..", os.path.basename(wt) + "-plan.json")
        with open(p, "w") as f:
            json.dump(EMPTY_PLAN, f)
        r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--repo", wt, "--base", base], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    DB = 'resource "aws_db_instance" "main" {\n  lifecycle {\n    prevent_destroy = true\n  }\n}\n'

    def test_override_json_that_turns_prevent_destroy_off_is_r3(self):
        code, out = self.repo({"db.tf": self.DB}, {
            "db_override.tf.json": '{"resource":{"aws_db_instance":{"main":{"lifecycle":{"prevent_destroy":false}}}}}\n'})
        self.assertEqual(code, 1, out)
        self.assertIn("db_override.tf.json (aws_db_instance.main): prevent_destroy = false", out)
        self.assertIn("Risk: R3", out)

    def test_prevent_destroy_removed_from_a_tf_json_file_is_a_flag(self):
        before = {"resource": {"aws_s3_bucket": {"logs": [{"lifecycle": [{"prevent_destroy": True}]}]}}}
        after = {"resource": {"aws_s3_bucket": {"logs": [{"bucket": "logs"}]}}}
        code, out = self.repo({"main.tf.json": json.dumps(before)}, {"main.tf.json": json.dumps(after)})
        self.assertEqual(code, 1, out)
        self.assertIn("main.tf.json (aws_s3_bucket.logs): prevent_destroy = true removed", out)

    def test_block_moved_from_tf_to_tf_json_of_the_same_module_is_no_flag(self):
        code, out = self.repo({"db.tf": self.DB}, {
            "db.tf": None,
            "db.tf.json": '{"resource":{"aws_db_instance":{"main":{"lifecycle":{"prevent_destroy":true}}}}}\n'})
        self.assertEqual(code, 0, out)

    def test_any_override_file_added_or_changed_is_r3(self):
        for name in ("main_override.tf", "override.tf", "net_override.tf.json"):
            with self.subTest(name=name):
                body = ('{"resource":{"aws_db_instance":{"main":{"tags":{"a":"1"}}}}}\n' if name.endswith(".json")
                        else 'resource "aws_db_instance" "main" {\n  tags = { a = "1" }\n}\n')
                code, out = self.repo({"db.tf": self.DB}, {name: body})
                self.assertEqual(code, 1, out)
                self.assertIn(f"FLAG override", out)
                self.assertIn(name, out)

    def test_tf_json_that_is_not_json_is_not_read_as_clean(self):
        code, out = self.repo({"db.tf": self.DB}, {"extra.tf.json": "{not json\n"})
        self.assertEqual(code, 1, out)
        self.assertIn("extra.tf.json", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
