"""Tests of scripts/roles.py (role tables and the stage x risk policy) and scripts/wave_log.py.

Expected values come from the rules of the skill and of CONTRACT section 3 (cheapest role, climb one
role with a written reason, frontier only after two failed strong attempts, R3 merged by a person,
other model family at R3), and from deliver-task Step 2 and review Step 1, never from the scripts.

Run: python3 -I core/workflow/ship-wave/tests/test_wave.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
ROLES = os.path.join(HERE, "scripts", "roles.py")
LOG = os.path.join(HERE, "scripts", "wave_log.py")
INSTALL = os.path.join(ROOT, "install")


def run(script, *args, stdin=None):
    r = subprocess.run([sys.executable, "-I", script, *args], capture_output=True, text=True, input=stdin)
    return r.returncode, r.stdout + r.stderr


def tables(tmp, stages_edit=None, extra=None):
    """Copy the real tables into tmp, optionally editing stages.yaml text or adding files."""
    for f in os.listdir(INSTALL):
        if f.endswith(".yaml"):
            shutil.copy(os.path.join(INSTALL, f), tmp)
    if stages_edit:
        p = os.path.join(tmp, "stages.yaml")
        text = open(p, encoding="utf-8").read()
        old, new = stages_edit
        assert old in text, old
        open(p, "w", encoding="utf-8").write(text.replace(old, new, 1))
    for name, body in (extra or {}).items():
        open(os.path.join(tmp, name), "w", encoding="utf-8").write(body)
    return tmp


class RoleTables(unittest.TestCase):
    def test_repository_tables_pass(self):
        code, out = run(ROLES, "--check")
        self.assertEqual(code, 0, out)
        self.assertIn("roles: ok", out)

    def test_cell_below_floor_is_rejected(self):
        # review Step 1: R3 has strong reviewers; a cheaper cell breaks the floor
        with tempfile.TemporaryDirectory() as t:
            tables(t, ("  R3: strong                 # Spec and Guard", "  R3: standard               # Spec and Guard"))
            code, out = run(ROLES, "--check", "--tables", t)
        self.assertEqual(code, 1, out)
        self.assertIn("below the floor strong", out)

    def test_security_review_skipped_at_r3_is_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            tables(t, ("  R3: strong                 # secure-review", "  R3: ci-only                # secure-review"))
            code, out = run(ROLES, "--check", "--tables", t)
        self.assertEqual(code, 1, out)

    def test_frontier_is_never_a_cell(self):
        with tempfile.TemporaryDirectory() as t:
            tables(t, ("  R3: strong                 # small PRs", "  R3: frontier               # small PRs"))
            code, out = run(ROLES, "--check", "--tables", t)
        self.assertEqual(code, 1, out)
        self.assertIn("escalation", out)

    def test_r3_merged_by_the_wave_is_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            tables(t, ("human-merge:                 # a person merges; the wave never does, not even into the integration branch\n  R0: no\n  R1: no\n  R2: no\n  R3: yes",
                       "human-merge:\n  R0: no\n  R1: no\n  R2: no\n  R3: no"))
            code, out = run(ROLES, "--check", "--tables", t)
        self.assertEqual(code, 1, out)
        self.assertIn("human-merge.R3", out)

    def test_hidden_character_is_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            tables(t, extra={"roles.zz.yaml": "mechanical: a\u202e\nstandard: b\nstrong: c\nfrontier: d\n"})
            code, out = run(ROLES, "--check", "--tables", t)
        self.assertEqual(code, 1, out)
        self.assertIn("U+202E", out)

    def test_extra_role_is_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            tables(t, extra={"roles.zz.yaml": "mechanical: a\nstandard: b\nstrong: c\nfrontier: d\nexpert: e\n"})
            code, out = run(ROLES, "--check", "--tables", t)
        self.assertEqual(code, 1, out)

    def test_unset_role_gives_no_model(self):
        code, out = run(ROLES, "--stage", "implement", "--level", "R1", "--tool", "local")
        self.assertEqual(code, 1, out)
        self.assertIn("unset", out)

    def test_ci_only_stage_needs_no_model(self):
        code, out = run(ROLES, "--stage", "security-review", "--level", "R0", "--tool", "local", "--profile-tools", "local", "--json")
        self.assertEqual(code, 0, out)
        self.assertIsNone(json.loads(out)["model"])

    def test_r3_review_names_other_family_and_human_merge(self):
        code, out = run(ROLES, "--stage", "review", "--level", "R3", "--tool", "claude-code",
                        "--profile-tools", "claude-code,codex", "--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(data["role"], "strong")
        self.assertTrue(data["human_merge"])
        self.assertEqual(data["review"]["other_family"], "required")
        self.assertIn("security", data["review"]["seats"])
        self.assertIn("codex", data["review"]["other_family_tools"])
        self.assertNotIn("claude-code", data["review"]["other_family_tools"])

    def test_required_other_family_unmet_is_needs_human(self):
        with tempfile.TemporaryDirectory() as t:
            tables(t)
            for f in ("roles.codex.yaml", "roles.gemini-cli.yaml", "roles.local.yaml"):
                os.remove(os.path.join(t, f))
            p = os.path.join(t, "stages.yaml")
            text = open(p, encoding="utf-8").read().split("families:")[0]
            open(p, "w", encoding="utf-8").write(text)
            code, out = run(ROLES, "--stage", "review", "--level", "R3", "--tool", "claude-code", "--json", "--tables", t,
                            "--profile-tools", "claude-code")
        self.assertEqual(code, 1, out)
        self.assertTrue(json.loads(out.split("\n}\n")[0] + "\n}")["needs_human"])

    def test_bad_level_is_usage_error(self):
        code, out = run(ROLES, "--stage", "review", "--level", "level-two", "--tool", "codex", "--profile-tools", "codex")
        self.assertEqual(code, 2, out)
        code, out = run(ROLES, "--stage", "review", "--level", "R1", "--level", "R2", "--tool", "codex", "--profile-tools", "codex")
        self.assertEqual(code, 2, out)

    def test_reference_copy_of_the_cells_matches_stages_yaml(self):
        # references/roles.md shows the default cells; a copy that drifts would mislead the approval table
        import importlib.util
        spec = importlib.util.spec_from_file_location("roles", ROLES)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        stages = mod.read_stages(os.path.join(INSTALL, "stages.yaml"))
        text = open(os.path.join(HERE, "references", "roles.md"), encoding="utf-8").read()
        for stage in mod.STAGES:
            row = "| " + stage + " | " + " | ".join(stages[stage][lv] for lv in mod.LEVELS) + " |"
            self.assertIn(row, text, stage)

    def test_other_family_tool_outside_the_profile_is_needs_human(self):
        # the codex table is installed, but the owner pays only for claude-code: no other family to call
        code, out = run(ROLES, "--stage", "review", "--level", "R3", "--tool", "claude-code",
                        "--profile-tools", "claude-code", "--json")
        self.assertEqual(code, 1, out)
        data = json.loads(out[:out.rindex("}") + 1])
        self.assertTrue(data["needs_human"])
        self.assertEqual(data["review"]["other_family_tools"], [])

    def test_same_family_of_the_profile_counts(self):
        # a local runner serving the author's family is not another family
        code, out = run(ROLES, "--stage", "review", "--level", "R3", "--tool", "claude-code",
                        "--profile-tools", "claude-code,local", "--same-family", "local=claude-code", "--json")
        self.assertEqual(code, 1, out)

    def test_installed_layout_is_found_without_tables_flag(self):
        # install.sh links the skill folder and _stages.yaml, _roles.<tool>.yaml into the skills folder
        with tempfile.TemporaryDirectory() as t:
            os.symlink(HERE, os.path.join(t, "ship-wave"))
            os.symlink(os.path.join(INSTALL, "stages.yaml"), os.path.join(t, "_stages.yaml"))
            os.symlink(os.path.join(INSTALL, "roles.codex.yaml"), os.path.join(t, "_roles.codex.yaml"))
            code, out = run(os.path.join(t, "ship-wave", "scripts", "roles.py"), "--check")
        self.assertEqual(code, 0, out)
        self.assertIn("roles.codex.yaml", out)
        self.assertNotIn("roles.claude-code.yaml", out)


def current_policy():
    out = subprocess.run([sys.executable, "-I", ROLES, "--check"], capture_output=True, text=True).stdout
    return [l.split()[1] for l in out.splitlines() if l.startswith("policy: ")][0]


POLICY = current_policy()


def record(**over):
    rec = {"policy": POLICY,
        "date": "2026-12-18", "ticket": "TRK-1", "pr": "https://git.example.com/acme/app/pull/1",
        "merge_sha": "abc1234", "target": "dev", "level_triage": "R1", "level_scan": "R1", "level_final": "R1",
        "stages": {
            "triage": {"role": "mechanical", "tool": "codex", "model": "m1", "account": "team"},
            "test-author": {"role": "standard", "tool": "codex", "model": "m2", "account": "team"},
            "implement": {"role": "standard", "tool": "codex", "model": "m2", "account": "team"},
            "review": {"role": "standard", "tool": "claude-code", "model": "m3", "account": "personal"},
            "security-review": {"role": "ci-only"},
        },
        "review": {"type": "agent", "seats": [{"seat": "spec-guard", "tool": "claude-code"}], "rounds": 1,
                   "first_pass": True},
        "cost": "n/d", "merged_by": "agent", "post_deploy": "green", "result": "merged",
    }
    rec.update(over)
    return rec


# an approval names the ticket and the levels it lowers (from the highest of triage and scan, to the final)
APPROVALS = [
    {"id": "approval-a", "date": "2026-12-18", "ticket": "TRK-1", "from": "R2", "to": "R1"},
    {"id": "approval-b", "date": "2026-12-18", "ticket": "TRK-1", "from": "R3", "to": "R2"},
    {"id": "approval-c", "date": "2026-12-19", "ticket": "TRK-1", "from": "R2", "to": "R1"},
    {"id": "approval-d", "date": "2026-12-18", "ticket": "TRK-9", "from": "R2", "to": "R1"},
]
OVERRIDE = {"date": "2026-12-18", "approval": "approval-a"}       # TRK-1 R2 -> R1
OVERRIDE_B = {"date": "2026-12-18", "approval": "approval-b"}     # TRK-1 R3 -> R2


OPEN_OK = {"category": "external-dependency", "evidence": "vendor API returns 503 since 2026-12-18, status page linked in the PR",
           "unblock_attempt": "retried 3 times over 2 hours, asked the vendor channel, no ETA"}


class WaveLog(unittest.TestCase):
    def check(self, *recs, extra=(), approvals=APPROVALS, base=("--no-base",)):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "wave-log.jsonl")
            with open(p, "w", encoding="utf-8") as f:
                for r in recs:
                    f.write(json.dumps(r) + "\n")
            opts = []
            if approvals is not None:
                ap = os.path.join(t, "approvals.jsonl")
                with open(ap, "w", encoding="utf-8") as f:
                    for a in approvals:
                        f.write(json.dumps(a) + "\n")
                opts = ["--approvals", ap]
            return run(LOG, "check", p, "--integration", "dev", *opts, *base, *extra)

    def test_valid_record_passes(self):
        code, out = self.check(record())
        self.assertEqual(code, 0, out)
        self.assertIn("wave_log: ok", out)

    def test_climb_without_reason_fails(self):
        rec = record()
        rec["stages"]["implement"]["role"] = "strong"
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("without climb.reason", out)

    def test_climb_one_role_with_reason_passes(self):
        rec = record()
        rec["stages"]["implement"].update(role="strong", climb={"reason": "two red CI rounds on the same test"})
        self.assertEqual(self.check(rec)[0], 0)

    def test_climb_two_roles_fails_even_with_reason(self):
        rec = record()
        rec["stages"]["triage"].update(role="strong", climb={"reason": "felt risky"})
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("more than one role", out)

    def test_frontier_needs_two_failed_strong_attempts(self):
        rec = record(level_triage="R3", level_final="R3", merged_by="person")
        rec["stages"]["implement"].update(role="frontier", climb={"reason": "strong failed"}, strong_failures=1)
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("strong_failures >= 2", out)

    def test_role_below_policy_fails(self):
        rec = record(level_triage="R2", level_final="R2")
        rec["stages"]["review"]["role"] = "mechanical"
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("below the policy cell", out)

    def test_r3_merged_by_agent_fails(self):
        rec = record(level_triage="R3", level_final="R3")
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("a person merges this level", out)

    def test_agent_merge_into_main_fails(self):
        code, out = self.check(record(target="main"))
        self.assertEqual(code, 1, out)
        self.assertIn("protected branch 'main'", out)

    def test_r3_same_family_review_fails(self):
        rec = record(level_triage="R3", level_final="R3", merged_by="person")
        for s in ("triage", "spec", "test-author", "implement", "review", "security-review"):
            rec["stages"][s] = {"role": "strong", "tool": "codex", "model": "m4", "account": "team"}
        rec["review"]["seats"] = [{"seat": x, "tool": "codex"} for x in ("spec", "guard", "security")]
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("other-family required", out)
        rec["review"]["seats"][0]["tool"] = "claude-code"
        self.assertEqual(self.check(rec)[0], 0)

    def test_estimated_cost_fails(self):
        code, out = self.check(record(cost="about 3 usd"))
        self.assertEqual(code, 1, out)
        self.assertIn("never an estimate", out)

    def test_lowered_level_needs_owner_override(self):
        rec = record(level_triage="R2")
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        rec["owner_override"] = dict(OVERRIDE)
        self.assertEqual(self.check(rec)[0], 0)

    def test_missing_seat_fails(self):
        rec = record()
        rec["review"]["seats"] = []
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("seat(s) spec-guard", out)

    def test_rewritten_log_fails(self):
        with tempfile.TemporaryDirectory() as t:
            old, new = os.path.join(t, "old.jsonl"), os.path.join(t, "new.jsonl")
            for path, rec in ((old, record()), (new, record(cost="12 usd"))):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(json.dumps(rec) + "\n")
            code, out = run(LOG, "check", new, "--previous", old)
        self.assertEqual(code, 1, out)
        self.assertIn("rewritten", out)

    def test_append_refuses_a_bad_record(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "log.jsonl")
            code, out = run(LOG, "append", p, "--record", "-", "--integration", "dev", stdin=json.dumps(record(target="main")))
            self.assertEqual(code, 1, out)
            self.assertFalse(os.path.exists(p))
            code, out = run(LOG, "append", p, "--record", "-", "--integration", "dev", stdin=json.dumps(record()))
            self.assertEqual(code, 0, out)
            with open(p, encoding="utf-8") as f:
                self.assertEqual(len(f.read().splitlines()), 1)

    def test_level_raised_mid_way_keeps_the_honest_line(self):
        # R1 at triage, implement ran at R1 with standard; the scan on the head said R3: a person merged
        rec = record(level_triage="R1", level_scan="R3", level_final="R3", merged_by="person")
        for s in ("triage", "test-author", "implement"):
            rec["stages"][s]["level"] = "R1"
        rec["stages"]["spec"] = {"role": "strong", "tool": "codex", "model": "m4", "account": "team"}
        rec["stages"]["review"] = {"role": "strong", "tool": "claude-code", "model": "m5", "account": "personal"}
        rec["stages"]["security-review"] = {"role": "strong", "tool": "claude-code", "model": "m5", "account": "personal"}
        rec["review"]["seats"] = [{"seat": x, "tool": "claude-code"} for x in ("spec", "guard", "security")]
        code, out = self.check(rec)
        self.assertEqual(code, 0, out)

    def test_review_at_a_lower_level_does_not_count_for_the_merge(self):
        rec = record(level_triage="R1", level_scan="R3", level_final="R3", merged_by="person")
        for s in rec["stages"]:
            rec["stages"][s]["level"] = "R1"
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("the merge is at R3", out)

    def test_lowered_by_the_owner_compares_stages_where_they_ran(self):
        # triage ran strong at R3; the owner lowered to R2 with a recorded override: no "two roles" climb
        rec = record(level_triage="R3", level_scan="R2", level_final="R2",
                     owner_override=dict(OVERRIDE_B))
        rec["stages"]["triage"].update(role="strong", level="R3")
        rec["stages"]["spec"] = {"role": "strong", "tool": "codex", "model": "m4", "account": "team"}
        code, out = self.check(rec)
        self.assertEqual(code, 0, out)

    def test_lowering_needs_a_real_owner_override(self):
        rec = record(level_triage="R3", level_scan="R3", level_final="R1", level_reason="x")
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("without owner_override", out)
        self.assertIn("a person merges this level", out)
        rec["owner_override"] = {"date": "2026-12-18", "text": "x"}
        self.assertIn("without owner_override", self.check(rec)[1])

    def test_override_filler_text_is_not_an_approval(self):
        # 20 or more characters of free text used to pass; now the override must name an approval
        # of Step 3 that exists in the wave's approval record, on the same date
        rec = record(level_triage="R2")
        rec["owner_override"] = {"date": "2026-12-18", "text": "aaaaaaaaaaaaaaaaaaaaaaaaaaaa"}
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("without owner_override", out)
        rec["owner_override"] = {"date": "2026-12-18", "approval": "approval-z"}
        self.assertIn("approval 'approval-z' is not in the approval record", self.check(rec)[1])
        rec["owner_override"] = {"date": "2026-12-18", "approval": "approval-c"}
        self.assertIn("approval 'approval-c' is dated 2026-12-19", self.check(rec)[1])
        rec["owner_override"] = dict(OVERRIDE)
        self.assertEqual(self.check(rec)[0], 0)

    def test_approval_of_another_ticket_or_other_levels_does_not_count(self):
        # one {id, date} line used to unlock any lowering of that day: now ticket and levels must match
        rec = record(level_triage="R2", owner_override={"date": "2026-12-18", "approval": "approval-d"})
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("approval 'approval-d' is for ticket TRK-9, not TRK-1", out)
        rec["owner_override"] = dict(OVERRIDE_B)
        self.assertIn("covers R3 -> R2, the record lowers R2 -> R1", self.check(rec)[1])

    def git_check(self, rec, base_has, pr_has, *extra):
        """The approval record read from the base ref: an entry added in the change itself does not count."""
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        with tempfile.TemporaryDirectory() as t:
            def g(*a):
                subprocess.run([*git, "-C", t, *a], check=True, capture_output=True)

            def put(entries):
                with open(os.path.join(t, "approvals.jsonl"), "w", encoding="utf-8") as f:
                    for a in entries:
                        f.write(json.dumps(a) + "\n")

            g("init", "-q", "-b", "work")
            put(base_has)
            g("add", "-A")
            g("commit", "-q", "-m", "base")
            g("update-ref", "refs/remotes/origin/dev", "HEAD")   # the integration branch (SKILL.md Step 3)
            put(pr_has)
            g("add", "-A")
            g("commit", "-q", "--allow-empty", "-m", "pr")
            with open(os.path.join(t, "log.jsonl"), "w", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
            return run(LOG, "check", os.path.join(t, "log.jsonl"), "--integration", "dev",
                       "--approvals", os.path.join(t, "approvals.jsonl"), *extra)

    def test_base_ref_that_is_the_head_is_refused(self):
        rec = record(level_triage="R2", owner_override=dict(OVERRIDE))
        code, out = self.git_check(rec, [], APPROVALS, "--base-ref", "HEAD")
        self.assertEqual(code, 2, out)
        self.assertIn("is the head", out)

    def test_approval_must_exist_in_the_base_ref(self):
        rec = record(level_triage="R2", owner_override=dict(OVERRIDE))
        code, out = self.git_check(rec, base_has=[], pr_has=APPROVALS)
        self.assertEqual(code, 1, out)
        self.assertIn("approval 'approval-a' is not in the approval record at the base", out)
        self.assertEqual(self.git_check(rec, base_has=APPROVALS, pr_has=APPROVALS)[0], 0)

    def coordinator(self, rec, *extra, log="w.jsonl", local_commit=False):
        """append at the tip of the integration branch: approvals merged there, the line not committed yet."""
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        with tempfile.TemporaryDirectory() as t:
            def g(*a):
                subprocess.run([*git, "-C", t, *a], check=True, capture_output=True)
            g("init", "-q", "-b", "dev")
            g("commit", "-q", "--allow-empty", "-m", "base")
            g("update-ref", "refs/remotes/origin/dev", "HEAD")
            ap = os.path.join(t, "approvals.jsonl")
            with open(ap, "w", encoding="utf-8") as f:
                f.write("".join(json.dumps(a) + "\n" for a in APPROVALS))
            g("add", "-A")
            g("commit", "-q", "-m", "approvals")
            if not local_commit:
                g("update-ref", "refs/remotes/origin/dev", "HEAD")
            return run(LOG, "append", os.path.join(t, log), "--record", "-", "--integration", "dev",
                       "--approvals", ap, *extra, stdin=json.dumps(rec))

    def test_append_at_the_integration_tip_reads_the_merged_approval(self):
        rec = record(level_triage="R2", owner_override=dict(OVERRIDE))
        for r in (rec, record()):
            code, out = self.coordinator(r)
            self.assertEqual(code, 0, out)

    def test_append_does_not_count_an_approval_only_committed_here(self):
        rec = record(level_triage="R2", owner_override=dict(OVERRIDE))
        code, out = self.coordinator(rec, local_commit=True)
        self.assertEqual(code, 1, out)
        self.assertIn("not in the approval record at the base", out)
        for ref in ("HEAD", "dev"):   # a local ref proves no merge
            code, out = self.coordinator(rec, "--base-ref", ref, local_commit=True)
            self.assertEqual(code, 2, out)

    def test_append_creates_the_folder_of_the_first_log(self):
        code, out = self.coordinator(record(), log=os.path.join(".agent", "w.jsonl"))
        self.assertEqual(code, 0, out)

    def test_first_wave_has_no_approval_record_and_no_folder(self):
        # Step 3: no lowered level, no line; the profile still names the path
        for rec, want in ((record(), 0), (record(level_triage="R2", owner_override=dict(OVERRIDE)), 1)):
            with tempfile.TemporaryDirectory() as t:
                for a in (("init", "-q", "-b", "dev"), ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c",
                          "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "b"),
                          ("update-ref", "refs/remotes/origin/dev", "HEAD")):
                    subprocess.run(["git", "-C", t, *a], check=True, capture_output=True)
                code, out = run(LOG, "append", os.path.join(t, ".agent", "w.jsonl"), "--record", "-", "--integration",
                                "dev", "--approvals", os.path.join(t, ".agent", "ap.jsonl"), stdin=json.dumps(rec))
            self.assertEqual(code, want, out)

    def test_log_and_approvals_reach_a_commit_and_the_scan_says_who_merges_each(self):
        # install.sh --project writes .agent/ to .git/info/exclude; the scan reads .agent/** as R3. The log is a
        # record (R0, the wave merges it), an approval lowers a level (R3, a person merges it)
        text = open(os.path.join(ROOT, "profiles", "_template", "profile.md"), encoding="utf-8").read()
        paths = {k: re.search(rf'(?m)^  {k}: "([^"]+)"', text.split("\nwave:")[1]).group(1) for k in ("log", "approvals")}
        skill = " ".join(open(os.path.join(HERE, "SKILL.md"), encoding="utf-8").read().split())
        scan = os.path.join(ROOT, "core", "workflow", "fast-lane", "scripts", "risk_scan.py")
        with tempfile.TemporaryDirectory() as t:
            def g(*a, ok=True):
                return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c",
                                       "commit.gpgsign=false", "-C", t, *a], check=ok, capture_output=True, text=True)
            g("init", "-q", "-b", "dev")
            with open(os.path.join(t, "a.txt"), "w", encoding="utf-8") as f:
                f.write("x\n")
            g("add", "-A")
            g("commit", "-q", "-m", "b")
            g("update-ref", "refs/remotes/origin/dev", "HEAD")
            os.makedirs(os.path.join(t, ".git", "info"), exist_ok=True)
            with open(os.path.join(t, ".git", "info", "exclude"), "a", encoding="utf-8") as f:
                f.write(".agent/\n")
            opts = ("--integration", "dev", "--approvals", os.path.join(t, paths["approvals"]))
            log = os.path.join(t, paths["log"])
            self.assertEqual(run(LOG, "append", log, "--record", "-", *opts, stdin=json.dumps(record()))[0], 0)
            g("add", paths["log"])   # as Step 8 says: "Commit the log"
            g("commit", "-q", "-m", "chore(wave): log")
            code, out = run(LOG, "check", log, *opts)
            self.assertEqual(code, 0, out)
            self.assertIn('"minimum": "R0"', run(scan, "--repo", t, "--base", "refs/remotes/origin/dev")[1])
            g("checkout", "-q", "-b", "approvals", "refs/remotes/origin/dev")
            os.makedirs(os.path.dirname(os.path.join(t, paths["approvals"])), exist_ok=True)
            with open(os.path.join(t, paths["approvals"]), "w", encoding="utf-8") as f:
                f.write(json.dumps(APPROVALS[0]) + "\n")
            self.assertNotEqual(g("add", paths["approvals"], ok=False).returncode, 0)
            self.assertIn("the file added with `git add -f`", skill)
            g("add", "-f", paths["approvals"])
            g("commit", "-q", "-m", "chore(wave): approvals")
            self.assertIn('"minimum": "R3"', run(scan, "--repo", t, "--base", "refs/remotes/origin/dev")[1])

    def test_unwritable_log_and_unreadable_record_are_usage_errors(self):
        with tempfile.TemporaryDirectory() as t:
            blocker = os.path.join(t, "file")
            with open(blocker, "wb") as f:
                f.write(b"\xff\xfe")
            for log, rec, text in ((os.path.join(blocker, "w.jsonl"), "-", json.dumps(record())),
                                   (os.path.join(t, "w.jsonl"), blocker, None)):
                code, out = run(LOG, "append", log, "--record", rec, stdin=text)
                self.assertEqual(code, 2, out)
                self.assertNotIn("Traceback", out)

    def test_branch_list_pasted_from_yaml_is_refused(self):
        # "[dev, main]" matched no branch, so an agent merge into protected dev passed
        for opt in ("--protected", "--integration"):
            for value in ("[dev, main]", "dev, main", "[dev,main]"):
                with tempfile.TemporaryDirectory() as t:
                    code, out = run(LOG, "append", os.path.join(t, "w.jsonl"), "--record", "-", opt, value,
                                    stdin=json.dumps(record()))
                self.assertEqual(code, 2, (opt, value, out))

    def test_check_with_previous_counts_the_old_policy_lines(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "w.jsonl")
            with open(p, "w", encoding="utf-8") as f:
                f.write(json.dumps(record()) + "\n")
            code, out = run(LOG, "check", p, "--previous", p, "--integration", "dev")
            self.assertEqual(code, 0, out)
            self.assertIn("(1 line(s), 0 of an old policy)", out)

    def test_approvals_outside_git_need_no_base_flag(self):
        rec = record(level_triage="R2", owner_override=dict(OVERRIDE))
        code, out = self.check(rec, base=())
        self.assertEqual(code, 2, out)
        self.assertIn("--no-base", out)

    def test_override_without_an_approval_record_fails(self):
        rec = record(level_triage="R2", owner_override=dict(OVERRIDE))
        code, out = self.check(rec, approvals=None)
        self.assertEqual(code, 1, out)
        self.assertIn("--approvals", out)

    def test_stage_level_below_triage_fails(self):
        # stage.level is self-declared; a stage cannot claim a level under the one triage set
        rec = record(level_triage="R2", level_scan="R2", level_final="R2")
        rec["stages"]["spec"] = {"role": "strong", "tool": "codex", "model": "m4", "account": "team"}
        for s in ("test-author", "implement"):
            rec["stages"][s]["level"] = "R0"
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("implement: level R0 is below the floor R2", out)

    def test_stage_level_below_an_override_floor_fails(self):
        rec = record(level_triage="R3", level_scan="R2", level_final="R2", owner_override=dict(OVERRIDE_B))
        rec["stages"]["triage"].update(role="strong", level="R3")
        rec["stages"]["spec"] = {"role": "strong", "tool": "codex", "model": "m4", "account": "team", "level": "R1"}
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("spec: level R1 is below the floor R2", out)

    def test_scan_above_final_blocks_the_agent_merge(self):
        code, out = self.check(record(level_scan="R3"))
        self.assertEqual(code, 1, out)
        self.assertIn("a person merges this level", out)

    def test_seat_without_tool_cannot_satisfy_other_family(self):
        rec = record(level_triage="R3", level_final="R3", merged_by="person")
        for s in ("triage", "spec", "test-author", "implement", "review", "security-review"):
            rec["stages"][s] = {"role": "strong", "tool": "codex", "model": "m4", "account": "team"}
        rec["review"]["seats"] = [{"seat": "spec", "tool": "codex"}, {"seat": "guard", "tool": "codex"},
                                  {"seat": "security"}]
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("tool '' missing", out)
        self.assertIn("other-family required", out)

    def test_r3_without_security_seat_fails(self):
        rec = record(level_triage="R3", level_final="R3", merged_by="person")
        for s in ("triage", "spec", "test-author", "implement", "review", "security-review"):
            rec["stages"][s] = {"role": "strong", "tool": "codex", "model": "m4", "account": "team"}
        rec["review"]["seats"] = [{"seat": "spec", "tool": "claude-code"}, {"seat": "guard", "tool": "codex"}]
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("seat(s) security", out)

    def open_line(self, result, **reason):
        rec = record(result=result, merged_by=None, target=None, merge_sha=None)
        del rec["level_scan"]
        if reason is not None:
            rec["open_reason"] = dict(OPEN_OK, **reason)
        return rec

    def test_open_result_without_a_reason_fails(self):
        for result in ("needs-human", "stopped", "waiting-human"):
            rec = self.open_line(result)
            del rec["open_reason"]
            code, out = self.check(rec)
            self.assertEqual(code, 1, (result, out))
            self.assertIn("open_reason", out)

    def test_open_result_with_a_closed_list_reason_passes(self):
        for cat in ("hostile", "author-draft", "changes-direction", "unsafe-to-do", "external-dependency",
                    "owner-decision", "author-only-fact"):
            code, out = self.check(self.open_line("needs-human", category=cat))
            self.assertEqual(code, 0, (cat, out))

    def test_backlog_and_small_work_are_not_reasons(self):
        for cat in ("backlog", "needs-rebase", "needs-tests", "small-decision", "later"):
            code, out = self.check(self.open_line("stopped", category=cat))
            self.assertEqual(code, 1, (cat, out))
            self.assertIn("closed list", out)

    def test_open_reason_needs_evidence_and_an_unblock_attempt(self):
        for key in ("evidence", "unblock_attempt"):
            code, out = self.check(self.open_line("needs-human", **{key: "  "}))
            self.assertEqual(code, 1, (key, out))
            self.assertIn(key, out)

    def test_merged_line_needs_no_open_reason(self):
        self.assertEqual(self.check(record())[0], 0)

    def test_cost_detail_is_read_from_the_runtime(self):
        ok = {"input": 1200, "cache_read": 90000, "cache_write": 4000, "output": 800, "reasoning": "n/d"}
        self.assertEqual(self.check(record(cost_detail=ok))[0], 0)
        code, out = self.check(record(cost_detail=dict(ok, cache_read="about 90k")))
        self.assertEqual(code, 1, out)
        self.assertIn("cost_detail", out)
        code, out = self.check(record(cost_detail=dict(ok, extra=1)))
        self.assertEqual(code, 1, out)
        self.assertIn("cost_detail", out)

    def test_too_many_review_rounds_is_needs_human(self):
        rec = record()
        rec["review"]["rounds"] = 4
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("needs-human", out)

    def test_red_post_deploy_is_not_merged(self):
        code, out = self.check(record(post_deploy="red"))
        self.assertEqual(code, 1, out)
        self.assertIn("reopened", out)

    def test_append_refuses_an_old_policy(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "log.jsonl")
            code, out = run(LOG, "append", p, "--record", "-", stdin=json.dumps(record(policy="000000000000")))
        self.assertEqual(code, 1, out)
        self.assertIn("not the hash of the tables in force", out)

    def test_bad_types_are_findings_not_tracebacks(self):
        rec = record(level_triage="R3", level_final="R3", merged_by="person")
        rec["stages"]["implement"].update(role="frontier", strong_failures="two", climb="x")
        rec["review"]["seats"] = "spec"
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertNotIn("Traceback", out)

    def test_merged_line_without_scan_fails(self):
        # triage R2, the scan said R3 and was left out: the agent merge must not pass
        rec = record(level_triage="R2", level_final="R2")
        del rec["level_scan"]
        rec["stages"]["spec"] = {"role": "strong", "tool": "codex", "model": "m4", "account": "team"}
        code, out = self.check(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("level_scan", out)
        stopped = record(result="stopped", merged_by=None, target=None, open_reason=OPEN_OK)
        del stopped["level_scan"]
        self.assertEqual(self.check(stopped)[0], 0)

    def test_line_of_an_old_policy_is_reported_not_failed(self):
        old = record(policy="0123456789ab", cost="about 3 usd")
        code, out = self.check(old)
        self.assertEqual(code, 0, out)
        self.assertIn("old policy", out)

    def test_review_lookup_needs_profile_tools(self):
        code, out = run(ROLES, "--stage", "review", "--level", "R1", "--tool", "codex")
        self.assertEqual(code, 2, out)
        self.assertIn("--profile-tools", out)

    def test_every_written_review_lookup_passes_the_profile_tools(self):
        # the lookup exits 2 without --profile-tools, so a text that leaves it out stops the agent
        import glob
        import re
        found = 0
        for pat in ("core/workflow/review/**/*.md", "core/workflow/ship-wave/**/*.md", "evals/ship-wave/*.md"):
            for p in glob.glob(os.path.join(ROOT, pat), recursive=True):
                text = open(p, encoding="utf-8").read()
                for m in re.finditer(r"roles\.py\"?\s+--stage\s+(?:review|security-review)\b[^`\n]*(?:\n[^`\n]*)?", text):
                    found += 1
                    self.assertIn("--profile-tools", m.group(0), os.path.relpath(p, ROOT))
        self.assertGreater(found, 4)

    def test_policy_hash_ignores_comments(self):
        with tempfile.TemporaryDirectory() as t:
            tables(t)
            a = [l for l in run(ROLES, "--check", "--tables", t)[1].splitlines() if l.startswith("policy: ")]
            p = os.path.join(t, "stages.yaml")
            with open(p, "a", encoding="utf-8") as f:
                f.write("# a comment changes no rule\n")
            b = [l for l in run(ROLES, "--check", "--tables", t)[1].splitlines() if l.startswith("policy: ")]
        self.assertEqual(a, b)

    def test_missing_log_is_usage_error(self):
        code, out = run(LOG, "check", "/nonexistent/log.jsonl")
        self.assertEqual(code, 2, out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
