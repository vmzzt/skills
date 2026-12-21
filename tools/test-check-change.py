#!/usr/bin/env python3
"""Tests of tools/check-change.py on throwaway repositories (no network, no model call).

Each expected value comes from the rule in words, never from the script:
  record      AGENTS.md "Before delivering a change": a changed description publishes its trigger eval result
  subject     CONTRIBUTING.md item 4: Conventional Commits; the types are the ones of the conventional preset
  marks       CONTRIBUTING.md item 4: no AI marks
  start-link  AGENTS.md "Rules": a change to a trigger list of `fast-lane` Step 2 updates START.md

Run: python3 -I tools/test-check-change.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "check-change.py")

SKILL = "---\nname: {name}\ndescription: >-\n  {desc}\n---\n\n# {name}\n\n{body}\n"
LANE = """---
name: fast-lane
description: Small work. Use when the change is small.
---

# fast-lane

## Step 2. Triggers for the slow lane

| # | Trigger | How to check |
|---|---|---|
{rows}

With a diff, first run the scan:

| Exit | Do |
|---|---|
| 0 | read the hints |

## Step 3. Short impact map
"""
ROWS = [
    "| 1 | Fix of a security vulnerability or advisory | a CVE |",
    "| 2 | Version change of an external API or SDK (v1 to v2) | a base URL |",
    "| 4 | Authentication, session, token, permission or tenant | a guard |",
    "| 11 | Public route, webhook, job or external integration | a new handler |",
    "| 12 | Task returned from QA or a production incident | the card says so |",
]
# The slow-lane row of START.md in two states of this repository: PR 3 (5d0d979), where trigger 11 of
# `fast-lane` had no counterpart, and PR 4 (bf7392d), which added it.
START_PR3 = ("Vulnerability fix, external API version change (v1 to v2), data migration, auth, payment, personal data "
             "reaching a new role or sink, infra or CI, new dependency, ambiguous requirement, large or multi-repo "
             "change, hard-to-reverse data operation, a test or check made weaker, task back from QA")
START_PR4 = START_PR3.replace("large or multi-repo", "public route, webhook, job or external integration, large or multi-repo")
START = """# START

