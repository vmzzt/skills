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
        # Wilson 95% by hand: 8 of 40 -> 10.5% to 34.8% (lower bound above 5%: recommend);
        # 0 of 100 -> 0.0% to 3.7% (upper bound under 5%: holds); 1 of 10 is not conclusive (next test)
        log = [merged(i, "R2", "agent") for i in range(1, 41)]
        log += [merged(i, "R1", "agent") for i in range(41, 141)]
        log += [merged(i, "R2", "both") for i in range(141, 151)]
        log += [merged(i, "R0", "agent") for i in range(151, 154)]
        escapes = [esc(f"bug-{i}", pr=i) for i in range(1, 8)] + [esc("bug-sha", sha="sha8", traced="blame")]
        escapes.append(esc("bug-both", pr=141))
        code, out = self.run_report(log, escapes)
        self.assertEqual(code, 0, out)
        self.assertIn("| R2 | agent | 40 | 8 | 20.0% | 10.5% to 34.8% | recommend to the owner: human review at this level |", out)
        self.assertIn("| R1 | agent | 100 | 0 | 0.0% | 0.0% to 3.7% | agent review holds; keep measuring |", out)
        self.assertIn("| R2 | both | 10 | 1 | 10.0% |", out)
        self.assertIn("| R0 | agent | 3 | 0 | 0.0% | 0.0% to 56.2% | too few PRs to decide |", out)

    def test_one_escape_among_ten_is_not_evidence(self):
        code, out = self.run_report([merged(i, "R2", "agent") for i in range(1, 11)], [esc("bug-a", pr=1)])
        self.assertEqual(code, 0, out)
        self.assertNotIn("recommend to the owner:", out.split("|---|")[-1])
        self.assertIn("not conclusive; keep measuring", out)

    def test_reopened_line_counts_as_merged(self):
        log = [merged(i, "R1", "agent") for i in range(1, 11)]
        log[0]["result"] = "reopened"
        code, out = self.run_report(log, [esc("bug-a", pr=1)], "--min-prs", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("| R1 | agent | 10 | 1 | 10.0% |", out)

    def test_later_reopened_line_keeps_the_first_merge_date(self):
        # merged 2026-12-01, bug seen 2026-12-05, the ticket reopened 2026-12-06: still one escape of that PR
        log = [merged(i, "R1", "agent") for i in range(1, 11)]
        log[0]["date"] = "2026-12-01"
        again = dict(log[0], date="2026-12-06", result="reopened")
        code, out = self.run_report(log + [again], [esc("bug-a", pr=1, date="2026-12-05")], "--min-prs", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("| R1 | agent | 10 | 1 | 10.0% |", out)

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
