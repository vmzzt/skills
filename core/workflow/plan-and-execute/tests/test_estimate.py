"""Tests of scripts/estimate.py and scripts/record_actual.py: quantiles from the reference class,
Monte Carlo total under the sum of the P90s, critical path with N agents, dates in the work window,
fallback and prior, backtest exit code, record of a delivery, usage errors exit 2. No network.

Run: python3 -I core/workflow/plan-and-execute/tests/test_estimate.py
"""
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EST = os.path.join(HERE, "scripts", "estimate.py")
REC = os.path.join(HERE, "scripts", "record_actual.py")
COLS = ["id", "closed", "class", "risk", "estimate_h", "agent_h", "clock_h", "human_wait_h",
        "review_wait_h", "files", "lines", "factors"]


def run(*args, env=None):
    e = dict(os.environ)
    e.pop("TYPESAFE_API_KEY", None)
    if env:
        e.update(env)
    p = subprocess.run([sys.executable, "-I", *args], capture_output=True, text=True, env=e)
    return p.returncode, p.stdout, p.stderr


def write_csv(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def history(d, n=20, cls="bugfix", risk="R1", hours=None, waits=0.0):
    hours = hours or [1.0 + i * 0.5 for i in range(n)]
    rows = [{"id": f"T{i}", "closed": f"2026-01-{i + 1:02d}", "class": cls, "risk": risk,
             "estimate_h": "4", "agent_h": str(h), "clock_h": str(h + waits),
             "human_wait_h": str(waits), "review_wait_h": "0", "files": "2", "lines": "50",
             "factors": "unclear_scope" if i >= n - 4 else ""} for i, h in enumerate(hours)]
    p = os.path.join(d, "history.csv")
    write_csv(p, COLS, rows)
    return p


def items(d, rows):
    p = os.path.join(d, "items.csv")
    write_csv(p, ["id", "class", "risk", "depends_on", "factors", "title"], rows)
    return p


def read_rows(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def table(out):
    """item id -> (P50, P80, P90) from the item table."""
    res = {}
    for line in out.splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) == 7 and re.match(r"^\d", cells[4] or ""):
            res[cells[0]] = tuple(float(x) for x in cells[4:7])
    return res


def total(out, label):
    for line in out.splitlines():
        if line.startswith("| " + label):
            return tuple(float(x) for x in line.strip("|").split("|")[1:4])
    raise AssertionError(f"no line {label!r} in:\n{out}")


class Estimate(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="est-")

    def test_quantiles_of_the_class(self):
        h = history(self.d)  # agent hours 1.0 .. 10.5
        it = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1"}])
        rc, out, err = run(EST, it, "--history", h, "--agents", "1", "--runs", "4000")
        self.assertEqual(rc, 0, err)
        p50, p80, p90 = table(out)["A"]
        self.assertTrue(p50 < p80 < p90)
        self.assertAlmostEqual(p50, 5.75, delta=0.8)
        self.assertGreaterEqual(p90, 9.0)
        self.assertIn("class bugfix and R1 (20)", out)
        self.assertIn("Checkpoint: at", out)

    def test_total_is_not_the_sum_of_the_high_ends(self):
        h = history(self.d)
        it = items(self.d, [{"id": f"I{i}", "class": "bugfix", "risk": "R1"} for i in range(6)])
        rc, out, _ = run(EST, it, "--history", h, "--agents", "1")
        self.assertEqual(rc, 0)
        per = table(out)
        tot = total(out, "agent hours")
        self.assertLess(tot[2], sum(v[2] for v in per.values()))
        self.assertGreater(tot[0], sum(v[0] for v in per.values()) * 0.8)

    def test_parallel_agents_shorten_the_path_not_the_sum(self):
        h = history(self.d)
        rows = [{"id": f"I{i}", "class": "bugfix", "risk": "R1"} for i in range(4)]
        it = items(self.d, rows)
        _, one, _ = run(EST, it, "--history", h, "--agents", "1")
        _, four, _ = run(EST, it, "--history", h, "--agents", "4")
        self.assertEqual(total(one, "agent hours"), total(four, "agent hours"))
        self.assertLess(total(four, "critical path")[0], total(one, "critical path")[0] * 0.6)

    def test_dependencies_keep_the_chain(self):
        h = history(self.d)
        rows = [{"id": "A", "class": "bugfix", "risk": "R1"},
                {"id": "B", "class": "bugfix", "risk": "R1", "depends_on": "A"},
                {"id": "C", "class": "bugfix", "risk": "R1", "depends_on": "B"}]
        _, out, _ = run(EST, items(self.d, rows), "--history", h, "--agents", "3")
        path = total(out, "critical path")
        agent = total(out, "agent hours")
        self.assertAlmostEqual(path[0], agent[0], delta=0.01)

    def test_waits_go_to_clock_only(self):
        h = history(self.d, waits=5.0)
        it = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1"}])
        _, out, _ = run(EST, it, "--history", h, "--agents", "1")
        self.assertGreater(total(out, "clock hours")[0], total(out, "critical path")[0] + 4)

    def test_factor_pushes_up(self):
        h = history(self.d)
        base = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1"}])
        _, plain, _ = run(EST, base, "--history", h)
        fac = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1", "factors": "unclear_scope:1"}])
        _, hot, _ = run(EST, fac, "--history", h)
        self.assertGreater(table(hot)["A"][0], table(plain)["A"][0] + 2)

    def test_thin_class_falls_back_and_says_so(self):
        h = history(self.d)
        it = items(self.d, [{"id": "A", "class": "ui-flow", "risk": "R1"}])
        rc, out, _ = run(EST, it, "--history", h)
        self.assertEqual(rc, 0)
        self.assertIn("risk R1 (20)", out)
        self.assertIn("Thin reference", out)

    def test_no_history_uses_the_prior(self):
        empty = os.path.join(self.d, "empty.csv")
        write_csv(empty, COLS, [])
        it = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R2"}])
        rc, out, _ = run(EST, it, "--history", empty)
        self.assertEqual(rc, 0)
        self.assertIn("prior (no calibration base) (0)", out)
        p50, _, p90 = table(out)["A"]
        self.assertAlmostEqual(p50, 2.8, delta=0.4)
        self.assertAlmostEqual(p90, 8.0, delta=1.2)

    def test_dates_skip_hours_outside_the_window(self):
        h = history(self.d, hours=[2.0] * 10)
        it = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1"},
                            {"id": "B", "class": "bugfix", "risk": "R1", "depends_on": "A"},
                            {"id": "C", "class": "bugfix", "risk": "R1", "depends_on": "B"},
                            {"id": "D", "class": "bugfix", "risk": "R1", "depends_on": "C"},
                            {"id": "E", "class": "bugfix", "risk": "R1", "depends_on": "D"}])
        rc, out, err = run(EST, it, "--history", h, "--agents", "1", "--start", "2026-03-06T16:00",
                           "--work-hours", "Mon-Fri 09:00-18:00", "--time-zone", "America/Sao_Paulo")
        self.assertEqual(rc, 0, err)
        # 10 h from Friday 16:00: 2 h on Friday, 8 h on Monday -> Monday 17:00
        self.assertIn("P50 2026-03-09 17:00", out)

    def test_same_seed_same_output(self):
        h = history(self.d)
        it = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1"}])
        self.assertEqual(run(EST, it, "--history", h)[1], run(EST, it, "--history", h)[1])

    def test_backtest_exit_codes(self):
        varied = [1.0 + (i * 7 % 13) * 0.6 for i in range(40)]
        h = history(self.d, n=40, hours=varied)
        rc, out, _ = run(EST, "--backtest", "--history", h)
        self.assertIn("real <= P80", out)
        self.assertIn("median relative error of the old estimate", out)
        self.assertEqual(rc, 0, out)
        drift = [1.0] * 28 + [50.0] * 12  # the newest 30% cost far more than the training rows
        h2 = history(self.d, n=40, hours=drift)
        rc2, out2, _ = run(EST, "--backtest", "--history", h2)
        self.assertEqual(rc2, 1, out2)

    def test_usage_errors_exit_2(self):
        h = history(self.d)
        self.assertEqual(run(EST, os.path.join(self.d, "missing.csv"), "--history", h)[0], 2)
        bad = items(self.d, [{"id": "A", "class": "nonsense", "risk": "R1"}])
        rc, _, err = run(EST, bad, "--history", h)
        self.assertEqual(rc, 2)
        self.assertIn("unknown class", err)
        cyc = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1", "depends_on": "B"},
                             {"id": "B", "class": "bugfix", "risk": "R1", "depends_on": "A"}])
        self.assertEqual(run(EST, cyc, "--history", h)[0], 2)
        unk = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1", "depends_on": "Z"}])
        self.assertEqual(run(EST, unk, "--history", h)[0], 2)
        self.assertEqual(run(EST, "--backtest")[0], 2)
        self.assertEqual(run(EST, bad, "--history", h, "--work-hours", "whenever")[0], 2)

    def test_classify_without_key_exits_2_and_never_calls_out(self):
        it = items(self.d, [{"id": "A", "title": "fix the login timeout"}])
        rc, out, err = run(EST, "--classify", it)
        self.assertEqual(rc, 2)
        self.assertIn("TYPESAFE_API_KEY is not set", err)
        self.assertEqual(out, "")


