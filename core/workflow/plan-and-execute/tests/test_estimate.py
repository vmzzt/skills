"""Tests of scripts/estimate.py and scripts/record_actual.py: quantiles from the reference class,
Monte Carlo total under the sum of the P90s, critical path with N agents, the wave layer (clock hours,
the only source of dates, waits per owner OK and clicked test, ALERTA under half of the similar
waves, SPLIT of items that are not PR-size), the real case of 20 items in 6 waves, fallback and prior,
backtest of both layers, record of a delivery, usage errors exit 2. No network.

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
    e.pop("SKILLS_EXTERNAL_JUDGE", None)  # an opt-in in the caller's shell must not leak into a case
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


ITEM_COLS = ["id", "class", "risk", "depends_on", "factors", "title", "wave", "owner_ok", "clicked_test",
             "modules", "size"]
WAVE_COLS = ["id", "closed", "waves", "items", "agents", "clock_h", "owner_oks", "clicked_tests",
             "human_wait_h", "test_wait_h", "agent_h", "clock"]


def items(d, rows):
    p = os.path.join(d, "items.csv")
    write_csv(p, ITEM_COLS, rows)
    return p


def waves(d, rows, name="waves.csv"):
    p = os.path.join(d, name)
    write_csv(p, WAVE_COLS, rows)
    return p


def feature_waves(d, clocks=(8.0, 9.0, 10.0, 9.5, 8.5), items_per_wave=3, agents=2, clock="wall", **extra):
    rows = [dict({"id": f"W{i}", "closed": f"2026-02-{i + 1:02d}", "waves": "1", "items": str(items_per_wave),
                  "agents": str(agents), "clock_h": str(c), "owner_oks": "0", "clicked_tests": "1",
                  "clock": clock}, **extra) for i, c in enumerate(clocks)]
    return waves(d, rows)


def real_case_items(d):
    """The shape of the first real use: 20 PR-size items in 6 waves of a distributed architecture,
    chained wave after wave, 4 owner OKs and one clicked test per wave."""
    sizes = [3, 4, 3, 3, 4, 3]
    rows, prev_last = [], None
    for w, n in enumerate(sizes, start=1):
        for j in range(n):
            iid = f"w{w}{chr(97 + j)}"
            dep = prev_last if j == 0 else f"w{w}{chr(96 + j)}"
            rows.append({"id": iid, "class": "bugfix", "risk": "R1", "depends_on": dep or "",
                         "wave": f"W{w}", "owner_ok": "1" if (j == 0 and w in (1, 2, 4, 5)) else "0",
                         "clicked_test": "1" if j == n - 1 else "0", "title": f"slice {j + 1} of wave {w}"})
        prev_last = rows[-1]["id"]
    return items(d, rows)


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

    def test_real_case_20_items_6_waves_dates_from_the_wave_layer(self):
        # PR layer: about 0.6 agent hours per PR; wave layer: feature waves of about 9 clock hours
        h = history(self.d, hours=[0.4 + (i % 5) * 0.1 for i in range(30)], n=30)
        w = feature_waves(self.d)
        it = real_case_items(self.d)
        rc, out, err = run(EST, it, "--history", h, "--wave-history", w, "--agents", "3",
                           "--start", "2026-12-10T09:00", "--time-zone", "America/Sao_Paulo",
                           "--profile", os.path.join(self.d, "none.md"))
        self.assertEqual(rc, 0, err)
        self.assertIn("PR layer (agent hours", out)
        self.assertIn("Wave layer (clock hours", out)
        agent = total(out, "agent hours")
        path = total(out, "clock hours on the wave path")
        self.assertLess(agent[0], 16)
        # 6 waves of about 9 h in one lane, plus 4 OKs of 7 h: far above the agent hours
        self.assertGreater(path[0], 6 * 9 * 0.8 + 4 * 7 * 0.9)
        self.assertIn("ALERTA: agent hours of the PR layer", out)
        self.assertNotIn("ALERTA: wave path", out)
        self.assertIn("7.0 h per owner OK, default (no wait measured", out)
        self.assertIn("2.0 h per clicked test, default", out)
        m = re.search(r"Projected dates \(America/Sao_Paulo, wave layer, window all hours\): P50 (\S+)", out)
        self.assertTrue(m, out)
        self.assertGreaterEqual(m.group(1), "2026-12-13")  # never the next day of the agent hours

    def test_no_wave_history_no_date(self):
        h = history(self.d)
        it = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1"}])
        rc, out, _ = run(EST, it, "--history", h, "--start", "2026-03-06T16:00",
                         "--profile", os.path.join(self.d, "none.md"))
        self.assertEqual(rc, 0)
        self.assertNotIn("Projected dates", out)
        self.assertIn("No clock hours and no date", out)
        self.assertIn("ALERTA: no wave history", out)

    def test_waits_default_flag_and_measured(self):
        h = history(self.d)
        it = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1", "wave": "X", "owner_ok": "2"}])
        w = feature_waves(self.d, clocks=(5.0,) * 5)
        _, base, _ = run(EST, it, "--history", h, "--wave-history", w)
        self.assertAlmostEqual(total(base, "of which waits")[0], 14.0, delta=0.01)
        _, flag, _ = run(EST, it, "--history", h, "--wave-history", w, "--wait-ok", "3")
        self.assertAlmostEqual(total(flag, "of which waits")[0], 6.0, delta=0.01)
        self.assertIn("estimates.wait_per_owner_ok_h (no wait measured", flag)
        prof = os.path.join(self.d, "profile.md")
        with open(prof, "w", encoding="utf-8") as f:
            f.write("estimates:\n  wait_per_owner_ok_h: 1.5\n")
        _, pro, _ = run(EST, it, "--history", h, "--wave-history", w, "--profile", prof)
        self.assertAlmostEqual(total(pro, "of which waits")[0], 3.0, delta=0.01)
        wm = feature_waves(self.d, clocks=(5.0,) * 5, owner_oks="1", human_wait_h="2")
        _, meas, _ = run(EST, it, "--history", h, "--wave-history", wm, "--wait-ok", "9")
        self.assertIn("measured in the wave history", meas)
        # history had 1 OK per 3 items: 2 OKs on 1 item leave 2 - 1/3 OKs to add, at 2 h each
        self.assertAlmostEqual(total(meas, "of which waits")[0], (2 - 1 / 3) * 2, delta=0.06)

    def test_split_warnings(self):
        h = history(self.d)
        it = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R3"},
                            {"id": "B", "class": "bugfix", "risk": "R1", "modules": "api;web"},
                            {"id": "C", "class": "bugfix", "risk": "R1", "title": "onda 3 inteira"},
                            {"id": "D", "class": "bugfix", "risk": "R1", "modules": "api"}])
        _, out, _ = run(EST, it, "--history", h)
        self.assertIn("SPLIT A: R3", out)
        self.assertIn("SPLIT B: touches 2 modules", out)
        self.assertIn("SPLIT C: is a wave, not a PR", out)
        self.assertNotIn("SPLIT D", out)

    def test_items_without_wave_are_their_own_wave(self):
        h = history(self.d)
        w = feature_waves(self.d)
        it = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1"},
                            {"id": "B", "class": "bugfix", "risk": "R1", "wave": "Z"}])
        _, out, _ = run(EST, it, "--history", h, "--wave-history", w)
        self.assertIn("No wave given for 1 item(s) (A)", out)

    def test_parallel_wave_lanes(self):
        h = history(self.d)
        w = feature_waves(self.d, clocks=(9.0,) * 5, agents=1)
        rows = [{"id": f"I{i}", "class": "bugfix", "risk": "R1", "wave": f"V{i}"} for i in range(4)]
        it = items(self.d, rows)
        _, one, _ = run(EST, it, "--history", h, "--wave-history", w, "--agents", "1")
        _, four, _ = run(EST, it, "--history", h, "--wave-history", w, "--agents", "4")
        self.assertAlmostEqual(total(one, "clock hours on the wave path")[0], 12.0, delta=0.01)
        self.assertAlmostEqual(total(four, "clock hours on the wave path")[0], 3.0, delta=0.01)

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
        h = history(self.d, hours=[0.5] * 10)
        # window clock: 2 clock hours per item, 5 items in one wave -> 10 h
        w = feature_waves(self.d, clocks=(6.0,) * 5, clock="window", clicked_tests="0")
        rows = [{"id": x, "class": "bugfix", "risk": "R1", "wave": "W"} for x in "ABCDE"]
        it = items(self.d, rows)
        rc, out, err = run(EST, it, "--history", h, "--wave-history", w, "--agents", "1",
                           "--start", "2026-03-06T16:00", "--work-hours", "Mon-Fri 09:00-18:00",
                           "--time-zone", "America/Sao_Paulo")
        self.assertEqual(rc, 0, err)
        # 10 h from Friday 16:00: 2 h on Friday, 8 h on Monday -> Monday 17:00
        self.assertIn("P50 2026-03-09 17:00", out)
        ww = feature_waves(self.d, clocks=(6.0,) * 5, clicked_tests="0")
        _, wall, _ = run(EST, it, "--history", h, "--wave-history", ww, "--agents", "1",
                         "--start", "2026-03-06T16:00", "--work-hours", "Mon-Fri 09:00-18:00",
                         "--time-zone", "America/Sao_Paulo")
        self.assertIn("not applied: the wave history is wall clock", wall)
        self.assertIn("P50 2026-03-07 02:00", wall)

    def dates(self, profile, *args):
        """Output of a forecast with a wave history and a profile that holds `profile`."""
        p = os.path.join(self.d, "profile.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write("```yaml\n" + profile + "\n```\n")
        it = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1", "wave": "W"}])
        rc, out, err = run(EST, it, "--history", history(self.d), "--wave-history", feature_waves(self.d),
                           "--profile", p, *args)
        self.assertEqual(rc, 0, err)
        return out

    # source of the three cases: SKILL.md Step 2.7 and the owner rule "dates only when the profile turns
    # output.projected_dates on"
    def test_no_date_line_when_the_profile_does_not_turn_it_on(self):
        for prof in ('output:\n  projected_dates: false   # x\n  work_hours: "Mon-Fri 09:00-18:00"',
                     'output:\n  work_hours: "Mon-Fri 09:00-18:00"',
                     'output: {projected_dates: false, work_hours: "Mon-Fri 09:00-18:00"}'):
            self.assertNotIn("Projected dates", self.dates(prof), prof)
        off = self.dates("output:\n  projected_dates: false", "--start", "2026-03-06T16:00")
        self.assertNotIn("Projected dates", off)
        self.assertIn("output.projected_dates", off)  # says why the asked line is missing

    def test_date_line_when_the_profile_turns_it_on_without_work_hours(self):
        for prof in ("output:\n  projected_dates: true    # x", "output: {projected_dates: true}"):
            self.assertIn("window all hours): P50 ", self.dates(prof), prof)

    def test_profile_in_one_line_style_is_read(self):
        out = self.dates('limits: {local_subagents: 4}\nestimates: {wait_per_owner_ok_h: 1.5, history: "a,b.csv"}')
        self.assertIn("1.5 h per owner OK", out)
        self.assertIn("4 agent(s)", out)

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

    def test_backtest_of_the_wave_layer(self):
        varied = [1.0 + (i * 7 % 13) * 0.6 for i in range(40)]
        h = history(self.d, n=40, hours=varied)
        w = feature_waves(self.d, clocks=(8.0, 9.0, 10.0, 9.5, 8.5, 9.2), agent_h="3")
        rc, out, _ = run(EST, "--backtest", "--history", h, "--wave-history", w)
        self.assertEqual(rc, 0, out)
        self.assertIn("Wave layer backtest (leave one row out, 6 rows)", out)
        self.assertIn("Active agent hours / wave clock: median 0.33", out)
        _, none, _ = run(EST, "--backtest", "--history", h, "--profile", os.path.join(self.d, "x.md"))
        self.assertIn("Wave layer backtest: no estimates.wave_history", none)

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
        ok = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1"}])
        mixed = waves(self.d, [{"id": "W1", "items": "2", "clock_h": "4", "clock": "wall"},
                               {"id": "W2", "items": "2", "clock_h": "4", "clock": "window"}], "mixed.csv")
        rc, _, err = run(EST, ok, "--history", h, "--wave-history", mixed)
        self.assertEqual(rc, 2)
        self.assertIn("mixes wall and window", err)
        self.assertEqual(run(EST, ok, "--history", h, "--wait-ok", "-1")[0], 2)
        neg = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1", "owner_ok": "-1"}])
        self.assertEqual(run(EST, neg, "--history", h)[0], 2)

    def test_external_judge_off_skips_classification_with_a_key(self):
        it = items(self.d, [{"id": "A", "title": "fix the login timeout"}])
        rc, out, err = run(EST, "--classify", it, env={"TYPESAFE_API_KEY": "k", "SKILLS_EXTERNAL_JUDGE": "off"})
        self.assertEqual(rc, 2)
        self.assertIn("SKILLS_EXTERNAL_JUDGE=off", err)
        self.assertIn("skipped", err)
        self.assertEqual(out, "")

    def test_classify_without_key_exits_2_and_never_calls_out(self):
        it = items(self.d, [{"id": "A", "title": "fix the login timeout"}])
        rc, out, err = run(EST, "--classify", it, env={"SKILLS_EXTERNAL_JUDGE": "jev"})
        self.assertEqual(rc, 2)
        self.assertIn("TYPESAFE_API_KEY is not set", err)
        self.assertEqual(out, "")

    def test_key_alone_is_not_consent_to_classify(self):
        it = items(self.d, [{"id": "A", "title": "fix the login timeout"}])
        rc, out, err = run(EST, "--classify", it, env={"TYPESAFE_API_KEY": "k"})
        self.assertEqual(rc, 2)
        self.assertIn("SKILLS_EXTERNAL_JUDGE=jev", err)
        self.assertEqual(out, "")

    def test_opt_in_with_key_reaches_the_call_and_off_still_blocks(self):
        # the opt-in passes the consent gate: the script gets as far as the (unreachable) call
        import importlib.util
        spec = importlib.util.spec_from_file_location("est_mod", EST)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        old = {k: os.environ.get(k) for k in ("TYPESAFE_API_KEY", "SKILLS_EXTERNAL_JUDGE")}
        import time
        calls = []
        orig_sleep, time.sleep = time.sleep, lambda *_: None
        orig = m.urllib.request.urlopen
        m.urllib.request.urlopen = lambda *a, **k: calls.append(1) or (_ for _ in ()).throw(OSError("blocked"))
        try:
            os.environ["TYPESAFE_API_KEY"] = "k"
            os.environ["SKILLS_EXTERNAL_JUDGE"] = "off"
            with self.assertRaises(SystemExit):
                m.jev({}, {})
            self.assertEqual(calls, [])
            os.environ.pop("SKILLS_EXTERNAL_JUDGE")
            with self.assertRaises(SystemExit):
                m.jev({}, {})
            self.assertEqual(calls, [])
            os.environ["SKILLS_EXTERNAL_JUDGE"] = "jev"
            with self.assertRaises(SystemExit):
                m.jev({}, {}, timeout=1)
            self.assertTrue(calls)
        finally:
            m.urllib.request.urlopen = orig
            time.sleep = orig_sleep
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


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
        self.assertIn("agent inside P80", out)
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

    def log(self, name, *events):
        """A transcript: (minute, kind), kind = said, tool, result, human, note or other."""
        path = os.path.join(self.d, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        body = {"said": ("assistant", [{"type": "text"}]), "tool": ("assistant", [{"type": "tool_use"}]),
                "result": ("user", [{"type": "tool_result"}]),
                "ask": ("assistant", [{"type": "tool_use", "name": "AskUserQuestion"}]), "human": ("user", "go on"),
                "note": ("user", "<task-notification>done"), "other": ("attachment", None)}
        with open(path, "w", encoding="utf-8") as f:
            for m, kind in events:
                t, content = body[kind]
                f.write(json.dumps({"type": t, "timestamp": f"2026-01-01T{10 + m // 60:02d}:{m % 60:02d}:00Z",
                                    "message": {"content": content}}) + "\n")
        return path

    def record(self, *a, rid="T"):
        rc, out, err = run(REC, "--history", self.h, "--id", rid, "--class", "bugfix", "--risk", "R1", *a)
        self.assertEqual(rc, 0, err)
        return read_rows(self.h)[-1], out

    def test_active_hours_are_the_union_of_the_agents_and_agent_hours_the_sum(self):
        a = self.log("a.jsonl", (0, "human"), (0, "tool"), (30, "result"), (30, "said"))
        b = self.log("b.jsonl", (15, "human"), (15, "tool"), (45, "result"), (45, "said"))
        row, out = self.record("--transcripts", a, b, "--clock-h", "6")
        self.assertEqual((row["active_h"], row["agent_h"], row["clock_h"]), ("0.75", "1", "6"))
        for w in ("active 0.75 h", "agent 1.00 h", "clock 6.00 h"):
            self.assertIn(w, out)

    def test_a_short_wait_for_a_person_is_not_active_time(self):
        row, _ = self.record("--transcripts", self.log("a.jsonl", (0, "human"), (6, "said"), (7, "other"), (16, "human"), (22, "said")))
        self.assertEqual(row["active_h"], "0.2")  # 6 + 6 minutes; the 10 in the middle wait for the person
        row, _ = self.record("--transcripts", self.log("b.jsonl", (0, "human"), (6, "said"), (16, "note"), (22, "said")), rid="U")
        self.assertEqual(row["active_h"], "0.37")  # what the machine says is no wait for a person
        row, _ = self.record("--transcripts", self.log("c.jsonl", (0, "human"), (6, "tool"), (16, "human"), (22, "said")), rid="V")
        self.assertEqual(row["active_h"], "0.37")  # a message typed while a command runs stops nothing

    def test_a_question_asked_by_a_tool_waits_for_the_person(self):
        row, _ = self.record("--transcripts", self.log("a.jsonl", (0, "human"), (12, "ask"), (52, "result"), (58, "said")))
        self.assertEqual(row["active_h"], "0.3")

    def test_the_forecast_is_compared_with_the_active_hours_when_they_are_measured(self):
        logs = [self.log(f"{n}.jsonl", (0, "human"), (0, "tool"), (30, "said")) for n in "abc"]
        self.assertIn("active inside P80", self.record("--transcripts", *logs, "--p80", "1")[1])
        self.assertIn("agent OUTSIDE P80", self.record("--agent-h", "1.5", "--p80", "1", rid="U")[1])

    def test_the_subagents_of_a_session_count_with_nobody_naming_them(self):
        a = self.log("s.jsonl", (0, "human"), (6, "said"))
        self.log("s/subagents/agent-1.jsonl", (30, "human"), (42, "said"))
        row, _ = self.record("--transcripts", a, os.path.join(self.d, "s", "subagents", "agent-1.jsonl"))
        self.assertEqual((row["active_h"], row["agent_h"]), ("0.3", "0.3"))

    def test_one_session_with_two_deliveries_is_cut_by_the_hour(self):
        a = self.log("a.jsonl", (0, "human"), (12, "said"), (24, "said"), (36, "said"))
        row, _ = self.record("--transcripts", a, "--since", "2026-01-01T10:12:00Z", "--until", "2026-01-01T10:24:00Z")
        self.assertEqual((row["active_h"], row["agent_h"]), ("0.2", "0.2"))

    def test_the_other_transcript_format_is_measured_too(self):
        path = os.path.join(self.d, "rollout.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            for m, p in ((0, {"type": "message", "role": "user"}), (0, {"type": "function_call"}), (30, {"type": "function_call_output"}),
                         (30, {"type": "message", "role": "assistant"}), (40, {"type": "message", "role": "user"}),
                         (46, {"type": "message", "role": "assistant"})):
                f.write(json.dumps({"timestamp": f"2026-01-01T10:{m:02d}:00Z", "type": "response_item", "payload": p}) + "\n")
        self.assertEqual(self.record("--transcripts", path)[0]["active_h"], "0.6")

    def test_an_old_file_gains_the_column_and_keeps_its_rows(self):
        history(self.d)
        os.replace(os.path.join(self.d, "history.csv"), self.h)
        row, _ = self.record("--transcripts", self.log("a.jsonl", (0, "human"), (12, "said")))
        rows = read_rows(self.h)
        self.assertEqual((len(rows), rows[0]["active_h"], rows[0]["agent_h"], row["active_h"]), (21, "", "1.0", "0.2"))

    def test_check_says_which_line_records_the_delivery(self):
        def check(rid):
            return run(REC, "--check", "--history", self.h, "--id", rid)
        code, out, _ = check("T")  # no file yet
        self.assertEqual(code, 1)
        self.assertIn("record_actual.py", out)
        self.assertIn("--transcripts", out)
        self.record("--agent-h", "2")
        self.assertEqual(check("T")[0], 1)  # typed agent hours calibrate no date
        self.record("--transcripts", self.log("a.jsonl", (0, "human"), (12, "said")), "--replace")
        self.assertEqual(check("T")[0], 0)
        self.assertEqual(check("T1")[0], 1)
        self.record("--transcripts", self.log("a.jsonl", (0, "human"), (12, "said")), rid="W#12")
        self.assertEqual((check("W")[0], check("W#1")[0]), (0, 1))
        self.assertEqual(run(REC, "--check", "--history", self.h)[0], 2)
        with open(self.h, "a", encoding="utf-8") as f:
            f.write(",".join("INF" if i == 0 else "inf" for i in range(6)) + "\n")
        self.assertEqual(check("INF")[0], 1)

    def test_an_event_of_an_unknown_shape_is_read_past(self):
        t = os.path.join(self.d, "odd.jsonl")
        with open(t, "w", encoding="utf-8") as f:
            for m in range(0, 61, 10):
                f.write(json.dumps({"type": "assistant", "timestamp": f"2026-02-01T{10 + m // 60}:{m % 60:02d}:00Z",
                                    "message": {"content": [{"type": ["a"]}]}}) + "\n")
        code, _, err = run(REC, "--history", self.h, "--id", "ODD", "--class", "bugfix", "--risk", "R1", "--transcripts", t)
        self.assertEqual(code, 0, err)

    def test_usage_errors_exit_2(self):
        base = ["--history", self.h, "--id", "X", "--risk", "R1", "--agent-h", "1"]
        ok = ["--history", self.h, "--id", "X", "--risk", "R1", "--class", "bugfix"]
        self.assertEqual(run(REC, *ok, "--agent-h", "1", "--since", "2026-01-01T10:00:00Z")[0], 2)
        self.assertEqual(run(REC, *ok, "--transcripts", self.log("a.jsonl", (0, "said"), (5, "said")), "--since", "noon")[0], 2)
        self.assertEqual(run(REC, *base)[0], 2)                                  # no class
        self.assertEqual(run(REC, *base, "--class", "weird")[0], 2)
        self.assertEqual(run(REC, "--history", self.h, "--id", "X", "--class", "bugfix", "--risk", "high",
                             "--agent-h", "1")[0], 2)
        self.assertEqual(run(REC, "--history", self.h, "--id", "X", "--class", "bugfix", "--risk", "R1")[0], 2)
        self.assertEqual(run(REC, *base, "--class", "bugfix", "--closed", "yesterday")[0], 2)
        self.assertEqual(run(REC, "--history", self.h, "--id", "X", "--class", "bugfix", "--risk", "R1",
                             "--transcripts", os.path.join(self.d, "none.jsonl"))[0], 2)

    def test_a_file_that_is_not_utf8_or_a_bad_start_exits_2_without_traceback(self):
        bad = os.path.join(self.d, "utf16.csv")
        with open(bad, "wb") as f:
            f.write("id,class,risk\nA,bugfix,R1\n".encode("utf-16"))
        it = items(self.d, [{"id": "A", "class": "bugfix", "risk": "R1", "wave": "w1"}])
        w = os.path.join(self.d, "w.csv")
        write_csv(w, WAVE_COLS, [{"id": f"w{i}", "closed": "2026-01-01", "waves": "1", "items": "3", "agents": "1",
                                  "clock_h": "9"} for i in range(3)])
        none = ["--profile", os.path.join(self.d, "none.md")]
        for args in ([EST, bad, *none], [EST, it, "--profile", bad],
                     [EST, it, "--wave-history", w, "--start", "garbage", *none],
                     [REC, "--history", bad, "--id", "X", "--class", "bugfix", "--risk", "R1", "--agent-h", "1"]):
            code, out, err = run(*args)
            self.assertEqual(code, 2, err[-300:])
            self.assertNotIn("Traceback", err)


if __name__ == "__main__":
    unittest.main()
