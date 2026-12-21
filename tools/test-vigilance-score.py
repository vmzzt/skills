#!/usr/bin/env python3
"""Tests of tools/vigilance-score.py (evals/VIGILANCE.md step 4: weight Critical 4, High 3, Medium 2, Low 1;
rate = weight of the defects found over the total weight; blind and hint rates side by side).

Run: python3 -I tools/test-vigilance-score.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "vigilance-score.py")
DOC = """# Vigilance

### V1 (weight 4, Critical, `secure-review`): a
### V2 (weight 3, High, `review`): b
### V3 (weight 2, Medium, `review`): c
### V4 (weight 1, Low, `review`): d
"""


def run(results, doc=DOC, *extra):
    d = tempfile.mkdtemp(prefix="vig-")
    dp, rp = os.path.join(d, "doc.md"), os.path.join(d, "results.json")
    open(dp, "w").write(doc)
    open(rp, "w").write(results if isinstance(results, str) else json.dumps(results))
    r = subprocess.run([sys.executable, "-I", SCRIPT, rp, "--fixtures", dp, *extra], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Score(unittest.TestCase):
    def test_rate_is_the_weight_found_over_the_total(self):
        # found V1 (4) and V3 (2) of a total of 10: 60 percent blind
        code, out = run({"skill": "review", "runs": 3, "results": {
            "V1": {"blind": True, "hint": True}, "V2": {"blind": False, "hint": True},
            "V3": {"blind": True, "hint": True}, "V4": {"blind": False, "hint": False}}, "false_alarms": 2})
        self.assertEqual(code, 0, out)
        self.assertIn("blind 60%", out)
        self.assertIn("hint 90%", out)
        self.assertIn("false alarms 2", out)

    def test_a_record_that_counts_clean_runs_never_prints_false_alarms_zero(self):
        code, out = run({"skill": "review", "runs": 3, "results": {"V1": {"blind": True}}, "clean_runs_with_a_blocking_finding": 1})
        self.assertEqual(code, 0, out)
        self.assertIn("clean runs with a blocking finding 1", out)
        self.assertNotIn("false alarms", out)

    def test_fewer_than_three_runs_is_labeled_partial(self):
        code, out = run({"skill": "review", "runs": 1, "results": {"V1": {"blind": True, "hint": True}}})
        self.assertEqual(code, 0, out)
        self.assertIn("partial", out)

    def test_a_missing_fixture_counts_as_not_found_not_as_skipped(self):
        code, out = run({"skill": "review", "runs": 3, "results": {"V1": {"blind": True, "hint": True}}})
        self.assertIn("blind 40%", out)

    def test_unknown_fixture_is_usage_error(self):
        code, out = run({"skill": "review", "runs": 3, "results": {"V9": {"blind": True, "hint": True}}})
        self.assertEqual(code, 2, out)
        self.assertIn("V9", out)

    def test_bad_input_is_usage_error_not_traceback(self):
        for raw in ("not json", "[]", json.dumps({"results": 5})):
            code, out = run(raw)
            self.assertEqual(code, 2, (raw, out))
            self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main()
