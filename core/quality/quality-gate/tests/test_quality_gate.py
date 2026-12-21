"""Tests of scripts/ratchet.py and scripts/metrics.py: the gate fails closed (fixtures in a temporary folder).

The expected values come from the rule of the skill (SKILL.md step 3: "no metric worse than the
baseline of the target"; CONTRACT.md G5), never from the current output of the scripts.

Run: python3 -I core/quality/quality-gate/tests/test_quality_gate.py
"""
import json
import os
import re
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
        return run(RATCHET, "check", "--baseline", base, "--current", cur, "--base-baseline", base)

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


LIZ_ROW = "2,1,8,0,2,f@1-2@{f},{f},f,f( ),1,2\n"


class MetricsLizardRows(unittest.TestCase):
    """SKILL step 1: a metric comes from the tool report, never typed by hand; a report with a broken
    row is no measurement (a partial count would publish a smaller max)."""

    def test_valid_row_plus_corrupt_row_is_refused(self):
        src = os.path.join(TMP, "case6src")
        os.makedirs(src, exist_ok=True)
        f = write("case6src/a.py", "def f():\n    return 2\n")
        text = LIZ_ROW.format(f=f) + "12,NaN,40,1,12,g line 1,x.py,g,g( ),1,12\n"
        code, out = run(METRICS, "--root", src, "--ext", ".py", "--lizard", write("case6/liz.csv", text))
        self.assertEqual(code, 2, out)
        self.assertIn("line 2", out)

    def test_tree_with_no_function_is_measured_as_zero_when_declared(self):
        src = os.path.join(TMP, "case7src")
        os.makedirs(src, exist_ok=True)
        write("case7src/a.py", "A = 1\n")
        empty = write("case7/liz.csv", "")
        cur = os.path.join(TMP, "case7", "cur.json")
        code, out = run(METRICS, "--root", src, "--ext", ".py", "--lizard", empty, "--no-functions", "--out", cur)
        self.assertEqual(code, 0, out)
        m = json.load(open(cur))["metrics"]
        self.assertEqual((m.get("max_ccn"), m.get("functions_over_ccn")), (0, 0), m)
        base = json.load(open(cur))
        base["metrics"]["max_ccn"] = 1
        b = write("case7/base.json", base)
        code, out = run(RATCHET, "check", "--baseline", b, "--current", cur, "--base-baseline", b)
        self.assertEqual(code, 0, out)

    def test_no_functions_with_a_function_row_is_refused(self):
        src = os.path.join(TMP, "case8src")
        os.makedirs(src, exist_ok=True)
        f = write("case8src/a.py", "def f():\n    return 2\n")
        code, out = run(METRICS, "--root", src, "--ext", ".py", "--lizard",
                        write("case8/liz.csv", LIZ_ROW.format(f=f)), "--no-functions")
        self.assertEqual(code, 2, out)


class RatchetInventory(unittest.TestCase):
    """SKILL step 3: a measurement that stops is a regression; that holds per module too."""

    def measure(self, name, exclude=""):
        src = os.path.join(TMP, name)
        os.makedirs(os.path.join(src, "gen"), exist_ok=True)
        write(f"{name}/a.py", "x = 1\n" * 350)
        write(f"{name}/gen/b.py", "y = 1\n")
        out = os.path.join(TMP, name + (exclude or "") + ".json")
        args = ["--root", src, "--ext", ".py", "--out", out] + (["--exclude", exclude] if exclude else [])
        code, text = run(METRICS, *args)
        self.assertEqual(code, 0, text)
        return out, json.load(open(out))

    def test_module_in_the_tree_dropped_from_the_measurement_fails(self):
        bpath, base = self.measure("inv1")
        cur = json.loads(json.dumps(base))
        del cur["modules"]["a.py"]
        code, out = run(RATCHET, "check", "--baseline", bpath, "--current", write("inv1/cur.json", cur),
                        "--base-baseline", bpath)
        self.assertEqual(code, 1, out)
        self.assertIn("a.py", out)

    def test_module_without_its_lines_fails(self):
        bpath, base = self.measure("inv2")
        cur = json.loads(json.dumps(base))
        del cur["modules"]["a.py"]["lines"]
        code, out = run(RATCHET, "check", "--baseline", bpath, "--current", write("inv2/cur.json", cur),
                        "--base-baseline", bpath)
        self.assertEqual(code, 1, out)
        self.assertIn("a.py lines", out)

    def test_narrower_scope_fails(self):
        bpath, _ = self.measure("inv3")
        cpath, _ = self.measure("inv3", exclude="gen")
        code, out = run(RATCHET, "check", "--baseline", bpath, "--current", cpath, "--base-baseline", bpath)
        self.assertEqual(code, 1, out)
        self.assertIn("scope", out)

    def test_deleted_module_is_not_a_regression(self):
        bpath, base = self.measure("inv4")
        os.remove(os.path.join(TMP, "inv4", "gen", "b.py"))
        cpath, _ = self.measure("inv4b")
        cur = json.loads(json.dumps(base))
        del cur["modules"]["gen/b.py"]
        code, out = run(RATCHET, "check", "--baseline", bpath, "--current", write("inv4/cur.json", cur),
                        "--base-baseline", bpath)
        self.assertEqual(code, 0, out)

    def test_check_needs_the_trusted_baseline(self):
        bpath, _ = self.measure("inv5")
        code, out = run(RATCHET, "check", "--baseline", bpath, "--current", bpath)
        self.assertEqual(code, 2, out)
        self.assertIn("--base-baseline", out)


