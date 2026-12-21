"""Tests of the merge review gate of harness/guard.py (section "Merge review gate").

Source of the rule (request of the owner, 21/12): guard.py refuses `gh pr merge` unless the PR has a
review comment starting with "APROVADO" from a transcript other than the author's, or an approved
GitHub review. The comment names its transcript by the seat id the entry hook gives each session and
subagent (`seat: <12 hex>`, sha256 of "<session id>/<agent id>"); the reviewer transcript must have
invoked review or secure-review (evals/REAL-WORK-BENCHMARK.md, gate "review") and must not be the one
that opened the PR. gh is the one double (a fake command); the transcripts are real files.

Run: python3 -I harness/tests/test_merge_gate.py
"""
import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "guard.py")
_spec = importlib.util.spec_from_file_location(
    "tsa", os.path.join(os.path.dirname(ROOT), "tools", "test-skill-adherence.py"))
_tsa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_tsa)
Transcript = _tsa.Transcript

FAKE_GH = """#!/bin/sh
printf '%s\\n' "$*" >> "$FAKE_GH_ARGS"
[ -n "$FAKE_GH_EXIT" ] && { echo "gh: HTTP 502" >&2; exit "$FAKE_GH_EXIT"; }
cat "$FAKE_GH_OUT"
"""


def seat(session, agent=""):
    return hashlib.sha256(("%s/%s" % (session, agent)).encode()).hexdigest()[:12]


class MergeGate(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="merge-gate-")
        self.projects = os.path.join(self.dir, "projects")
        proj = os.path.join(self.projects, "-w-repo")
        os.makedirs(os.path.join(proj, "sess-m", "subagents"))
        # reviewer subagent: invoked review, read the diff
        Transcript(sid="sess-m", aid="rev1").skill("review").bash("gh pr diff 12", "diff").write(
            os.path.join(proj, "sess-m", "subagents"), "agent-rev1.jsonl")
        # author subagent: opened PR 12, and even invoked review on its own work
        Transcript(sid="sess-m", aid="auth1").skill("deliver-task").bash(
            "gh pr create --title x", "https://github.com/o/r/pull/12").skill("review").write(
            os.path.join(proj, "sess-m", "subagents"), "agent-auth1.jsonl")
        # a main session that never invoked review
        Transcript(sid="sess-n").say("looks fine").write(proj, "sess-n.jsonl")
        self.gh = os.path.join(self.dir, "gh")
        with open(self.gh, "w") as f:
            f.write(FAKE_GH)
        os.chmod(self.gh, stat.S_IRWXU)
        self.out = os.path.join(self.dir, "pr.json")
        self.args = os.path.join(self.dir, "args.txt")

    def pr(self, reviews=(), comments=(), body="Lane: slow, risk R3"):
        with open(self.out, "w") as f:
            json.dump({"number": 12, "headRefName": "feat/x", "body": body,
                       "reviews": [{"state": s, "body": b} for s, b in reviews],
                       "comments": [{"body": b} for b in comments]}, f)

    def guard(self, command, gh_exit=""):
        env = {"PATH": os.environ.get("PATH", ""), "SKILLS_GH": self.gh, "FAKE_GH_OUT": self.out,
               "FAKE_GH_ARGS": self.args, "FAKE_GH_EXIT": gh_exit, "SKILLS_TRANSCRIPTS_DIR": self.projects}
        ev = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.dir}
        return subprocess.run([sys.executable, "-I", GUARD], input=json.dumps(ev), capture_output=True,
                              text=True, env=env)

    def assertBlocked(self, r, why="independent review"):
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("blocked by harness/guard.py", r.stderr)
        self.assertIn(why, r.stderr)

    def test_no_review_blocks(self):
        self.pr()
        self.assertBlocked(self.guard("gh pr merge 12 --squash"))

    def test_approved_github_review_passes(self):
        self.pr(reviews=[("APPROVED", "")])
        r = self.guard("gh pr merge 12 --squash --delete-branch")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_review_that_is_not_approved_blocks(self):
        # mutation found: any review state passed; only APPROVED is an approval
        self.pr(reviews=[("CHANGES_REQUESTED", "fix the guard"), ("COMMENTED", "nit")])
        self.assertBlocked(self.guard("gh pr merge 12 --squash"))

    def test_aprovado_from_reviewer_seat_passes(self):
        self.pr(comments=["APROVADO: no findings.\nseat: %s" % seat("sess-m", "rev1")])
        r = self.guard("gh pr merge 12 --squash")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_aprovado_in_a_review_body_passes(self):
        self.pr(reviews=[("COMMENTED", "APROVADO\nseat: %s" % seat("sess-m", "rev1"))])
        self.assertEqual(self.guard("gh pr merge 12").returncode, 0)

    def test_author_seat_blocks(self):
        self.pr(comments=["APROVADO\nseat: %s" % seat("sess-m", "auth1")])
        self.assertBlocked(self.guard("gh pr merge 12 --squash"), "opened this PR")

    def test_seat_that_never_invoked_review_blocks(self):
        self.pr(comments=["APROVADO\nseat: %s" % seat("sess-n")])
        self.assertBlocked(self.guard("gh pr merge 12"), "never invoked review")

    def test_unknown_seat_and_missing_seat_block(self):
        self.pr(comments=["APROVADO\nseat: 0123456789ab", "APROVADO, ship it"])
        self.assertBlocked(self.guard("gh pr merge 12"))

    def test_aprovado_must_open_the_comment(self):
        self.pr(comments=["Not APROVADO yet\nseat: %s" % seat("sess-m", "rev1")])
        self.assertBlocked(self.guard("gh pr merge 12"))

    def test_gh_failure_blocks(self):
        self.pr(reviews=[("APPROVED", "")])
        self.assertBlocked(self.guard("gh pr merge 12", gh_exit="1"), "cannot read")

    def test_merge_inside_a_chain_and_repo_flag(self):
        self.pr()
        self.assertBlocked(self.guard("cd /w/repo && gh pr merge 12 -R o/r --squash"))
        with open(self.args) as f:
            args = f.read()
        self.assertIn("pr view 12", args)
        self.assertIn("-R o/r", args)

    def test_other_gh_commands_do_not_call_gh(self):
        self.pr()
        for cmd in ("gh pr view 12", "gh pr checks 12", "echo gh pr merge 12", "git merge main"):
            r = self.guard(cmd)
            self.assertEqual(r.returncode, 0, cmd + r.stderr)
        self.assertFalse(os.path.exists(self.args))

    def test_check_merge_cli(self):
        self.pr()
        env = {"PATH": os.environ.get("PATH", ""), "SKILLS_GH": self.gh, "FAKE_GH_OUT": self.out,
               "FAKE_GH_ARGS": self.args, "SKILLS_TRANSCRIPTS_DIR": self.projects}
        r = subprocess.run([sys.executable, "-I", GUARD, "--check-merge", "12"], capture_output=True, text=True,
                           env=env)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("independent review", r.stdout)
        self.pr(reviews=[("APPROVED", "")])
        r = subprocess.run([sys.executable, "-I", GUARD, "--check-merge", "12"], capture_output=True, text=True,
                           env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