| The request is | Lane | Owner |
|---|---|---|
| Small clear change and no trigger below | fast | `fast-lane` |
| {slow} | slow | `deliver-task` (calls `task-intake` and every gate) |
| Open the PR, watch it until merge, public or not | either | `ship` |
"""


def git(cwd, *args, check=True):
    r = subprocess.run(["git", "-c", "user.name=Dev", "-c", "user.email=dev@example.com", "-c", "commit.gpgsign=false",
                        *args], cwd=cwd, capture_output=True, text=True)
    if check and r.returncode:
        raise AssertionError(f"git {args}: {r.stderr}")
    return r.stdout.strip()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="check-change-")
        self.d = self.tmp.name
        git(self.d, "init", "-q", "-b", "main")
        self.write({
            "core/quality/alpha/SKILL.md": SKILL.format(name="alpha", desc="Does alpha. Use when alpha.", body="Text."),
            "core/workflow/fast-lane/SKILL.md": LANE.format(rows="\n".join(ROWS)),
            "START.md": START.format(slow=START_PR4),
            "evals/RESULTS.md": "# Eval results\n",
        })
        self.commit("feat: first state")
        git(self.d, "checkout", "-q", "-b", "work")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, files):
        for rel, text in files.items():
            p = os.path.join(self.d, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)

    def commit(self, message, files=None):
        self.write(files or {})
        git(self.d, "add", "-A")
        git(self.d, "commit", "-q", "--allow-empty", "-m", message)

    def run_check(self, *args, base="main"):
        r = subprocess.run([sys.executable, "-I", SCRIPT, "--repo", self.d, "--base", base, *args],
                           capture_output=True, text=True)
        self.assertNotIn("Traceback", r.stdout + r.stderr)
        return r.returncode, r.stdout + r.stderr


class Record(Base):
    def test_changed_description_without_a_record_fails_and_names_the_fix(self):
        self.commit("feat: alpha says more", {"core/quality/alpha/SKILL.md": SKILL.format(
            name="alpha", desc="Does alpha and beta. Use when alpha.", body="Text.")})
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL record", out)
        self.assertIn("alpha", out)
        self.assertIn("evals/RESULTS.md", out)
        self.assertIn("tools/trigger-eval.py", out)

    def test_new_or_removed_skill_changes_the_routing_too(self):
        self.commit("feat: beta", {"core/quality/beta/SKILL.md": SKILL.format(name="beta", desc="Does beta. Use when beta.", body="B.")})
        code, out = self.run_check()
        self.assertEqual((code, "beta" in out), (1, True), out)
        git(self.d, "checkout", "-q", "-B", "drop", "main")
        git(self.d, "rm", "-q", "core/quality/alpha/SKILL.md")
        self.commit("feat: drop alpha")
        code, out = self.run_check()
        self.assertEqual((code, "alpha" in out), (1, True), out)

    def test_changed_description_with_the_record_passes(self):
        text = SKILL.format(name="alpha", desc="Does alpha and beta. Use when alpha.", body="Text.")
        for record in ("evals/RESULTS.md", "evals/trigger-record-2026-12-21.json"):
            git(self.d, "checkout", "-q", "-B", "rec", "main")
            self.commit("feat: alpha says more", {"core/quality/alpha/SKILL.md": text, record: "measured\n"})
            code, out = self.run_check()
            self.assertEqual(code, 0, (record, out))

    def test_another_changed_file_is_not_the_record(self):
        self.commit("feat: alpha says more", {
            "core/quality/alpha/SKILL.md": SKILL.format(name="alpha", desc="Does alpha and beta. Use when alpha.", body="Text."),
            "evals/alpha/cases.md": "# Cases\n", "CHANGELOG.md": "# Changelog\n"})
        code, out = self.run_check()
        self.assertEqual((code, "FAIL record" in out), (1, True), out)

    def test_a_new_skill_not_added_to_git_yet_is_seen(self):
        self.write({"core/quality/beta/SKILL.md": SKILL.format(name="beta", desc="Does beta. Use when beta.", body="B.")})
        code, out = self.run_check()
        self.assertEqual((code, "description of beta" in out), (1, True), out)

    def test_body_change_or_reflow_of_the_same_description_needs_no_record(self):
        self.commit("docs: reflow", {"core/quality/alpha/SKILL.md": SKILL.format(
            name="alpha", desc="Does alpha.\n  Use when alpha.", body="Another text.")})
        code, out = self.run_check()
        self.assertEqual(code, 0, out)

    def test_an_uncommitted_change_is_seen_before_the_commit(self):
        self.write({"core/quality/alpha/SKILL.md": SKILL.format(name="alpha", desc="New words. Use when new.", body="Text.")})
        code, out = self.run_check()
        self.assertEqual((code, "FAIL record" in out), (1, True), out)


class Subject(Base):
    def test_subjects(self):
        good = ["feat: add x", "fix(core): y", "refactor(api)!: drop z", "docs(evals): t", "chore: c", "ci: pin", "test: more",
                "build(deps): bump", "perf: faster", "style: format", "revert: feat x", 'Revert "feat: add x"',
                "Merge branch 'main' into work", "Merge remote-tracking branch 'origin/main' into work",
                "Merge 1a2b3c4d into 5e6f7a8b", "fixup! feat: add x"]
        bad = ["Update the readme", "feature: x", "merge: branch a (docs)", "wip", "Fix: capital type", "feat add x", "feat:no space",
               "feat(): empty scope", "feat: "]
        for subject, want in [(s, 0) for s in good] + [(s, 1) for s in bad]:
            with self.subTest(subject=subject):
                git(self.d, "checkout", "-q", "-B", "work", "main")
                git(self.d, "commit", "-q", "--allow-empty", "--cleanup=verbatim", "-m", subject)
                code, out = self.run_check()
                self.assertEqual(code, want, (subject, out))
                self.assertEqual("FAIL subject" in out, bool(want), out)

    def test_the_failing_commit_and_the_types_are_named(self):
        self.commit("feat: one")
        self.commit("Update two")
        sha = git(self.d, "rev-parse", "--short=7", "HEAD")
        code, out = self.run_check()
        self.assertIn(sha, out)
        self.assertIn("Update two", out)
        self.assertIn("feat, fix", out)
        self.assertNotIn("feat: one", out)


class Marks(Base):
    # the trailer of the two commits of PR 7 (17/12), with another id
    TRAILER = "Claude-Session: https://claude.ai/code/session_0000000000"

    def test_a_session_trailer_fails_and_names_the_commit(self):
        self.commit("feat(core): cover the legacy\n\n" + self.TRAILER)
        sha = git(self.d, "rev-parse", "--short=7", "HEAD")
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL marks", out)
        self.assertIn(sha, out)

    def test_a_human_co_author_and_a_product_name_pass(self):
        self.commit("feat: add the Copilot adapter\n\nCo-authored-by: Ana Dev <ana@example.com>")
        code, out = self.run_check()
        self.assertEqual(code, 0, out)

    def test_the_subject_is_never_read_as_a_trailer(self):
        # ai_marks.sh, note on --commits: "agent-session: fix reconnect" is a subject, not a session trailer
        self.commit("agent-session: fix reconnect")
        code, out = self.run_check("--only", "marks")
        self.assertEqual(code, 0, out)

    def test_every_commit_of_the_range_is_read_not_only_the_last(self):
        self.commit("feat: one\n\n" + self.TRAILER)
        self.commit("feat: two")
        code, out = self.run_check()
        self.assertEqual((code, "FAIL marks" in out), (1, True), out)


class StartLink(Base):
    def test_a_trigger_without_a_counterpart_in_start_fails(self):
        # the real state of PR 3: trigger 11 in fast-lane, no public route, webhook, job or integration in START.md
        self.commit("docs: start as of PR 3", {"START.md": START.format(slow=START_PR3)})
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL start-link", out)
        self.assertIn("trigger 11 of", out)
        self.assertEqual(out.count("FAIL start-link"), 1, out)

    def test_the_state_that_fixed_it_passes(self):
        self.commit("docs: start as of PR 4", {"START.md": START.format(slow=START_PR4)})
        self.assertEqual(self.run_check()[0], 0)

    def test_a_new_trigger_needs_start_in_the_same_change(self):
        rows = ROWS + ["| 15 | Feature flag already on in production | a flag default |"]
        lane = {"core/workflow/fast-lane/SKILL.md": LANE.format(rows="\n".join(rows))}
        self.commit("feat(fast-lane): trigger 15", lane)
        code, out = self.run_check()
        self.assertEqual((code, "trigger 15" in out), (1, True), out)
        self.commit("docs: start follows", {"START.md": START.format(slow=START_PR4 + ", a feature flag already on")})
        code, out = self.run_check()
        self.assertEqual(code, 0, out)

    def test_a_word_shared_by_two_triggers_proves_neither(self):
        # "external" is in triggers 2 and 11: the PR 3 row holds it, and trigger 11 is still missing
        self.assertIn("external", START_PR3)
        self.commit("docs: start as of PR 3", {"START.md": START.format(slow=START_PR3)})
        self.assertIn("trigger 11", self.run_check()[1])

    def test_start_that_drops_a_trigger_fails_even_with_the_table_untouched(self):
        # "task" stays in the owner cell (`deliver-task`, `task-intake`) and proves nothing: only the request is read
        for gone, number in (("auth, ", "trigger 4"), ("Vulnerability fix, ", "trigger 1"), (", task back from QA", "trigger 12")):
            with self.subTest(gone=gone):
                git(self.d, "checkout", "-q", "-B", "work", "main")
                self.commit("docs: shorter row", {"START.md": START.format(slow=START_PR4.replace(gone, ""))})
                code, out = self.run_check()
                self.assertEqual((code, number + " of" in out), (1, True), out)

    def test_a_row_of_another_lane_does_not_count(self):
        # "public" is in the `either` row of the fixture; only slow rows are read
        self.commit("docs: start as of PR 3", {"START.md": START.format(slow=START_PR3)})
        self.assertEqual(self.run_check()[0], 1)

    def test_a_table_it_cannot_find_is_a_failure_not_a_pass(self):
        self.commit("docs: no table", {"core/workflow/fast-lane/SKILL.md": "---\nname: fast-lane\ndescription: Small work. Use when "
                                                                        "the change is small.\n---\n\n# fast-lane\n"})
        code, out = self.run_check()
        self.assertEqual((code, "FAIL start-link" in out), (1, True), out)
        git(self.d, "checkout", "-q", "-B", "other", "main")
        self.commit("docs: no slow row", {"START.md": "# START\n"})
        code, out = self.run_check()
        self.assertEqual((code, "FAIL start-link" in out), (1, True), out)


class Range(Base):
    def test_on_the_base_itself_the_last_commit_is_checked(self):
        # a push to main: no commit of its own against main
        git(self.d, "checkout", "-q", "main")
        self.commit("Squashed by hand")
        code, out = self.run_check()
        self.assertEqual((code, "Squashed by hand" in out), (1, True), out)

    def test_a_dirty_tree_on_the_base_does_not_blame_the_last_commit(self):
        git(self.d, "checkout", "-q", "main")
        self.commit("Squashed by hand")
        self.write({"notes.txt": "x\n"})
        code, out = self.run_check()
        self.assertEqual(code, 0, out)

    def test_head_reads_a_commit_not_the_working_tree(self):
        self.commit("feat: clean")
        good = git(self.d, "rev-parse", "HEAD")
        self.commit("Update later")
        self.assertEqual(self.run_check("--head", good)[0], 0)
        self.assertEqual(self.run_check()[0], 1)

    def test_head_does_not_read_uncommitted_files(self):
        self.commit("feat: clean")
        self.write({"core/quality/alpha/SKILL.md": SKILL.format(name="alpha", desc="New words. Use when new.", body="Text.")})
        self.assertEqual(self.run_check("--head", "HEAD")[0], 0)
        self.assertEqual(self.run_check()[0], 1)

    def test_only_runs_the_named_rules(self):
        self.commit("Update two")
        self.assertEqual(self.run_check("--only", "marks,start-link")[0], 0)
        self.assertEqual(self.run_check("--only", "subject")[0], 1)

    def test_a_shallow_clone_is_not_read_as_a_clean_change(self):
        # the CI checkout of depth 1 has no base to compare: exit 2 with the way out, never exit 0
        self.commit("Update two")
        self.commit("feat: three")
        with tempfile.TemporaryDirectory() as shallow:
            git(self.d, "clone", "-q", "--depth", "1", "--no-single-branch", "file://" + self.d, shallow)
            r = subprocess.run([sys.executable, "-I", SCRIPT, "--repo", shallow], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("fetch-depth: 0", r.stderr)

    def test_usage_errors_exit_2_with_a_message(self):
        for args, base in (((), "no-such-ref"), (("--only", "nope"), "main"), (("--head", "no-such-ref"), "main")):
            code, out = self.run_check(*args, base=base)
            self.assertEqual(code, 2, (args, base, out))
            self.assertTrue(out.strip())
        with tempfile.TemporaryDirectory() as empty:
            r = subprocess.run([sys.executable, "-I", SCRIPT, "--repo", empty], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