class RatchetBoundToTheMeasuredState(unittest.TestCase):
    """SKILL step 3: no metric worse than the baseline; a count is only comparable when the
    measurement used the same scope, the same limits and every field the baseline holds."""

    def measure(self, name, exclude="", ccn=None):
        src = os.path.join(TMP, name)
        os.makedirs(os.path.join(src, "gen"), exist_ok=True)
        write(f"{name}/a.py", "x = 1\n" * 20)
        write(f"{name}/gen/b.py", "y = 1\n")
        out = os.path.join(TMP, f"{name}-{exclude}-{ccn}.json")
        args = ["--root", src, "--ext", ".py", "--out", out] + (["--exclude", exclude] if exclude else [])
        code, text = run(METRICS, *args)
        self.assertEqual(code, 0, text)
        return out

    def test_tighten_keeps_the_scope_and_the_next_narrower_measurement_fails(self):
        cur = self.measure("bind1")
        base = json.load(open(cur))
        del base["scope"]                       # an older baseline written before scope existed
        bpath = write("bind1/base.json", base)
        code, out = run(RATCHET, "tighten", "--baseline", bpath, "--current", cur)
        self.assertEqual(code, 0, out)
        self.assertEqual(json.load(open(bpath)).get("scope"), json.load(open(cur))["scope"])
        narrow = self.measure("bind1", exclude="gen")
        code, out = run(RATCHET, "check", "--baseline", bpath, "--current", narrow, "--base-baseline", bpath)
        self.assertEqual(code, 1, out)
        self.assertIn("scope", out)

    def test_count_measured_with_a_looser_limit_fails(self):
        # max_ccn stays 12; a second function grows from 9 to 11: over the limit 10 it is a new
        # function over the ccn limit, so the same code measured with limit 12 must not pass
        base = {"limits": {"ccn": 10, "module_lines": 300},
                "metrics": {"max_ccn": 12, "functions_over_ccn": 1}, "modules": {}}
        cur = {"limits": {"ccn": 12, "module_lines": 300},
               "metrics": {"max_ccn": 12, "functions_over_ccn": 0}, "modules": {}}
        b = write("bind2/base.json", base)
        code, out = run(RATCHET, "check", "--baseline", b, "--current", write("bind2/cur.json", cur),
                        "--base-baseline", b)
        self.assertEqual(code, 1, out)
        self.assertIn("limit ccn", out)

    def test_measurement_without_the_baseline_limits_fails(self):
        base = {"limits": {"ccn": 10}, "metrics": {"functions_over_ccn": 1}, "modules": {}}
        cur = {"metrics": {"functions_over_ccn": 0}, "modules": {}}
        b = write("bind3/base.json", base)
        code, out = run(RATCHET, "check", "--baseline", b, "--current", write("bind3/cur.json", cur),
                        "--base-baseline", b)
        self.assertEqual(code, 1, out)
        self.assertIn("limit ccn", out)

    def test_stricter_limit_still_passes(self):
        # a stricter limit can only count more functions over it, so a pass with it is a pass
        base = {"limits": {"ccn": 10}, "metrics": {"functions_over_ccn": 1}, "modules": {}}
        cur = {"limits": {"ccn": 10}, "metrics": {"functions_over_ccn": 1}, "modules": {}}
        tight = {"limits": {"ccn": 8}, "metrics": {"functions_over_ccn": 1}, "modules": {}}
        b = write("bind4/base.json", base)
        self.assertEqual(run(RATCHET, "check", "--baseline", b, "--current", write("bind4/cur.json", cur),
                             "--base-baseline", b)[0], 0)
        code, out = run(RATCHET, "check", "--baseline", b, "--current", write("bind4/tight.json", tight),
                        "--base-baseline", b)
        self.assertEqual(code, 0, out)

    def test_module_without_one_of_its_fields_fails(self):
        base = {"limits": {"ccn": 10, "module_lines": 300}, "metrics": {"max_ccn": 12},
                "modules": {"a.py": {"lines": 100, "max_ccn": 12}}}
        cur = {"limits": {"ccn": 10, "module_lines": 300}, "metrics": {"max_ccn": 12},
               "modules": {"a.py": {"lines": 100}}}
        b = write("bind5/base.json", base)
        code, out = run(RATCHET, "check", "--baseline", b, "--current", write("bind5/cur.json", cur),
                        "--base-baseline", b)
        self.assertEqual(code, 1, out)
        self.assertIn("a.py max_ccn", out)

    def test_module_that_loses_every_function_is_an_improvement(self):
        # SKILL step 3: no metric worse than the baseline. A module that keeps only data has no function,
        # so its highest CCN is 0, lower than before: check passes and tighten moves the baseline. Only a
        # lizard run that read the module says so: metrics.py --run-lizard runs it on every measured module
        src = os.path.join(TMP, "nofn", "src")
        write("nofn/src/a.py", "def f():  # ccn 12\n    return 1\n")
        write("nofn/src/b.py", "def g():  # ccn 3\n    return 2\n")
        bpath = os.path.join(TMP, "nofn", "base.json")
        code, out = run_lizard("--root", src, "--ext", ".py", "--run-lizard", "--out", bpath)
        self.assertEqual(code, 0, out)
        self.assertEqual(json.load(open(bpath))["modules"]["a.py"]["max_ccn"], 12)
        write("nofn/src/a.py", "LIMIT = 1\n")
        cpath = os.path.join(TMP, "nofn", "cur.json")
        code, out = run_lizard("--root", src, "--ext", ".py", "--run-lizard", "--out", cpath)
        self.assertEqual(code, 0, out)
        self.assertEqual(json.load(open(cpath))["modules"]["a.py"].get("max_ccn"), 0)
        code, out = run(RATCHET, "check", "--baseline", bpath, "--current", cpath, "--base-baseline", bpath)
        self.assertEqual(code, 0, out)
        code, out = run(RATCHET, "tighten", "--baseline", bpath, "--current", cpath)
        self.assertEqual(code, 0, out)
        self.assertEqual(json.load(open(bpath))["modules"]["a.py"]["max_ccn"], 0)

    def test_module_left_out_of_a_given_report_is_not_measured(self):
        # a report file may come from a run that never read a.py (lizard src/b.py, -x): a.py still has
        # CCN 12, so "no row" there is "not measured", never 0; the ratchet fails, tighten is refused
        src = os.path.join(TMP, "partial", "src")
        write("partial/src/a.py", "def f():\n    return 1\n")
        write("partial/src/b.py", "def g():\n    return 2\n")
        before = write("partial/before.csv", f"2,12,3,1,2,f@1-2,{src}/a.py,f\n2,3,3,1,2,g@1-2,{src}/b.py,g\n")
        bpath = os.path.join(TMP, "partial", "base.json")
        self.assertEqual(run(METRICS, "--root", src, "--ext", ".py", "--lizard", before, "--out", bpath)[0], 0)
        part = write("partial/part.csv", f"2,3,3,1,2,g@1-2,{src}/b.py,g\n")
        cpath = os.path.join(TMP, "partial", "cur.json")
        code, out = run(METRICS, "--root", src, "--ext", ".py", "--lizard", part, "--out", cpath)
        self.assertEqual(code, 0, out)
        self.assertNotIn("max_ccn", json.load(open(cpath))["modules"]["a.py"])
        code, out = run(RATCHET, "check", "--baseline", bpath, "--current", cpath, "--base-baseline", bpath)
        self.assertEqual(code, 1, out)
        self.assertIn("a.py max_ccn", out)

    def test_run_lizard_reads_exactly_the_measured_modules(self):
        src = os.path.join(TMP, "exact", "src")
        write("exact/src/a.py", "def f():  # ccn 4\n    return 1\n")
        write("exact/src/skip/b.py", "def g():  # ccn 30\n    return 2\n")
        write("exact/src/c.txt", "def h():  # ccn 40\n")
        cpath = os.path.join(TMP, "exact", "cur.json")
        code, out = run_lizard("--root", src, "--ext", ".py", "--exclude", "skip", "--run-lizard", "--out", cpath)
        self.assertEqual(code, 0, out)
        data = json.load(open(cpath))
        self.assertEqual(data["metrics"]["max_ccn"], 4, data)
        self.assertEqual(sorted(data["modules"]), ["a.py"])

    def test_run_lizard_refuses_an_extension_lizard_has_no_reader_for(self):
        # SKILL: max_ccn 0 holds for "a module lizard read". lizard reads a file of an unknown extension
        # as C and finds no TypeScript function there: CCN 12 would be measured as 0. Refused, exit 2
        src = os.path.join(TMP, "noreader", "src")
        write("noreader/src/a.py", "def f():  # ccn 4\n    return 1\n")
        write("noreader/src/job.mts", "export function f(a: number): number { return 0 }\n")
        code, out = run_lizard("--root", src, "--ext", ".py,.mts", "--run-lizard",
                               "--out", os.path.join(TMP, "noreader", "cur.json"))
        self.assertEqual(code, 2, out)
        self.assertIn(".mts", out)
        self.assertFalse(os.path.exists(os.path.join(TMP, "noreader", "cur.json")))
        code, out = run_lizard("--root", src, "--ext", ".py", "--run-lizard", "--out", os.path.join(TMP, "noreader", "ok.json"))
        self.assertEqual(code, 0, out)

    def test_run_lizard_without_lizard_is_not_measured(self):
        src = os.path.join(TMP, "nolz", "src")
        write("nolz/src/a.py", "A = 1\n")
        r = subprocess.run([sys.executable, "-I", METRICS, "--root", src, "--ext", ".py", "--run-lizard"],
                           capture_output=True, text=True, env=dict(os.environ, PATH=os.path.join(TMP, "empty-path")))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("lizard", r.stderr)


