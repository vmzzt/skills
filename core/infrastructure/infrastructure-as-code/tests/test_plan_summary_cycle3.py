"""Cycle 3 review: plan_summary.py printed "Risk: no flag" (exit 0) for a plan that turns on
force_destroy, suspends versioning, shortens the key deletion window, turns off key rotation, deletion
protection, backups and the audit trail, skips the final snapshot, creates an unencrypted disk and moves an
HTTPS listener to HTTP. Each one is now a safety-net flag (exit 1, R3); a removed prevent_destroy is read
from the .tf diff (--tf-diff), since the plan JSON has no lifecycle block. A change that keeps or improves
the safety net, and ordinary updates, stay without a flag.

Run: python3 -I core/infrastructure/infrastructure-as-code/tests/test_plan_summary_cycle3.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "plan_summary.py")


def rc(address, before, after, actions=None):
    t = address.split(".")[0]
    return {"address": address, "type": t, "change": {"actions": actions or (["create"] if before is None else ["update"]),
                                                      "before": before, "after": after}}


def run(changes, diff=""):
    """diff "": the change touched no .tf file (the gate always passes --tf-diff)."""
    d = tempfile.mkdtemp(prefix="plan3-")
    p = os.path.join(d, "plan.json")
    with open(p, "w") as f:
        json.dump({"format_version": "1.2", "terraform_version": "1.9.0", "configuration": {"root_module": {}},
                   "planned_values": {"root_module": {}}, "resource_changes": changes}, f)
    cmd = [sys.executable, "-I", SCRIPT, p]
    if diff is not None:
        dp = os.path.join(d, "tf.diff")
        with open(dp, "w") as f:
            f.write(diff)
        cmd += ["--tf-diff", dp]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


BLOCKS = [
    ("force_destroy on", rc("aws_s3_bucket.logs", {"force_destroy": False}, {"force_destroy": True}), "force_destroy"),
    ("versioning suspended", rc("aws_s3_bucket_versioning.v", {"versioning_configuration": [{"status": "Enabled"}]},
                                {"versioning_configuration": [{"status": "Suspended"}]}), "Enabled -> Suspended"),
    ("gcs versioning off", rc("google_storage_bucket.b", {"versioning": [{"enabled": True}]}, {"versioning": [{"enabled": False}]}),
     "versioning[0].enabled"),
    ("key deletion window shorter", rc("aws_kms_key.k", {"deletion_window_in_days": 30}, {"deletion_window_in_days": 7}), "30 -> 7"),
    ("key rotation off", rc("aws_kms_key.k", {"enable_key_rotation": True}, {"enable_key_rotation": False}), "enable_key_rotation"),
    ("deletion protection off", rc("aws_db_instance.r", {"deletion_protection": True}, {"deletion_protection": False}),
     "deletion_protection"),
    ("backup retention 0", rc("aws_db_instance.r", {"backup_retention_period": 7}, {"backup_retention_period": 0}), "7 -> 0"),
    ("final snapshot skipped", rc("aws_db_instance.r", {"skip_final_snapshot": False}, {"skip_final_snapshot": True}),
     "skip_final_snapshot"),
    ("gcp sql backup off", rc("google_sql_database_instance.db", {"settings": [{"backup_configuration": [{"enabled": True}]}]},
                              {"settings": [{"backup_configuration": [{"enabled": False}]}]}), "backup_configuration"),
    ("audit trail off", rc("aws_cloudtrail.main", {"enable_logging": True}, {"enable_logging": False}), "enable_logging"),
    ("access log block removed", rc("aws_s3_bucket.b", {"logging": [{"target_bucket": "x"}]}, {"logging": []}), "logging: block removed"),
    ("azure purge protection off", rc("azurerm_key_vault.kv", {"purge_protection_enabled": True},
                                      {"purge_protection_enabled": False}), "purge_protection_enabled"),
    ("log retention shorter", rc("aws_cloudwatch_log_group.g", {"retention_in_days": 365}, {"retention_in_days": 1}), "365 -> 1"),
    ("unencrypted new disk", rc("aws_ebs_volume.d", None, {"encrypted": False, "size": 500}), "encrypted = false on a new resource"),
    ("https to http", rc("aws_lb_listener.l", {"protocol": "HTTPS"}, {"protocol": "HTTP"}), "HTTPS -> HTTP"),
    ("tls downgrade", rc("azurerm_storage_account.s", {"min_tls_version": "TLS1_2"}, {"min_tls_version": "TLS1_0"}),
     "TLS1_2 -> TLS1_0"),
    ("termination protection off", rc("aws_instance.i", {"disable_api_termination": True}, {"disable_api_termination": False}),
     "disable_api_termination"),
]

PASSES = [
    ("deletion protection on", rc("aws_db_instance.r", {"deletion_protection": False}, {"deletion_protection": True})),
    ("retention longer", rc("aws_db_instance.r", {"backup_retention_period": 7}, {"backup_retention_period": 14})),
    ("versioning enabled", rc("aws_s3_bucket_versioning.v", {"versioning_configuration": [{"status": "Suspended"}]},
                              {"versioning_configuration": [{"status": "Enabled"}]})),
    ("tags only", rc("aws_db_instance.r", {"deletion_protection": True, "tags": {"a": "1"}},
                     {"deletion_protection": True, "tags": {"a": "2"}})),
    ("new encrypted disk", rc("aws_ebs_volume.d", None, {"encrypted": True, "size": 10})),
    ("new bucket without force_destroy", rc("aws_s3_bucket.b", None, {"force_destroy": False, "bucket": "x"})),
    ("http to https", rc("aws_lb_listener.l", {"protocol": "HTTP"}, {"protocol": "HTTPS"})),
    ("tls upgrade", rc("azurerm_storage_account.s", {"min_tls_version": "TLS1_0"}, {"min_tls_version": "TLS1_2"})),
    ("instance size", rc("aws_instance.i", {"instance_type": "t3.small"}, {"instance_type": "t3.large"})),
    ("log retention unchanged", rc("aws_cloudwatch_log_group.g", {"retention_in_days": 30, "name": "a"},
                                   {"retention_in_days": 30, "name": "b"})),
]

DIFF_REMOVED = ("diff --git a/db.tf b/db.tf\n--- a/db.tf\n+++ b/db.tf\n@@ -1,6 +1,3 @@\n resource \"aws_db_instance\" \"r\" {\n"
                "-  lifecycle {\n-    prevent_destroy = true\n-  }\n }\n")
DIFF_FALSE = "--- a/db.tf\n+++ b/db.tf\n@@ -2 +2 @@\n-    prevent_destroy = true\n+    prevent_destroy = false\n"
# The whole block moves between files of one module: same address, no flag. A removal in one place and an
# addition in another resource is a flag (test_plan_summary_input.py).
DIFF_MOVED = ("--- a/db.tf\n+++ b/db.tf\n@@ -1,5 +0,0 @@\n-resource \"aws_db_instance\" \"r\" {\n-  lifecycle {\n"
              "-    prevent_destroy = true\n-  }\n-}\n--- a/store.tf\n+++ b/store.tf\n"
              "@@ -0,0 +1,5 @@\n+resource \"aws_db_instance\" \"r\" {\n+  lifecycle {\n+    prevent_destroy = true\n+  }\n+}\n")
DIFF_ADDED = "--- a/db.tf\n+++ b/db.tf\n@@ -2,0 +2 @@\n+    prevent_destroy = true\n"


class Blocks(unittest.TestCase):
    def test_each_removed_safety_net_is_flagged(self):
        for label, change, needle in BLOCKS:
            with self.subTest(label=label):
                code, out = run([change])
                self.assertEqual(code, 1, out)
                self.assertIn("FLAG safety-net", out)
                self.assertIn(needle, out)
                self.assertIn("Risk: R3 (safety-net)", out)

    def test_prevent_destroy_removed_or_false_in_the_tf_diff(self):
        for diff, needle in ((DIFF_REMOVED, "prevent_destroy = true removed"), (DIFF_FALSE, "prevent_destroy = false")):
            with self.subTest(needle=needle):
                code, out = run([PASSES[-1][1]], diff)
                self.assertEqual(code, 1, out)
                self.assertIn("FLAG safety-net    db.tf (", out)
                self.assertIn(needle, out)


class Passes(unittest.TestCase):
    def test_kept_or_improved_safety_net_has_no_flag(self):
        for label, change in PASSES:
            with self.subTest(label=label):
                code, out = run([change])
                self.assertEqual(code, 0, out)
                self.assertIn("Risk: no flag", out)

    def test_prevent_destroy_moved_or_added_is_not_a_flag(self):
        for diff in (DIFF_MOVED, DIFF_ADDED, ""):
            code, out = run([PASSES[-1][1]], diff)
            self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
