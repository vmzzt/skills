"""Tests of scripts/critique.py: a design critique covers every worst-case state at every viewport, and a
correction seen in 3 critiques is written back to the design document.

Expected values come from the rule of the skill (design-first Step 8: worst-case data and all states,
desktop and mobile, a gap is said, never hidden; a recurring correction becomes a rule of the design
document), never from the script's output.

Run: python3 -I core/design/design-first/tests/test_critique.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "critique.py")


def run(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Check(unittest.TestCase):
    def trace(self, t, states=("default", "long-text"), viewports=(1440, 390), skip=None, **over):
        shots = []
        for s in states:
            for v in viewports:
                if (s, v) == skip:
                    continue
                name = f"{s}-{v}.png"
                open(os.path.join(t, name), "wb").close()
                shots.append({"state": s, "viewport": v, "file": name})
        data = {"screen": "orders", "head": "9c1e2f0", "verdict": "FIX", "shots": shots, "findings": []}
        data.update(over)
        p = os.path.join(t, "trace.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return p

    def test_full_coverage_passes(self):
        with tempfile.TemporaryDirectory() as t:
            code, out = run("check", "--head", "9c1e2f0", "--trace", self.trace(t), "--states", "default,long-text")
        self.assertEqual(code, 0, out)

    def test_missing_mobile_state_fails(self):
        with tempfile.TemporaryDirectory() as t:
            code, out = run("check", "--head", "9c1e2f0", "--trace", self.trace(t, skip=("long-text", 390)), "--states", "default,long-text")
        self.assertEqual(code, 1, out)
        self.assertIn("long-text at 390: no screenshot and no cannot_judge reason", out)

    def test_cannot_judge_with_reason_is_accepted(self):
        with tempfile.TemporaryDirectory() as t:
            p = self.trace(t, skip=("long-text", 390),
                           cannot_judge=[{"state": "long-text", "viewport": 390, "why": "no mobile emulation here"}])
            code, out = run("check", "--head", "9c1e2f0", "--trace", p, "--states", "default,long-text")
        self.assertEqual(code, 0, out)

    def test_default_states_are_the_worst_case_list(self):
        with tempfile.TemporaryDirectory() as t:
            code, out = run("check", "--head", "9c1e2f0", "--trace", self.trace(t))
        self.assertEqual(code, 1, out)
        for state in ("empty", "loading", "error", "many-items", "slow-network"):
            self.assertIn(f"{state} at 390", out)

    def test_pass_with_a_rule_finding_fails(self):
        f = [{"key": "price-wraps", "rule": "ds-spacing", "evidence": "shot", "fix": "nowrap"}]
        with tempfile.TemporaryDirectory() as t:
            code, out = run("check", "--head", "9c1e2f0", "--trace", self.trace(t, verdict="PASS", findings=f), "--states", "default,long-text")
        self.assertEqual(code, 1, out)
        self.assertIn("under a PASS verdict", out)

    def test_finding_without_fix_fails(self):
        f = [{"key": "price-wraps", "rule": "none", "evidence": "shot"}]
        with tempfile.TemporaryDirectory() as t:
            code, out = run("check", "--head", "9c1e2f0", "--trace", self.trace(t, findings=f), "--states", "default,long-text")
        self.assertEqual(code, 1, out)
        self.assertIn("fix missing", out)


    def test_trace_of_another_head_fails(self):
        with tempfile.TemporaryDirectory() as t:
            code, out = run("check", "--head", "aaaaaaa", "--trace", self.trace(t), "--states", "default,long-text")
        self.assertEqual(code, 1, out)
        self.assertIn("critique the commit under review", out)

    def test_everything_cannot_judge_fails_without_owner_ok(self):
        with tempfile.TemporaryDirectory() as t:
            unsure = [{"state": s, "viewport": v, "why": "no browser"} for s in ("default", "long-text") for v in (1440, 390)]
            p = self.trace(t, states=(), cannot_judge=unsure, verdict="PASS")
            code, out = run("check", "--head", "9c1e2f0", "--trace", p, "--states", "default,long-text")
            self.assertEqual(code, 1, out)
            self.assertIn("more than a quarter", out)
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            data["owner_ok"] = {"date": "2026-12-18", "text": "owner: no browser on this runner, accepted"}
            with open(p, "w", encoding="utf-8") as f:
                json.dump(data, f)
            self.assertEqual(run("check", "--head", "9c1e2f0", "--trace", p, "--states", "default,long-text")[0], 0)


class Recurring(unittest.TestCase):
    def setup(self, t, n, design_text):
        d = os.path.join(t, "critique")
        os.makedirs(d)
        for i in range(n):
            with open(os.path.join(d, f"2026-12-1{i}-orders.json"), "w", encoding="utf-8") as f:
                json.dump({"findings": [{"key": "long-name-truncation"}, {"key": f"one-off-{i}"}]}, f)
        design = os.path.join(t, "DESIGN.md")
        with open(design, "w", encoding="utf-8") as f:
            f.write(design_text)
        return d, design

    def test_third_repeat_not_written_back_fails(self):
        with tempfile.TemporaryDirectory() as t:
            d, design = self.setup(t, 3, "# Design\n")
            code, out = run("recurring", "--traces", d, "--design", design)
        self.assertEqual(code, 1, out)
        self.assertIn("long-name-truncation: seen in 3 critiques", out)
        self.assertNotIn("one-off", out)

    def test_written_back_passes(self):
        with tempfile.TemporaryDirectory() as t:
            d, design = self.setup(t, 3, "- Names truncate with an ellipsis and a title tooltip. <!-- critique:long-name-truncation -->\n")
            code, out = run("recurring", "--traces", d, "--design", design)
        self.assertEqual(code, 0, out)

    def test_marker_outside_a_rule_line_does_not_count(self):
        with tempfile.TemporaryDirectory() as t:
            d, design = self.setup(t, 3, "# Design\n<!-- critique:long-name-truncation -->\n- critique:long-name-truncation\n")
            code, out = run("recurring", "--traces", d, "--design", design)
        self.assertEqual(code, 1, out)

    def test_two_repeats_are_not_yet_a_rule(self):
        with tempfile.TemporaryDirectory() as t:
            d, design = self.setup(t, 2, "# Design\n")
            code, out = run("recurring", "--traces", d, "--design", design)
        self.assertEqual(code, 0, out)

    def test_usage_errors(self):
        self.assertEqual(run("check", "--head", "9c1e2f0", "--trace", "/nonexistent.json")[0], 2)
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(run("recurring", "--traces", t, "--design", os.path.join(t, "none.md"))[0], 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
