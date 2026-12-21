"""Tests of harness/merge_gate.py: a raw merge command is refused and points to tools/merge-pr.py.

Sources: the owner's conductor (21/12) and the forms review 1 of PR 111 found in real use: `gh pr -R o/r
merge`, `gh api .../merge`, `bash -c`; a text or a heredoc that cites the command passes.

Run: python3 -I harness/tests/test_merge_gate.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import merge_gate  # noqa: E402

RAW = ["gh pr merge 12 --squash", "gh pr merge", "cd /w && gh pr merge 12", "gh pr merge 12 -R o/r --auto",
       "gh pr -R o/r merge 12", "gh pr --repo=o/r merge 12", "GH_TOKEN=x gh pr merge 12", "bash -c 'gh pr merge 12'",
       "npm test; gh pr merge 12", "for n in 1 2; do gh pr merge $n; done", "echo ok | xargs gh pr merge",
       "gh api -X PUT repos/o/r/pulls/12/merge", "gh api repos/o/r/pulls/12/merge --method PUT -f sha=abc",
       "gh api --method=PUT /repos/o/r/pulls/$N/merge", "gh api -XPUT repos/{owner}/{repo}/pulls/12/merge",
       "gh api repos/o/r/pulls/12/merge -f merge_method=squash", "bash <<'EOF'\ngh pr merge 12\nEOF"]
FINE = ["gh pr merge --help", "gh pr view 12", "gh pr checks 12", "git merge main", "echo gh pr merge 12",
        "gh pr comment 12 --body 'next step; gh pr merge 12'", "gh pr list --search merge",
        "gh pr create --body \"$(cat <<'EOF'\nthen gh pr merge 12\nEOF\n)\"",
        "cat > t.py <<'EOF'\nrun('x')\ngh pr merge 12\nEOF", "grep -n 'gh pr merge' harness/*.py",
        "gh api repos/o/r/pulls/12/merge", "gh api -X GET repos/o/r/pulls/12/merge", "gh api repos/o/r/merges -f base=x",
        "gh api -X POST repos/o/r/issues/12/comments -f body='gh pr merge'", "ls # gh pr merge 12",
        "python3 tools/merge-pr.py --repo o/r --pr 12"]


def event(command):
    return {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Bash", "cwd": "/w",
            "tool_input": {"command": command}}


class MergeGate(unittest.TestCase):
    def test_a_raw_merge_is_refused(self):
        for cmd in RAW:
            out = merge_gate.handle(event(cmd))
            self.assertTrue(out, cmd)
            spec = out["hookSpecificOutput"]
            self.assertEqual((spec["hookEventName"], spec["permissionDecision"]), ("PreToolUse", "deny"))
            self.assertIn("merge-pr.py", spec["permissionDecisionReason"])
            self.assertTrue(os.path.isfile(spec["permissionDecisionReason"].split("python3 ")[1].split()[0]))

    def test_everything_else_passes(self):
        for cmd in FINE:
            self.assertIsNone(merge_gate.handle(event(cmd)), cmd)

    def test_an_ignored_folder_merges_its_own_way(self):
        work = os.path.realpath(tempfile.mkdtemp(prefix="merge-gate-"))
        with open(os.path.join(work, "gate.json"), "w") as f:
            json.dump({"folders": [{"path": work + "/house", "ignore": True}]}, f)
        os.environ["SKILLS_GATE_CONFIG"] = os.path.join(work, "gate.json")
        self.addCleanup(os.environ.pop, "SKILLS_GATE_CONFIG")
        inside = {**event("gh pr merge 12"), "cwd": work + "/house/app"}
        self.assertIsNone(merge_gate.handle(inside))
        self.assertIsNone(merge_gate.handle(event("cd %s/house && gh pr merge 12" % work)))
        self.assertTrue(merge_gate.handle(event("gh pr merge 12")))
        self.assertTrue(merge_gate.handle({**inside, "tool_input": {"command": "gh pr merge 1; cd /w && gh pr merge 2"}}))

    def test_a_worktree_outside_follows_its_repository(self):
        # review 3 of PR 111: a worktree of an ignored repository that lives outside the ignored folder
        work = os.path.realpath(tempfile.mkdtemp(prefix="merge-gate-"))
        with open(os.path.join(work, "gate.json"), "w") as f:
            json.dump({"folders": [{"path": work + "/house", "ignore": True}]}, f)
        os.environ.update({"SKILLS_GATE_CONFIG": os.path.join(work, "gate.json"), "SKILLS_GATE_TEMP": work + "/temp"})
        self.addCleanup(os.environ.pop, "SKILLS_GATE_CONFIG")
        self.addCleanup(os.environ.pop, "SKILLS_GATE_TEMP")
        for owner, refused in (("house", False), ("mine", True)):
            tree = os.path.join(work, "tree-" + owner)
            os.makedirs(tree)
            with open(os.path.join(tree, ".git"), "w") as f:
                f.write("gitdir: %s/%s/app/.git/worktrees/x\n" % (work, owner))
            self.assertEqual(bool(merge_gate.handle({**event("gh pr merge 12"), "cwd": tree})), refused, owner)

    def test_as_a_command(self):
        def run(raw, **env):
            return subprocess.run([sys.executable, "-I", merge_gate.__file__], input=raw, capture_output=True,
                                  text=True, env={"PATH": os.environ.get("PATH", ""), **env})
        r = run(json.dumps(event(RAW[0])))
        self.assertEqual((r.returncode, json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"]), (0, "deny"))
        self.assertEqual(run(json.dumps(event(RAW[0])), SKILLS_GATE="off").stdout, "")
        for raw in ("", "x", "[]", '{"tool_name": "Bash"}'):
            r = run(raw)
            self.assertEqual(r.returncode, 0)
            self.assertNotIn("permissionDecision", r.stdout)
            self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
