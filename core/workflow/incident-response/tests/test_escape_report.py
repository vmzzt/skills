"""Tests of scripts/escape_report.py: escape rate per risk level and review type.

Expected values come from the rule of the skill (incident-response Step 7: every production bug traced
to its PR, rate = escapes / merged PRs of the cell, a cell above the threshold keeps human review, a
cell with too few PRs is not decided, an escape outside the log is listed, never dropped), computed by
hand here, never from the script's output.

Run: python3 -I core/workflow/incident-response/tests/test_escape_report.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "escape_report.py")


def merged(pr, level, review, date="2026-11-10", sha=None):
    return {"date": date, "ticket": f"TRK-{pr}", "pr": f"https://git.example.com/a/b/pull/{pr}",
            "merge_sha": sha or f"sha{pr}", "level_final": level, "review": {"type": review}, "result": "merged"}


def esc(bug, pr=None, sha=None, date="2026-12-01", traced="bisect", evidence="first bad commit"):
    return {"date": date, "bug": bug, "pr": f"https://git.example.com/a/b/pull/{pr}" if pr else None,
            "origin_sha": sha, "traced_by": traced, "evidence": evidence}


class EscapeReport(unittest.TestCase):
    def run_report(self, log, escapes, *extra):
        with tempfile.TemporaryDirectory() as t:
            lp, ep = os.path.join(t, "log.jsonl"), os.path.join(t, "esc.jsonl")
            for path, rows in ((lp, log), (ep, escapes)):
                with open(path, "w", encoding="utf-8") as f:
                    f.writelines(json.dumps(r) + "\n" for r in rows)
            r = subprocess.run([sys.executable, "-I", SCRIPT, "--escapes", ep, "--log", lp, *extra],
                               capture_output=True, text=True)
            return r.returncode, r.stdout + r.stderr

    def test_rate_per_cell_and_decision(self):
        # R2 agent: 20 PRs, 2 escapes = 10.0% > 5% -> human review mandatory
        # R2 both: 10 PRs, 0 escapes -> within threshold; R1 agent: 3 PRs -> too few to decide
        log = [merged(i, "R2", "agent") for i in range(1, 21)]
        log += [merged(i, "R2", "both") for i in range(21, 31)]
        log += [merged(i, "R1", "agent") for i in range(31, 34)]
        code, out = self.run_report(log, [esc("bug-a", pr=3), esc("bug-b", sha="sha7", traced="blame")])
        self.assertEqual(code, 0, out)
        self.assertIn("| R2 | agent | 20 | 2 | 10.0% | human review mandatory at this level |", out)
        self.assertIn("| R2 | both | 10 | 0 | 0.0% | within threshold |", out)
        self.assertIn("| R1 | agent | 3 | 0 | 0.0% | too few PRs to decide |", out)

    def test_escape_outside_the_log_is_listed_not_dropped(self):
        code, out = self.run_report([merged(1, "R1", "agent")], [esc("bug-x", pr=99), esc("bug-y", traced="unknown", evidence="")])
        self.assertEqual(code, 0, out)
        self.assertIn("not in the wave log (level and review unknown): 1", out)
        self.assertIn("bug-x -> https://git.example.com/a/b/pull/99", out)
        self.assertIn("origin unknown: 1", out)

    def test_traced_without_evidence_fails(self):
        code, out = self.run_report([merged(1, "R1", "agent")], [esc("bug-a", pr=1, evidence="")])
        self.assertEqual(code, 1, out)
        self.assertIn("needs the evidence line", out)

    def test_pr_merged_after_the_bug_is_refused(self):
        code, out = self.run_report([merged(1, "R1", "agent", date="2026-12-05")], [esc("bug-a", pr=1, date="2026-12-01")])
        self.assertEqual(code, 1, out)
        self.assertIn("after the bug was seen", out)

    def test_window_counts_only_merges_inside_it(self):
        log = [merged(1, "R0", "agent", date="2026-10-01"), merged(2, "R0", "agent", date="2026-11-15")]
        code, out = self.run_report(log, [], "--since", "2026-11-01", "--min-prs", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("| R0 | agent | 1 | 0 | 0.0% |", out)

    def test_usage_errors(self):
        code, out = self.run_report([], [], "--since", "01/11/2026")
        self.assertEqual(code, 2, out)
        r = subprocess.run([sys.executable, "-I", SCRIPT, "--escapes", "/nonexistent", "--log", "/nonexistent"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
