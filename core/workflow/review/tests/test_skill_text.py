#!/usr/bin/env python3
"""The rules of review that no script can see are in the text the reviewer reads, at their step.

Run: python3 -I core/workflow/review/tests/test_skill_text.py
"""
import os
import re
import unittest

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def step(title):
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as f:
        text = f.read()
    return " ".join(re.search(rf"(?ms)^## {re.escape(title)}.*?$(.*?)(?=^## )", text).group(1).split())


class Text(unittest.TestCase):
    def test_step_0_runs_the_function_delta(self):
        gate = re.search(r"8\. Mechanical gate.*?(?= 9\. )", step("Step 0.")).group(0)
        self.assertIn('"$SKILLS_DIR/quality-gate/scripts/function_delta.py" --repo <worktree> --base <base-ref>', gate)
        self.assertRegex(gate, r"worse above the limit \(exit 1\) is an Important finding")
        self.assertIn("Someone else's PR: always `--compiler <folder installed from the base>`", gate)

    def test_the_patch_of_a_reviewer_brings_its_test_output(self):
        self.assertRegex(step("Step 1."), r"patch a reviewer writes comes with the test command of that folder and its last line, or `tests: not run`")

    def test_the_critical_rule_is_the_same_in_the_three_places(self):
        here = [os.path.join(SKILL, *p) for p in (("SKILL.md",), ("references", "dimensions.md"), ("scripts", "review_record.py"))]
        for path, needle in zip(here, ("holds the merge for a confirmed Critical", "holds the merge only for a Critical confirmed with its scenario",
                                       '"critical": "a Critical confirmed with its scenario')):
            with self.subTest(path=os.path.basename(path)), open(path, encoding="utf-8") as f:
                self.assertIn(needle, " ".join(f.read().split()))

    def test_round_two_has_named_reasons_a_time_box_and_no_third_round(self):
        text = step("Step 3.")
        for needle in ("breaks what worked", "loses or exposes data", "confirmed Critical", "a fix that does not fix", "follow-up with an owner",
                       "`limits.review_round_min` (default 30 min)", "who asked for a fix confirms it went in", "No third round"):
            self.assertIn(needle, text)

    def test_the_place_of_the_record_when_git_is_not_to_be_touched(self):
        self.assertIn("when the `.git` is not to be touched, give the packet `records.reviews` of the profile or the folder of the task", step("Step 3."))


if __name__ == "__main__":
    unittest.main(verbosity=1)
