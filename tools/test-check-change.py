#!/usr/bin/env python3
"""Tests of tools/check-change.py on throwaway repositories (no network, no model call).

Each expected value comes from the rule in words, never from the script:
  record      AGENTS.md "Before delivering a change": a changed description publishes its trigger eval result
  subject     CONTRIBUTING.md item 4: Conventional Commits, as ship_check.sh reads them: the two tools give one answer
  marks       CONTRIBUTING.md item 4: no AI marks
  start-link  AGENTS.md "Rules": a change to a trigger list of `fast-lane` Step 2 updates START.md

Run: python3 -I tools/test-check-change.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(HERE, "check-change.py")
SHIP_CHECK = os.path.join(ROOT, "core", "workflow", "ship", "scripts", "ship_check.sh")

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
# The slow-lane row of START.md, each phrase followed by the number of its trigger. Trigger 11 was missing for five
# days (277ab45 to 5d0d979): the cut below is that mistake.
SLOW = ("Vulnerability fix [1], external API version change (v1 to v2) [2], auth [4], public route (also one copied from a "
        "public neighbor), webhook, job or external integration [11], task back from QA [12]")
WITHOUT_11 = SLOW.replace("public route (also one copied from a public neighbor), webhook, job or external integration [11], ", "")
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
            "START.md": START.format(slow=SLOW),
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
    GOOD = ["feat: add x", "fix(core): y", "refactor(api)!: drop z", "docs(evals): t", "chore: c", "ci: pin", "test: more",
            "build(deps): bump", "perf: faster", "style: format", "revert: feat x", 'Revert "feat: add x"', "merge: branch a (docs)",
            "feature: x", "agent-session: fix reconnect", "Merge branch 'main' into work", "fixup! feat: add x",
            "Merge remote-tracking branch 'origin/main' into work"]
    BAD = ["Update the readme", "wip", "Fix: capital type", "feat add x", "feat:no space", "feat(): empty scope", "docs: a period.",
           "Merge 1a2b3c4d into 5e6f7a8b", "Merge the docs"]

    def test_ship_check_and_ci_give_the_same_answer(self):
        # one definition for both: an author who passes the check before the pull request is not red in CI
        for subject in self.GOOD + self.BAD:
            git(self.d, "commit", "-q", "--allow-empty", "--cleanup=verbatim", "-m", subject)
        code, out = self.run_check("--only", "subject")
        ci = {s for s in self.GOOD + self.BAD if f'"{s}"' in out}
        r = subprocess.run(["bash", SHIP_CHECK, "pre", self.d, "main"], capture_output=True, text=True)
        refused = [l for l in r.stdout.splitlines() if "commit subject" in l]
        before = {s for s in self.GOOD + self.BAD if any(l.endswith(": " + s) for l in refused)}
        self.assertEqual(before, set(self.BAD), r.stdout + r.stderr)
        self.assertEqual((code, ci), (1, set(self.BAD)), out)

    def test_the_failing_commit_is_named_and_the_good_one_is_not(self):
        self.commit("feat: one")
        self.commit("Update two")
        sha = git(self.d, "rev-parse", "--short=7", "HEAD")
        code, out = self.run_check()
        self.assertIn(sha, out)
        self.assertIn("Update two", out)
        self.assertIn("type(scope)", out)
        self.assertNotIn("feat: one", out)

    def test_the_merge_that_ci_makes_for_the_run_is_not_a_commit_of_the_branch(self):
        self.commit("feat: one")
        title = f"Merge {'a' * 40} into {'b' * 40}"
        self.commit(title)
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.commit("feat: two")  # in the middle of the branch it is a title like any other
        code, out = self.run_check()
        self.assertEqual((code, title[:60] in out), (1, True), out)

    def test_a_ship_check_without_the_line_is_an_error_not_a_pass(self):
        with tempfile.TemporaryDirectory() as root:
            for folder in ("tools", "core/workflow/ship/scripts"):
                os.makedirs(os.path.join(root, folder))
            shutil.copy(SCRIPT, os.path.join(root, "tools"))
            with open(os.path.join(root, "core/workflow/ship/scripts/ship_check.sh"), "w", encoding="utf-8") as f:
                f.write("pattern moved\n")
            r = subprocess.run([sys.executable, "-I", os.path.join(root, "tools/check-change.py"), "--repo", self.d, "--base", "main",
                                "--only", "subject"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertNotIn("Traceback", r.stderr)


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
    def test_the_mistake_of_five_days_fails(self):
        self.assertIn("auth [4], task back", WITHOUT_11)
        self.commit("docs: start without trigger 11", {"START.md": START.format(slow=WITHOUT_11)})
        code, out = self.run_check()
        self.assertEqual((code, out.count("FAIL start-link"), "trigger 11 of" in out), (1, 1, True), out)

    def test_each_trigger_of_the_real_files(self):
        # the files of this repository, not a copy of an old state: dropping any phrase from START.md is red
        real = {}
        for rel in ("START.md", "core/workflow/fast-lane/SKILL.md"):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                real[rel] = f.read()
        table = real["core/workflow/fast-lane/SKILL.md"].split("| # | Trigger |")[1].split("\n\n")[0]
        numbers = [line.split("|")[1].strip() for line in table.splitlines()[2:]]
        self.assertEqual(numbers, [str(n) for n in range(1, len(numbers) + 1)])
        self.assertGreaterEqual(len(numbers), 14)
        self.commit("docs: the real files", real)
        only = ("--only", "start-link")
        self.assertEqual(self.run_check(*only)[0], 0, self.run_check(*only)[1])
        for n in numbers:
            end = real["START.md"].index(f"[{n}]")
            start = max(real["START.md"].rfind("] ", 0, end), real["START.md"].rfind("], ", 0, end), real["START.md"].rfind("\n| ", 0, end))
            start = real["START.md"].index(" ", start) + 1
            phrase = real["START.md"][start:end]
            self.assertTrue(re.search("[a-z]{2}", phrase), (n, phrase))
            for gone in (phrase + f"[{n}]", phrase):  # with its number, and leaving the number behind
                with self.subTest(trigger=n, gone=gone):
                    self.write({"START.md": real["START.md"][:start] + real["START.md"][start:].replace(gone, "", 1)})
                    code, out = self.run_check(*only)
                    self.assertEqual((code, f"trigger {n} of" in out), (1, True), out)

    def test_another_wording_of_the_same_trigger_passes(self):
        for old, new in (("auth [4]", "login and access [4]"), ("task back from QA [12]", "returned by the testers [12]")):
            self.write({"START.md": START.format(slow=SLOW.replace(old, new))})
            code, out = self.run_check()
            self.assertEqual(code, 0, (new, out))

    def test_a_new_trigger_needs_start_in_the_same_change(self):
        rows = ROWS + ["| 15 | Feature flag already on in production | a flag default |"]
        self.commit("feat(fast-lane): trigger 15", {"core/workflow/fast-lane/SKILL.md": LANE.format(rows="\n".join(rows))})
        code, out = self.run_check()
        self.assertEqual((code, "trigger 15" in out), (1, True), out)
        self.commit("docs: start follows", {"START.md": START.format(slow=SLOW + ", a feature flag already on [15]")})
        code, out = self.run_check()
        self.assertEqual(code, 0, out)

    def test_a_number_twice_or_of_no_trigger_fails(self):
        for slow, said in ((SLOW + ", login [4]", "trigger 4 of"), (SLOW + ", a thing [99]", "[99]")):
            self.write({"START.md": START.format(slow=slow)})
            code, out = self.run_check()
            self.assertEqual((code, said in out), (1, True), out)

    def test_a_row_of_another_lane_does_not_count(self):
        text = START.format(slow=WITHOUT_11).replace("public or not |", "public or not [11] |")
        self.assertIn("[11]", text)
        self.write({"START.md": text})
        code, out = self.run_check()
        self.assertEqual((code, "trigger 11 of" in out), (1, True), out)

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

    def test_on_the_base_itself_the_last_commit_is_compared_with_its_parent(self):
        # a push to main of a changed description with no record
        git(self.d, "checkout", "-q", "main")
        self.commit("feat: alpha says more", {"core/quality/alpha/SKILL.md": SKILL.format(
            name="alpha", desc="Does alpha and beta. Use when alpha.", body="Text.")})
        code, out = self.run_check()
        self.assertEqual((code, "FAIL record" in out), (1, True), out)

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