class BaselineEditedByHand(unittest.TestCase):
    """SKILL step 4: a hand edit of baseline.json toward worse never passes, in any part of the file.
    Limit 300 lines, 10 CCN per function."""

    LIMITS = {"ccn": 10, "module_lines": 300}

    def data(self, modules, scope="src", limits=None, **metrics):
        d = {"limits": limits or self.LIMITS, "metrics": {"max_module_lines": 900, **metrics}, "modules": modules}
        if scope:
            d["scope"] = {"root": os.path.join(TMP, "hand", scope), "ext": [".py"], "exclude": []}
        return d

    def check(self, old, pr, cur):
        n = self.id().rsplit(".", 1)[1]
        return run(RATCHET, "check", "--baseline", write(f"hand/{n}-pr.json", pr), "--current",
                   write(f"hand/{n}-cur.json", cur), "--base-baseline", write(f"hand/{n}-old.json", old))

    def test_module_value_raised_in_pr_baseline_fails(self):
        old = self.data({"big.py": {"lines": 350}})
        code, out = self.check(old, self.data({"big.py": {"lines": 899}}), old)
        self.assertEqual(code, 1, out)
        self.assertIn("baseline big.py lines | 350 | 899 | FAIL: baseline loosened in this change", out)

    def test_new_module_recorded_above_its_measurement_fails(self):
        old = self.data({})
        code, out = self.check(old, self.data({"n.py": {"lines": 899}}), self.data({"n.py": {"lines": 40}}))
        self.assertEqual(code, 1, out)
        self.assertIn("baseline n.py lines", out)

    def test_module_that_does_not_exist_yet_recorded_over_the_limit_fails(self):
        # a phantom entry would let the next change create the file with up to 899 lines
        old = self.data({})
        code, out = self.check(old, self.data({"later.py": {"lines": 899}}), old)
        self.assertEqual(code, 1, out)
        self.assertIn("baseline later.py lines", out)

    def test_module_removed_from_the_baseline_while_measured_fails(self):
        old = self.data({"a.py": {"lines": 40, "max_ccn": 3}})
        code, out = self.check(old, self.data({}), old)
        self.assertEqual(code, 1, out)
        self.assertIn("baseline a.py", out)

    def test_metric_added_looser_than_the_measurement_fails(self):
        old = self.data({})
        code, out = self.check(old, self.data({}, branch_coverage_pct=10.0), self.data({}, branch_coverage_pct=55.0))
        self.assertEqual(code, 1, out)
        self.assertIn("baseline branch_coverage_pct", out)

    def test_scope_removed_from_the_baseline_fails(self):
        old = self.data({})
        code, out = self.check(old, self.data({}, scope=None), old)
        self.assertEqual(code, 1, out)
        self.assertIn("baseline scope", out)

    def test_new_small_module_that_shrank_after_the_tighten_passes(self):
        # under the limit the recorded value decides nothing: 200 recorded, 180 now, is no loosening
        old = self.data({})
        code, out = self.check(old, self.data({"n.py": {"lines": 200}}), self.data({"n.py": {"lines": 180}}))
        self.assertEqual(code, 0, out)

    def test_metric_turned_on_at_its_measured_value_passes(self):
        old = self.data({"big.py": {"lines": 350}})
        now = self.data({"big.py": {"lines": 350, "max_ccn": 8}}, branch_coverage_pct=55.0)
        code, out = self.check(old, now, now)
        self.assertEqual(code, 0, out)

    def test_introducing_compares_modules_limits_and_scope(self):
        cur = self.data({"a.py": {"lines": 20}})
        for name, base in (("modules", self.data({"a.py": {"lines": 9000}})),
                           ("limits", self.data({"a.py": {"lines": 20}}, limits={"ccn": 99, "module_lines": 9000})),
                           ("scope", self.data({"a.py": {"lines": 20}}, scope=None))):
            code, out = run(RATCHET, "check", "--baseline", write(f"hand/i-{name}.json", base), "--current",
                            write("hand/i-cur.json", cur), "--introducing")
            self.assertEqual(code, 1, f"{name}: {out}")
            self.assertIn(f"baseline {name} at introduction", out)


