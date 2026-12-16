"""Tests of scripts/ratchet.py and scripts/metrics.py: the gate fails closed (fixtures in a temporary folder).

The expected values come from the rule of the skill (SKILL.md step 3: "no metric worse than the
baseline of the target"; CONTRACT.md G5), never from the current output of the scripts.

Run: python3 -I core/quality/quality-gate/tests/test_quality_gate.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RATCHET = os.path.join(HERE, "scripts", "ratchet.py")
METRICS = os.path.join(HERE, "scripts", "metrics.py")
TMP = tempfile.mkdtemp(prefix="quality-gate-")


def write(name, data):
    p = os.path.join(TMP, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))
    return p


def run(script, *args, cwd=None):
    r = subprocess.run([sys.executable, "-I", script, *args], capture_output=True, text=True, cwd=cwd or TMP)
    return r.returncode, r.stdout + r.stderr


class RatchetTrustedBase(unittest.TestCase):
    """the PR may not move its own baseline to hide a per-file regression."""

    def test_module_growth_hidden_by_pr_baseline_fails_against_base(self):
        old = {"limits": {"module_lines": 300}, "metrics": {"max_module_lines": 500, "modules_over_lines": 2},
               "modules": {"a.py": {"lines": 500}, "b.py": {"lines": 350}}}
        cur = json.loads(json.dumps(old))
        cur["modules"]["b.py"]["lines"] = 400
        code, out = run(RATCHET, "check", "--baseline", write("case1/pr.json", cur), "--current",
                        write("case1/cur.json", cur), "--base-baseline", write("case1/old.json", old))
        self.assertEqual(code, 1, out)
        self.assertIn("b.py lines", out)

    def test_limit_loosened_in_pr_baseline_fails(self):
        old = {"limits": {"module_lines": 300}, "metrics": {"modules_over_lines": 0}, "modules": {}}
        pr = {"limits": {"module_lines": 900}, "metrics": {"modules_over_lines": 0}, "modules": {}}
        code, out = run(RATCHET, "check", "--baseline", write("case1/pr2.json", pr), "--current",
                        write("case1/cur2.json", pr), "--base-baseline", write("case1/old2.json", old))
        self.assertEqual(code, 1, out)
        self.assertIn("limit module_lines", out)

    def test_honest_improvement_still_passes(self):
        old = {"limits": {"module_lines": 300}, "metrics": {"coverage_pct": 80.0}, "modules": {"b.py": {"lines": 350}}}
        cur = {"limits": {"module_lines": 300}, "metrics": {"coverage_pct": 81.0}, "modules": {"b.py": {"lines": 340}}}
        code, out = run(RATCHET, "check", "--baseline", write("case1/pr3.json", cur), "--current",
                        write("case1/cur3.json", cur), "--base-baseline", write("case1/old3.json", old))
        self.assertEqual(code, 0, out)


class RatchetValidValues(unittest.TestCase):
    """a value that is not a finite number in range is not a measurement (fail closed, exit 2)."""

    def check(self, value):
        base = write("case2/base.json", {"metrics": {"coverage_pct": 90.0}})
        cur = write("case2/cur.json", '{"metrics": {"coverage_pct": %s}}' % value)
        return run(RATCHET, "check", "--baseline", base, "--current", cur)

    def test_nan_coverage_is_refused(self):
        code, out = self.check("NaN")
        self.assertEqual(code, 2, out)
        self.assertNotIn("ratchet: ok", out)

    def test_string_and_out_of_range_are_refused(self):
        for v in ('"95"', "true", "150", "-1", "Infinity"):
            code, out = self.check(v)
            self.assertEqual(code, 2, f"{v}: {out}")

    def test_metrics_refuses_nan_line_rate(self):
        src = os.path.join(TMP, "case2src")
        os.makedirs(src, exist_ok=True)
        write("case2src/a.py", "a = 1\n")
        for rate in ("NaN", "inf", "1.5", "-0.1"):
            cov = write("case2/cov.xml", f'<coverage line-rate="{rate}"/>')
            code, out = run(METRICS, "--root", src, "--ext", ".py", "--coverage", cov)
            self.assertEqual(code, 2, f"{rate}: {out}")
            self.assertNotIn("Traceback", out)


class MetricsEmptyLizard(unittest.TestCase):
    """a lizard report with no function row is no measurement, never max_ccn=0."""

    def test_blank_lizard_report_is_refused(self):
        src = os.path.join(TMP, "case5src")
        os.makedirs(src, exist_ok=True)
        write("case5src/a.py", "def f():\n    return 2\n")
        for text in ("   \n  \n", "NLOC,CCN,token,PARAM,length,location,file,function,long_name,start,end\n"):
            code, out = run(METRICS, "--root", src, "--ext", ".py", "--lizard", write("case5/liz.csv", text))
            self.assertEqual(code, 2, out)
            self.assertIn("no function row", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