class Record(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="rec-")
        self.h = os.path.join(self.d, "h.csv")

    def test_appends_and_reports_p80(self):
        rc, out, err = run(REC, "--history", self.h, "--id", "TRK-1", "--class", "bugfix", "--risk", "R1",
                           "--agent-h", "3", "--p50", "2", "--p80", "2.5", "--p90", "4", "--estimate-h", "6",
                           "--closed", "2026-01-02")
        self.assertEqual(rc, 0, err)
        self.assertIn("OUTSIDE P80", out)
        self.assertIn("real/estimate 0.50", out)
        rows = read_rows(self.h)
        self.assertEqual(rows[0]["agent_h"], "3")
        self.assertEqual(rows[0]["p80_h"], "2.5")
        rc, _, err = run(REC, "--history", self.h, "--id", "TRK-1", "--class", "bugfix", "--risk", "R1",
                         "--agent-h", "1")
        self.assertEqual(rc, 2)
        self.assertIn("already in the history", err)
        rc, out, _ = run(REC, "--history", self.h, "--id", "TRK-1", "--class", "bugfix", "--risk", "R1",
                         "--agent-h", "1", "--p80", "2.5", "--replace")
        self.assertEqual(rc, 0)
        self.assertIn("inside P80", out)
        self.assertEqual(len(read_rows(self.h)), 1)

    def test_hours_from_transcripts(self):
        t = os.path.join(self.d, "s.jsonl")
        ev = [("2026-01-01T10:00:00Z", True), ("2026-01-01T10:40:00Z", False),  # 40 min tool run: counts
              ("2026-01-01T10:50:00Z", False),                                  # 10 min: counts
              ("2026-01-01T12:50:00Z", False)]                                  # 2 h idle: not counted
        with open(t, "w", encoding="utf-8") as f:
            for ts, tool in ev:
                content = [{"type": "tool_use", "name": "Bash"}] if tool else [{"type": "text", "text": "x"}]
                f.write(json.dumps({"timestamp": ts, "message": {"content": content}}) + "\n")
            f.write("not json\n")
        rc, out, err = run(REC, "--history", self.h, "--id", "T2", "--class", "release", "--risk", "R0",
                           "--transcripts", t)
        self.assertEqual(rc, 0, err)
        self.assertIn("agent 0.83 h", out)

    def test_usage_errors_exit_2(self):
        base = ["--history", self.h, "--id", "X", "--risk", "R1", "--agent-h", "1"]
        self.assertEqual(run(REC, *base)[0], 2)                                  # no class
        self.assertEqual(run(REC, *base, "--class", "weird")[0], 2)
        self.assertEqual(run(REC, "--history", self.h, "--id", "X", "--class", "bugfix", "--risk", "high",
                             "--agent-h", "1")[0], 2)
        self.assertEqual(run(REC, "--history", self.h, "--id", "X", "--class", "bugfix", "--risk", "R1")[0], 2)
        self.assertEqual(run(REC, *base, "--class", "bugfix", "--closed", "yesterday")[0], 2)
        self.assertEqual(run(REC, "--history", self.h, "--id", "X", "--class", "bugfix", "--risk", "R1",
                             "--transcripts", os.path.join(self.d, "none.jsonl"))[0], 2)


if __name__ == "__main__":
    unittest.main()