class MaximumUnderItsLimit(unittest.TestCase):
    """references/metrics.md: a maximum fails only above its limit; new code under the limit may raise it."""

    def check(self, name, before, after, limits):
        n = self.id().rsplit(".", 1)[1] + f"-{name}-{after}"
        b = write(f"cap/{n}-b.json", {"limits": limits, "metrics": {name: before}, "modules": {}})
        c = write(f"cap/{n}-c.json", {"limits": limits, "metrics": {name: after}, "modules": {}})
        return b, c, run(RATCHET, "check", "--baseline", b, "--current", c, "--base-baseline", b)

    def test_growth_up_to_the_limit_passes(self):
        for name, before, after in (("max_module_lines", 20, 24), ("max_module_lines", 288, 300), ("max_ccn", 1, 10)):
            _, _, (code, out) = self.check(name, before, after, {"ccn": 10, "module_lines": 300})
            self.assertEqual(code, 0, f"{name}: {out}")

    def test_growth_above_the_limit_fails(self):
        for name, before, after in (("max_module_lines", 288, 301), ("max_module_lines", 312, 315), ("max_ccn", 10, 11)):
            _, _, (code, out) = self.check(name, before, after, {"ccn": 10, "module_lines": 300})
            self.assertEqual(code, 1, f"{name}: {out}")
            self.assertIn("FAIL: worse", out)

    def test_without_a_limit_any_growth_fails(self):
        _, _, (code, out) = self.check("max_ccn", 1, 2, {})
        self.assertEqual(code, 1, out)

    def test_tighten_keeps_the_lower_maximum(self):
        b, c, _ = self.check("max_module_lines", 20, 24, {"module_lines": 300})
        code, out = run(RATCHET, "tighten", "--baseline", b, "--current", c)
        self.assertEqual(code, 0, out)
        self.assertEqual(json.load(open(b))["metrics"]["max_module_lines"], 20)


