"""plan_summary.py on OpenTofu files, prevent_destroy expressions, perimeter resources and alarm policies.

Sources of the expected values:
- OpenTofu docs, "Files and Directories": with foo.tf and foo.tofu in one folder only foo.tofu is loaded.
- OpenTofu 1.12, "What's new": prevent_destroy accepts a reference such as an input variable.
- SKILL.md Step 1: route, load balancer, DNS and endpoint are perimeter (R3); an alarm is R2; tags are R1.

Run: python3 -I core/infrastructure/infrastructure-as-code/tests/test_plan_summary_tofu_and_perimeter.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "plan_summary.py")
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
PLAN = {"format_version": "1.2", "terraform_version": "1.12.0", "planned_values": {"root_module": {}},
        "configuration": {"root_module": {}}}


def db(value, name="main"):
    life = f"  lifecycle {{\n    prevent_destroy = {value}\n  }}\n" if value else ""
    return f'resource "aws_db_instance" "{name}" {{\n{life}}}\n'


def var(default):
    return f'variable "protect" {{\n  type    = bool\n  default = {default}\n}}\n'


def run(base_files, new_files, changes=()):
    """new_files: path -> text, or None to delete."""
    wt = tempfile.mkdtemp(prefix="plan-tofu-")

    def put(files):
        for rel, text in files.items():
            p = os.path.join(wt, rel)
            if text is None:
                os.remove(p)
                continue
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
    subprocess.run(GIT + ["init", "-q", wt], check=True)
    put({"README.md": "base\n", **base_files})
    subprocess.run(GIT + ["-C", wt, "add", "-A"], check=True)
    subprocess.run(GIT + ["-C", wt, "commit", "-qm", "base"], check=True)
    put(new_files)
    p = os.path.join(tempfile.mkdtemp(prefix="plan-tofu-json-"), "plan.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump({**PLAN, "resource_changes": list(changes)}, f)
    r = subprocess.run([sys.executable, "-I", SCRIPT, p, "--repo", wt, "--base", "HEAD"], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def rc(address, before, after):
    return {"address": address, "type": address.split(".")[0],
            "change": {"actions": ["create"] if before is None else ["update"], "before": before, "after": after}}


class TofuFiles(unittest.TestCase):
    def flagged(self, base, new, needle):
        code, out = run(base, new)
        self.assertEqual(code, 1, out)
        self.assertIn(needle, out)

    def clean(self, base, new):
        code, out = run(base, new)
        self.assertEqual(code, 0, out)

    def test_new_tofu_file_that_shadows_a_protected_tf(self):
        self.flagged({"main.tf": db("true")}, {"main.tofu": db("")}, "FLAG override      main.tofu")

    def test_new_tofu_json_that_shadows_a_tf_json(self):
        body = json.dumps({"resource": {"aws_db_instance": {"main": {}}}})
        self.flagged({"main.tf.json": body}, {"main.tofu.json": body}, "FLAG override      main.tofu.json")

    def test_deleted_tofu_file_brings_the_tf_back(self):
        self.flagged({"main.tf": db(""), "main.tofu": db("")}, {"main.tofu": None}, "main.tofu")

    def test_block_removed_from_a_tofu_file(self):
        self.flagged({"main.tofu": db("true")}, {"main.tofu": db("")}, "prevent_destroy = true removed")

    def test_override_tofu(self):
        for name in ("override.tofu", "db_override.tofu", "db_override.tofu.json"):
            with self.subTest(name=name):
                self.flagged({"main.tofu": db("true")}, {name: "{}\n"}, "FLAG override")

    def test_tf_renamed_to_tofu_with_the_same_block_is_no_flag(self):
        self.clean({"main.tf": db("true")}, {"main.tf": None, "main.tofu": db("true")})

    def test_ordinary_edit_of_a_tofu_file_that_has_a_tf_twin_is_no_flag(self):
        self.clean({"main.tf": db("true"), "main.tofu": db("true")}, {"main.tofu": "# note\n" + db("true")})


class Expressions(unittest.TestCase):
    MODULE = {"modules/db/main.tofu": db("var.protect"), "modules/db/vars.tofu": var("true")}

    def test_default_of_the_variable_changed(self):
        code, out = run(self.MODULE, {"modules/db/vars.tofu": var("false")})
        self.assertEqual(code, 1, out)
        self.assertIn("modules/db/vars.tofu", out)
        self.assertIn("protect", out)

    def test_value_changed_by_a_caller_or_a_tfvars_file(self):
        call = 'module "db" {\n  source  = "../../modules/db"\n  protect = %s\n}\n'
        for rel, old, new in (("envs/prod/main.tf", call % "true", call % "false"),
                              ("envs/prod/prod.tfvars", "protect = true\n", "protect = false\n"),
                              ("envs/prod/prod.tfvars.json", '{"protect": true}', '{"protect": false}')):
            with self.subTest(rel=rel):
                code, out = run({**self.MODULE, rel: old}, {rel: new})
                self.assertEqual(code, 1, out)
                self.assertIn(rel, out)

    def test_block_with_an_expression_removed(self):
        code, out = run(self.MODULE, {"modules/db/main.tofu": db("")})
        self.assertEqual(code, 1, out)
        self.assertIn("prevent_destroy = var.protect removed", out)

    def test_literal_true_replaced_by_an_expression(self):
        code, out = run({"main.tofu": db("true")}, {"main.tofu": db("var.protect")})
        self.assertEqual(code, 1, out)

    def test_expression_replaced_by_true_or_moved_is_no_flag(self):
        for new in ({"modules/db/main.tofu": db("true")},
                    {"modules/db/main.tofu": None, "modules/db/store.tofu": db("var.protect")}):
            with self.subTest(new=new):
                code, out = run(self.MODULE, new)
                self.assertEqual(code, 0, out)

    def test_expression_in_tofu_json(self):
        body = '{"resource":{"aws_db_instance":{"main":{"lifecycle":{"prevent_destroy":"${var.protect}"}}}}}'
        code, out = run({"a.tofu.json": body}, {"a.tofu.json": '{"resource":{"aws_db_instance":{"main":{}}}}'})
        self.assertEqual(code, 1, out)
        self.assertIn("prevent_destroy = var.protect removed", out)

    def test_unrelated_change_says_what_was_not_read_and_does_not_flag(self):
        code, out = run(self.MODULE, {"modules/db/out.tofu": 'output "a" {\n  value = 1\n}\n'})
        self.assertEqual(code, 0, out)
        self.assertIn("prevent_destroy is an expression in modules/db/main.tofu", out)

    def test_new_module_with_an_expression_loses_nothing(self):
        code, out = run({}, {**self.MODULE, "envs/dev/dev.tfvars": "protect = false\n"})
        self.assertEqual(code, 0, out)

    def test_new_tfvars_on_an_existing_module(self):
        code, out = run(self.MODULE, {"envs/prod/prod.auto.tfvars": "protect = false\n"})
        self.assertEqual(code, 1, out)

    def test_block_moved_while_the_default_changes(self):
        code, out = run(self.MODULE, {"modules/db/main.tofu": None, "modules/db/store.tofu": db("var.protect"),
                                      "modules/db/vars.tofu": var("false")})
        self.assertEqual(code, 1, out)

    def test_value_written_over_several_lines(self):
        nested = 'variable "protect" {\n  type = bool\n  validation {\n    condition     = var.protect != null\n' \
                 '    error_message = "x"\n  }\n  default = %s\n}\n'
        call = 'module "db" {\n  source = "../../modules/db"\n  settings = {\n    protect = %s\n  }\n}\n'
        for label, expr, rel, text in (
                ("object variable in a tfvars file", "var.db.protect", "prod.tfvars", 'db = {\n  protect = %s\n  size    = "m"\n}\n'),
                ("object argument of a module call", "var.settings.protect", "envs/prod/main.tf", call),
                ("local with a map", "local.cfg.protect", "locals.tofu", "locals {\n  cfg = {\n    protect = %s\n  }\n}\n"),
                ("local in parentheses", "local.keep", "locals.tofu", "locals {\n  keep = (\n    %s\n  )\n}\n"),
                ("default after a nested block", "var.protect", "vars.tofu", nested),
                ("brace inside a text", "var.db.protect", "prod.tfvars", 'db = {\n  note    = "a } b"\n  protect = %s\n}\n'),
                ("brace inside a comment", "var.db.protect", "prod.tfvars", 'db = {\n  # old }\n  protect = %s\n}\n'),
                ("brace inside a heredoc", "var.db.protect", "prod.tfvars", 'db = {\n  note = <<EOT\n}\nEOT\n  protect = %s\n}\n'),
                ("block in one line", "local.protect", "locals.tofu", "locals { protect = %s }\n")):
            with self.subTest(case=label):
                code, out = run({"main.tofu": db(expr), rel: text % "true"}, {rel: text % "false"})
                self.assertEqual(code, 1, out)
                self.assertIn(rel, out)
                code, out = run({"main.tofu": db(expr), rel: text % "true"}, {rel: "# note\n" + text % "true"})
                self.assertEqual(code, 0, out)

    def test_expression_written_over_several_lines(self):
        many = db("(\n      var.protect\n    )")
        code, out = run({"main.tofu": many, "vars.tofu": var("true")}, {"vars.tofu": var("false")})
        self.assertEqual(code, 1, out)
        code, out = run({"main.tofu": many}, {"main.tofu": many.replace("var.protect", "false")})
        self.assertEqual(code, 1, out)
        code, out = run({"main.tofu": many}, {"main.tofu": "# note\n" + many})
        self.assertEqual(code, 0, out)

    def test_detail_keeps_the_text_of_the_expression(self):
        code, out = run({"main.tofu": db('var.env == "prod"')}, {"main.tofu": db("")})
        self.assertIn('prevent_destroy = var.env == "prod" removed', out)

    def test_one_line_lifecycle_block(self):
        one = 'resource "aws_db_instance" "main" {\n  lifecycle { prevent_destroy = true }\n}\n'
        code, out = run({"main.tf": one}, {"main.tf": db("")})
        self.assertEqual(code, 1, out)
        code, out = run({"main.tf": one}, {"main.tf": db("true")})
        self.assertEqual(code, 0, out)


class Perimeter(unittest.TestCase):
    def test_perimeter_resources_are_r3(self):
        for change in (rc("aws_route53_record.www", {"records": ["192.0.2.1"]}, {"records": ["192.0.2.2"]}),
                       rc("aws_route.out", None, {"destination_cidr_block": "0.0.0.0/0"}),
                       rc("aws_lb.web", None, {"internal": False}),
                       rc("aws_lambda_function_url.f", None, {"authorization_type": "NONE"}),
                       rc("aws_route_table_association.a", None, {"subnet_id": "s"}),
                       rc("aws_vpc_endpoint.s3", None, {"service_name": "s3"}),
                       rc("google_dns_record_set.www", None, {"name": "www"}),
                       rc("azurerm_dns_a_record.www", None, {"name": "www"}),
                       rc("google_compute_global_forwarding_rule.web", None, {"port_range": "443"})):
            with self.subTest(address=change["address"]):
                code, out = run({}, {}, [change])
                self.assertEqual(code, 1, out)
                self.assertIn("FLAG perimeter", out)
                self.assertIn("Risk: R3", out)

    def test_tags_of_a_perimeter_resource_and_its_neighbours_are_not(self):
        for change in (rc("aws_lb.web", {"internal": True, "tags": {"a": "1"}}, {"internal": True, "tags": {"a": "2"}}),
                       rc("aws_lb_target_group.web", None, {"port": 80}),
                       rc("aws_route53_health_check.web", None, {"port": 80})):
            with self.subTest(address=change["address"]):
                code, out = run({}, {}, [change])
                self.assertEqual(code, 0, out)


class NotIdentity(unittest.TestCase):
    def test_alarm_and_autoscaling_policies_are_not_identity(self):
        code, out = run({}, {}, [rc("google_monitoring_alert_policy.p95", None, {"display_name": "p95"}),
                                 rc("aws_appautoscaling_policy.web", None, {"name": "cpu"}),
                                 rc("aws_autoscaling_policy.web", None, {"name": "cpu"})])
        self.assertEqual(code, 0, out)

    def test_identity_policies_stay_r3(self):
        for t in ("aws_iam_policy", "aws_s3_bucket_policy", "aws_kms_key_policy", "aws_iam_role"):
            with self.subTest(type=t):
                code, out = run({}, {}, [rc(t + ".x", None, {"name": "x"})])
                self.assertEqual(code, 1, out)
                self.assertIn("iam-change", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
