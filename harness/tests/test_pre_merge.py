"""Tests of tools/pre-merge-adherence.sh: the check a Codex plan runs before every merge (Codex has no
Claude Code hooks).

Source (request of the owner, 21/12): the same merge rule as guard.py (an approved GitHub review or an
APROVADO comment from another transcript) plus the adherence claim: the PR body names its lane
("Lane: slow, risk R3") and a "Skills used:" line that covers the author chain of that lane
(evals/REAL-WORK-BENCHMARK.md; review slots belong to the reviewer). Exit 0 pass, 1 refused, 2 usage.

Run: python3 -I harness/tests/test_pre_merge.py
"""
import json
import os
import stat
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "tools", "pre-merge-adherence.sh")
FAKE_GH = "#!/bin/sh\ncat \"$FAKE_GH_OUT\"\n"
FULL = ("Lane: slow, risk R3\n\nSkills used: deliver-task, task-intake, impact-map, spec-bdd, test-strategy, "
        "tdd, implement, finish-line, ship")


class PreMerge(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="pre-merge-")
        self.gh = os.path.join(self.dir, "gh")
        with open(self.gh, "w") as f:
            f.write(FAKE_GH)
        os.chmod(self.gh, stat.S_IRWXU)
        self.out = os.path.join(self.dir, "pr.json")

    def run_it(self, body, approved=True, *args):
        with open(self.out, "w") as f:
            json.dump({"number": 12, "headRefName": "feat/x", "body": body, "comments": [],
                       "reviews": [{"state": "APPROVED", "body": ""}] if approved else []}, f)
        env = {"PATH": os.environ.get("PATH", ""), "SKILLS_GH": self.gh, "FAKE_GH_OUT": self.out,
               "SKILLS_TRANSCRIPTS_DIR": os.path.join(self.dir, "none")}
        return subprocess.run(["bash", SCRIPT, *(args or ("12",))], capture_output=True, text=True, env=env)

    def test_pre_merge(self):
        r = self.run_it(FULL)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("pre-merge: ok", r.stdout)

    def test_no_review_is_refused(self):
        r = self.run_it(FULL, approved=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("independent review", r.stdout)

    def test_claim_must_cover_the_author_chain(self):
        r = self.run_it(FULL.replace("tdd, ", ""))
        self.assertEqual(r.returncode, 1)
        self.assertIn("tdd", r.stdout)
        r = self.run_it("Skills used: deliver-task")          # no Lane line
        self.assertEqual(r.returncode, 1)
        self.assertIn("Lane", r.stdout)
        r = self.run_it("Lane: slow, risk R3")                # no Skills used line
        self.assertEqual(r.returncode, 1)
        self.assertIn("Skills used", r.stdout)

    def test_usage(self):
        r = self.run_it(FULL, True, "--bogus")
        self.assertEqual(r.returncode, 2)
        r = subprocess.run(["bash", SCRIPT], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