class CiJobOfTheReference(unittest.TestCase):
    """references/measure.md: the CI block runs as written, on the change that adds the gate and after it."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="quality-ci-")
        self.up, self.wt = os.path.join(self.dir, "up.git"), os.path.join(self.dir, "wt")
        self.git("init", "-q", "--bare", "-b", "main", self.up)
        self.git("clone", "-q", self.up, self.wt)
        self.commit("a.py", "a = 1\n")
        self.git("-C", self.wt, "push", "-q", "origin", "HEAD:main")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args], check=True, capture_output=True)

    def commit(self, name, text):
        p = os.path.join(self.wt, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        self.git("-C", self.wt, "add", "-A")
        self.git("-C", self.wt, "commit", "-q", "-m", name)

    def job(self, target="main"):
        doc = open(os.path.join(HERE, "references", "measure.md"), encoding="utf-8").read()
        blocks = [b for b in re.findall(r"```bash\n(.*?)```", doc, re.S) if "--introducing" in b]
        self.assertEqual(len(blocks), 1, "one CI block in references/measure.md")
        r = subprocess.run(["bash", "-c", blocks[0].replace("<target>", target)], cwd=self.wt, capture_output=True, text=True,
                           env=dict(os.environ, SKILLS_DIR=os.path.dirname(HERE)))
        return r.returncode, r.stdout + r.stderr

    def baseline(self, cov):
        d = json.dumps({"limits": {}, "metrics": {"coverage_pct": cov}, "modules": {}})
        self.commit(".quality/baseline.json", d)
        return d

    def test_first_change_then_a_regression(self):
        with open(os.path.join(self.wt, ".git", "info", "exclude"), "a") as f:
            f.write(".quality/current.json\n.quality/base-baseline.json\n")
        self.git("-C", self.wt, "checkout", "-q", "-b", "gate")
        cur = os.path.join(self.wt, ".quality", "current.json")
        text = self.baseline(70.0)
        open(cur, "w").write(text)
        code, out = self.job()
        self.assertEqual(code, 0, out)
        self.git("-C", self.wt, "push", "-q", "origin", "HEAD:main")
        open(cur, "w").write(text.replace("70.0", "69.0"))
        code, out = self.job()
        self.assertEqual(code, 1, out)
        self.assertIn("coverage_pct", out)
        code, out = self.job("no-such-branch")        # a failed fetch never takes the introducing path
        self.assertNotEqual(code, 0, out)
        self.assertNotIn("ratchet: ok", out)


FAKE_LIZARD = """#!/usr/bin/env python3
# stand-in for lizard --csv: one row per line with "def ", CCN from a "# ccn N" comment (default 1).
# Given a folder (no --csv), it lists the files it has a reader for, like the real file table: .py only
import os, re, sys
if sys.argv[1] != "--csv":
    for root, _, files in os.walk(sys.argv[1]):
        for f in files:
            if f.endswith(".py"):
                print(f"      0       0.0     0.0        0.0         0     {os.path.join(root, f)}")
    sys.exit(0)
for path in sys.argv[2:]:
    for n, line in enumerate(open(path), 1):
        if line.lstrip().startswith("def "):
            m = re.search(r"# ccn (\\d+)", line)
            print(f"2,{m.group(1) if m else 1},3,0,2,x@{n}-{n},{path},x,x( ),{n},{n}")
"""


def run_lizard(*args):
    """metrics.py with a stand-in lizard first on PATH (the real one is not a dependency of the tests)."""
    bindir = os.path.join(TMP, "fakebin")
    os.makedirs(bindir, exist_ok=True)
    exe = os.path.join(bindir, "lizard")
    with open(exe, "w") as f:
        f.write(FAKE_LIZARD)
    os.chmod(exe, 0o755)
    r = subprocess.run([sys.executable, "-I", METRICS, *args], capture_output=True, text=True, cwd=TMP,
                       env=dict(os.environ, PATH=bindir + os.pathsep + os.environ.get("PATH", "")))
    return r.returncode, r.stdout + r.stderr


if __name__ == "__main__":
    unittest.main(verbosity=1)
