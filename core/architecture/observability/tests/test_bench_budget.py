"""Tests of scripts/bench_budget.py: the performance gate of declared hot paths.

Expected values come from the rule (observability Step 6: P50/P95/P99 budget per hot path, warmup
dropped, minimum runs, noise above the threshold proves nothing, same head as every gate) and the
nearest-rank percentile computed by hand on the fixtures here, never from the script's output.

Run: python3 -I core/architecture/observability/tests/test_bench_budget.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "bench_budget.py")
HEAD = "9c1e2f0"


def steady():
    # 5 identical blocks of 20 samples (5, 10, ..., 100 ms): every block median is the same, so the noise
    # is 0%. Sorted, each value appears 5 times: nearest rank 50 -> 50, rank 95 -> 95, rank 99 -> 100.
    return [float(5 * k) for _ in range(5) for k in range(1, 21)]


class BenchBudget(unittest.TestCase):
    def run_gate(self, results, budget, head=HEAD, base=None):
        with tempfile.TemporaryDirectory() as t:
            rp, bp, basep = os.path.join(t, "r.json"), os.path.join(t, "b.json"), os.path.join(t, "base.json")
            for p, data in ((rp, results), (bp, budget), (basep, base)):
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(data, f)
            extra = ["--base-budget", basep] if base is not None else []
            r = subprocess.run([sys.executable, "-I", SCRIPT, "--results", rp, "--budget", bp, "--head", head, *extra],
                               capture_output=True, text=True)
            return r.returncode, r.stdout + r.stderr

    def budget(self, **limits):
        return {"unit": "ms", "warmup": 0, "min_runs": 30, "noise_pct": 10, "paths": {"search": limits}}

    def test_within_budget_passes(self):
        code, out = self.run_gate({"head": HEAD, "unit": "ms", "paths": {"search": steady()}},
                                  self.budget(p50=50, p95=95, p99=100))
        self.assertEqual(code, 0, out)
        self.assertIn("search p99: 100.000 ms <= 100 ok", out)
        self.assertIn("bench: ok", out)

    def test_over_budget_fails(self):
        code, out = self.run_gate({"head": HEAD, "unit": "ms", "paths": {"search": steady()}},
                                  self.budget(p50=50, p95=94))
        self.assertEqual(code, 1, out)
        self.assertIn("search p95: 95.000 ms > 94 FAIL over budget", out)

    def test_results_of_another_head_are_refused(self):
        code, out = self.run_gate({"head": "aaaaaaa", "paths": {"search": steady()}}, self.budget(p50=50), head=HEAD)
        self.assertEqual(code, 2, out)
        self.assertIn("measure this head", out)

    def test_warmup_is_dropped(self):
        # 5 slow cold runs of 900 ms, then 40 runs of 10 ms: with warmup 5 the p95 is 10
        xs = [900.0] * 5 + [10.0] * 40
        b = self.budget(p95=20)
        b["warmup"] = 5
        code, out = self.run_gate({"head": HEAD, "paths": {"search": xs}}, b)
        self.assertEqual(code, 0, out)
        b["warmup"] = 0
        self.assertEqual(self.run_gate({"head": HEAD, "paths": {"search": xs}}, b)[0], 1)

    def test_noisy_run_is_unstable_not_a_pass(self):
        # first half 10 ms, second half 30 ms: block medians 10 and 30 over median 20 = 100% spread
        xs = [10.0] * 50 + [30.0] * 50
        code, out = self.run_gate({"head": HEAD, "paths": {"search": xs}}, self.budget(p50=1000))
        self.assertEqual(code, 1, out)
        self.assertIn("UNSTABLE", out)

    def test_p99_needs_100_samples(self):
        code, out = self.run_gate({"head": HEAD, "paths": {"search": [5.0] * 40}}, self.budget(p99=10))
        self.assertEqual(code, 1, out)
        self.assertIn("too few samples for p99", out)

    def test_budget_path_not_measured_fails(self):
        code, out = self.run_gate({"head": HEAD, "paths": {"other": steady()}}, self.budget(p50=50))
        self.assertEqual(code, 1, out)
        self.assertIn("not measured", out)

    def test_hyperfine_export_in_seconds(self):
        hf = {"results": [{"command": "search", "times": [x / 1000 for x in steady()]}]}
        code, out = self.run_gate({"head": HEAD, "hyperfine": hf}, self.budget(p50=50))
        self.assertEqual(code, 0, out)
        self.assertIn("search p50: 50.000 ms", out)

    def test_noise_threshold_loosened_in_the_pr_fails(self):
        # the noisy run passes with noise_pct 1000, but the base budget says 10: loosening is caught
        xs = [10.0] * 50 + [30.0] * 50
        loose = self.budget(p50=1000)
        loose["noise_pct"] = 1000
        self.assertEqual(self.run_gate({"head": HEAD, "paths": {"search": xs}}, loose)[0], 0)
        code, out = self.run_gate({"head": HEAD, "paths": {"search": xs}}, loose, base=self.budget(p50=1000))
        self.assertEqual(code, 1, out)
        self.assertIn("budget loosened in this change: noise_pct 10 -> 1000", out)

    def test_raised_percentile_and_removed_path_fail_against_base(self):
        base = self.budget(p50=50, p95=95)
        base["paths"]["export"] = {"p50": 5}
        code, out = self.run_gate({"head": HEAD, "paths": {"search": steady()}}, self.budget(p50=60, p95=95), base=base)
        self.assertEqual(code, 1, out)
        self.assertIn("search p50 50 -> 60", out)
        self.assertIn("path export removed", out)

    def test_same_budget_as_base_passes(self):
        b = self.budget(p50=50)
        self.assertEqual(self.run_gate({"head": HEAD, "paths": {"search": steady()}}, b, base=b)[0], 0)

    def test_bad_budget_is_usage_error(self):
        code, out = self.run_gate({"head": HEAD, "paths": {"search": steady()}}, self.budget(p50="fast"))
        self.assertEqual(code, 2, out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
