#!/usr/bin/env python3
"""quote.py: the date told to a person about one card or one review (plan-and-execute Step 2).

Every refusal exits 3 with the question to answer, a usage error exits 2 with no traceback, and a quote is at
most 3 lines: work, slack with its reason, date with its time zone. No network, no real history.

Run: python3 -I core/workflow/plan-and-execute/tests/test_quote.py
"""
import csv
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.dirname(SKILL)
SCRIPT = os.path.join(SKILL, "scripts", "quote.py")
COLS = ["id", "closed", "class", "risk", "active_h", "agent_h", "clock_h", "human_wait_h", "review_wait_h", "ci_wait_h"]
RECORD = os.path.join(SKILL, "scripts", "record_actual.py")
START = "2026-03-04T10:00"  # a Wednesday


class Quote(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="quote-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.profile("pt-BR")

    def profile(self, language="", more=""):
        self.prof = os.path.join(self.d, "profile.md")
        with open(self.prof, "w", encoding="utf-8") as f:
            f.write(f'```yaml\nstatus:\n  language: "{language}"\noutput:\n  time_zone: "America/Sao_Paulo"\n{more}```\n')

    def table(self, name, cols, rows):
        path = os.path.join(self.d, name)
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
        return path

    def history(self, n=10, name="history.csv", **more):
        return self.table(name, COLS, [dict({
            "id": f"T{i}", "closed": f"2026-01-{i + 1:02d}", "class": "bugfix", "risk": "R1", "active_h": 2, "agent_h": 9,
            "clock_h": 50, "human_wait_h": 2, "review_wait_h": 1}, **more) for i in range(n)])

    def call(self, *a):
        r = subprocess.run([sys.executable, "-I", SCRIPT, "--profile", self.prof, *a], capture_output=True, text=True)
        self.assertNotIn("Traceback", r.stdout + r.stderr)
        return r.returncode, r.stdout, r.stderr

    def quote(self, *a, drop=(), **over):
        """A whole valid call (no history), with options replaced (`needed_by="..."`) or left out (`drop`)."""
        o = {"needed_by": "none", "senior": "8", "work": "0:20-0:28", "wait": "ok=2", "start": START, **over}
        return self.call(*[x for k, v in o.items() if k not in drop for x in ("--" + k.replace("_", "-"), v)], *a)

    def good(self, *a, **k):
        code, out, err = self.quote(*a, **k)
        self.assertEqual(code, 0, out + err)
        lines = out.strip().splitlines()
        self.assertLessEqual(len(lines), 3, out)
        return lines

    def refused(self, *words, args=(), **k):
        code, out, err = self.quote(*args, **k)
        self.assertEqual(code, 3, out + err)
        for w in words:
            self.assertIn(w, out)
        self.assertNotRegex(out, r"\d\d:\d\d \(")  # no date goes out with a refusal
        return out

    # ---- the date of the other side comes first

    def test_with_no_date_of_the_other_side_it_prints_that_question_before_any_other(self):
        code, out, _ = self.call()
        self.assertEqual(code, 3)
        self.assertIn("Qual data importa para o outro lado", out)
        self.assertIn("homologação", out)
        self.assertIn("--needed-by none", out)
        self.assertEqual(out.count("?"), 1)

    def test_no_date_is_an_answer_only_when_it_is_said(self):
        self.refused("Qual data importa", drop=("needed_by",))
        self.assertIn("04/03/2026 12:30 (America/Sao_Paulo)", self.good(needed_by="none")[2])

    # ---- the three lines

    def test_case_b_one_line_of_production_config_keeps_work_and_wait_apart(self):
        """Measured on a real delivery: 2h28 from the request to the open PR, about 2 h of them waiting for an OK."""
        work, slack, say = self.good(senior="0.5", why="duas horas são espera de um ok de produção")
        self.assertIn("0h20 a 0h28", work)
        self.assertNotIn("2h", work)
        self.assertIn("2h00 (ok 2h00)", slack)
        self.assertIn("2h28", slack)
        self.assertIn("duas horas são espera de um ok de produção", slack)
        self.assertIn("04/03/2026 12:30 (America/Sao_Paulo)", say)

    def test_the_language_is_the_one_of_the_profile_and_english_without_one(self):
        self.assertTrue(self.good()[0].startswith("Trabalho:"))
        for language in ("en, short sentences", ""):
            self.profile(language)
            work, slack, say = self.good()
            self.assertTrue(work.startswith("Work:") and slack.startswith("Slack:"), work + slack)
            self.assertIn("2026-03-04 12:30 (America/Sao_Paulo)", say)
        self.assertIn("Which date matters to the other side", self.call()[1])

    def test_each_wait_is_named_and_none_has_to_be_said(self):
        slack = self.good("--wait", "review=1", "--wait", "ci=0:15")[1]
        self.assertIn("3h15 (ok 2h00, review 1h00, CI 0h15)", slack)
        self.assertIn("nenhuma espera", self.good(wait="none")[1])
        self.refused("--wait", drop=("wait",))

    def test_an_ok_with_no_number_takes_the_wait_of_the_profile(self):
        self.assertIn("(ok 7h00)", self.good(wait="ok")[1])
        self.profile("pt-BR", "estimates:\n  wait_per_owner_ok_h: 3\n")
        self.assertIn("(ok 3h00)", self.good(wait="ok")[1])

    def test_agents_work_at_night_and_people_answer_in_the_work_window(self):
        self.profile("pt-BR", '  work_hours: "Mon-Fri 09:00-18:00"\n')
        say = self.good(start="2026-03-06T17:00", work="2-3", wait="ok=1")[2]  # Friday: work ends at 20:00
        self.assertIn("09/03/2026 10:00", say)

    def test_the_time_zone_is_always_known(self):
        with open(self.prof, "w", encoding="utf-8") as f:
            f.write("nothing\n")
        code, _, err = self.quote()
        self.assertEqual(code, 2)
        self.assertIn("time zone", err)
        self.assertIn("(Europe/Lisbon)", self.good("--time-zone", "Europe/Lisbon")[2])

    # ---- the sanity lock

    def test_a_total_above_the_senior_needs_its_reason(self):
        out = self.refused("2h28", "1h00", "--why", "corte", senior="1")
        self.assertNotIn("Trabalho:", out)
        self.assertIn("espera de um ok", self.good(senior="1", why="a espera de um ok domina o prazo")[1])
        self.refused("sênior", drop=("senior",))

    def test_a_total_inside_the_senior_hours_needs_no_reason(self):
        self.assertNotIn("sênior", " ".join(self.good(senior="2h28")))

    def test_the_reason_is_one_sentence(self):
        for why in ("", "porque sim", "uma frase longa aqui. E outra frase depois", "duas linhas\nno mesmo texto"):
            code, out, err = self.quote(senior="1", why=why)
            self.assertEqual((code, out), (2, ""), why)
            self.assertIn("--why", err)

    # ---- the limit of the other side

    def test_the_date_told_is_the_one_of_the_account_never_the_limit(self):
        say = self.good(needed_by="2026-03-10T18:00")[2]
        self.assertIn("04/03/2026 12:30", say)
        self.assertNotIn("10/03", say)

    def test_past_the_limit_it_says_so_with_the_possible_cut(self):
        self.refused("04/03/2026 11:00", "1h30", "--cut", needed_by="2026-03-04T11:00")
        say = self.good("--needed-for", "homologação", "--cut", "deixar o painel para outro PR",
                        needed_by="2026-03-04T11:00")[2]
        for w in ("04/03/2026 12:30", "1h30", "homologação", "04/03/2026 11:00", "deixar o painel para outro PR"):
            self.assertIn(w, say)

    # ---- where the number comes from

    def test_with_no_history_the_range_is_declared_as_not_calibrated(self):
        self.assertIn("sem calibração", self.good()[0])
        self.refused("--work", drop=("work",))

    def test_the_number_comes_from_the_history_of_the_class(self):
        h = self.history()
        work, slack, say = self.good("--history", h, "--class", "bugfix", "--risk", "R1", drop=("work", "wait"))
        self.assertIn("2h00", work)
        self.assertIn("10", work)
        self.assertNotIn("sem calibração", work)
        self.assertIn("3h00 (ok, review e CI)", slack)
        self.assertIn("04/03/2026 15:00", say)

    def test_a_typed_range_never_replaces_the_history(self):
        self.refused("--work", "10", args=("--history", self.history(), "--class", "bugfix"))

    def test_the_total_is_a_quantile_of_the_deliveries_never_a_sum_of_high_ends(self):
        """Half worked 6 h and waited 0, half worked 2 h and waited 4 h: every one took 6 h."""
        rows = [{"id": i, "closed": "2026-01-01", "class": "bugfix", "risk": "R1", "agent_h": 6, "active_h": 6 - i % 2 * 4,
                 "human_wait_h": i % 2 * 4, "review_wait_h": 0} for i in range(10)]
        _, slack, say = self.good("--history", self.table("h.csv", COLS, rows), "--class", "bugfix", drop=("work", "wait"))
        self.assertIn("04/03/2026 16:00", say)
        self.assertIn("0h00", slack)

    def test_neither_the_sum_of_the_agents_nor_the_clock_becomes_a_date(self):
        """An old file, with agent_h and clock_h and no active_h, is read and calibrates nothing."""
        old = self.table("old.csv", [c for c in COLS if c not in ("active_h", "ci_wait_h")], [
            {"id": i, "closed": "2026-01-01", "class": "bugfix", "risk": "R1", "agent_h": 9, "clock_h": 50} for i in range(9)])
        args = ("--history", old, "--class", "bugfix")
        self.assertIn("active_h", self.refused("--work", args=args, drop=("work", "wait")))
        self.assertIn("sem calibração", self.good(*args)[0])

    def test_waits_of_people_use_the_work_window_and_the_ci_does_not(self):
        self.profile("pt-BR", '  work_hours: "Mon-Fri 09:00-18:00"\n')
        args = ("--class", "bugfix", "--history")
        late = {"drop": ("work", "wait"), "start": "2026-03-04T17:00"}
        self.assertIn("05/03/2026 12:00", self.good(*args, self.history(), **late)[2])
        ci = self.history(human_wait_h=0, review_wait_h=0, ci_wait_h=3)
        lines = self.good(*args, ci, **late)
        self.assertIn("(CI)", lines[1])
        self.assertIn("04/03/2026 22:00", lines[2])

    def test_the_agents_have_a_window_only_when_the_profile_says_so(self):
        self.profile("pt-BR", '  agent_hours: "daily 08:00-20:00"\n')
        self.assertIn("05/03/2026 09:00", self.good(start="2026-03-04T19:00", work="2-2", wait="none")[2])

    def test_a_delivery_that_closed_corrects_the_next_quote(self):
        h = self.history(4)
        ask = ("--history", h, "--class", "bugfix")
        self.assertIn("sem calibração", self.good(*ask)[0])
        t = os.path.join(self.d, "t.jsonl")
        with open(t, "w", encoding="utf-8") as f:
            for m in range(0, 121, 10):
                f.write('{"type": "assistant", "timestamp": "2026-02-01T%02d:%02d:00Z"}\n' % (10 + m // 60, m % 60))
        r = subprocess.run([sys.executable, "-I", RECORD, "--history", h, "--id", "T9", "--class", "bugfix", "--risk", "R1",
                            "--transcripts", t, "--human-wait-h", "2", "--review-wait-h", "1"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("(5 entregas", self.good(*ask, drop=("work", "wait"))[0])

    # ---- the precision is a number

    def precision(self, path):
        code, out, err = self.call("--precision", "--history", path)
        self.assertEqual(code, 0, err)
        return {x.split("|")[1].strip(): [c.strip() for c in x.split("|")[2:-1]] for x in out.splitlines() if x.startswith("| ")}

    def test_precision_per_class_counts_each_delivery_against_the_older_ones(self):
        rows = [{"id": f"b{i}", "closed": f"2026-01-{i + 1:02d}", "class": "bugfix", "risk": "R1", "agent_h": 9,
                 "active_h": h} for i, h in enumerate([1, 1, 1, 1, 1, 2, 1])]
        rows += [{"id": f"r{i}", "closed": "2026-01-01", "class": "release", "risk": "R1", "agent_h": 9, "active_h": 1}
                 for i in range(4)]
        rows += [{"id": f"s{i}", "closed": "2026-01-01", "class": "study", "risk": "R1", "agent_h": 9} for i in range(8)]
        rows += [{"id": f"i{i}", "closed": "2026-01-01", "class": "integration", "risk": "R1", "agent_h": 9, "active_h": 1}
                 for i in range(5)]
        got = self.precision(self.table("p.csv", COLS, rows[::-1]))
        self.assertEqual(got["bugfix"], ["7", "25%", "1/2"])  # 1 h told for the 2 h one (50%), then 1 h for 1 h (0%)
        self.assertEqual(got["release"], ["4", "sem calibração", "-"])
        self.assertEqual(got["study"], ["0", "sem calibração", "-"])
        self.assertEqual(got["integration"], ["5", "nenhuma previsão conferida", "0/0"])

    def test_a_history_the_profile_names_and_nobody_wrote_yet_is_no_history(self):
        self.profile("pt-BR", f'estimates:\n  history: "{self.d}/new.csv"\n')
        self.assertIn("sem calibração", self.good("--class", "bugfix")[0])

    def test_the_last_deliveries_count_not_the_old_ones(self):
        rows = [{"id": i, "closed": f"2024-01-{i % 28 + 1:02d}", "class": "bugfix", "risk": "R1", "agent_h": 20, "active_h": 20}
                for i in range(40)]
        rows += [{"id": f"n{i}", "closed": f"2026-01-{i + 1:02d}", "class": "bugfix", "risk": "R1", "agent_h": 1, "active_h": 1}
                 for i in range(10)]
        work = self.good("--history", self.table("h.csv", COLS, rows), "--class", "bugfix", drop=("work", "wait"))[0]
        self.assertIn("1h00", work)
        self.assertIn("10 entregas", work)

    def test_few_rows_or_another_class_are_no_calibration(self):
        for args in (("--history", self.history(4, "few.csv"), "--class", "bugfix"), ("--history", self.history(9), "--class", "release")):
            self.assertIn("sem calibração", self.good(*args)[0])

    def test_the_profile_chooses_the_promised_number(self):
        rows = [{"id": i, "closed": "2026-01-01", "class": "bugfix", "risk": "R1", "agent_h": 99, "active_h": i + 1,
                 "human_wait_h": 0, "review_wait_h": 0} for i in range(11)]
        args = ("--history", self.table("h.csv", COLS, rows), "--class", "bugfix")
        self.assertIn("04/03/2026 19:15", self.good(*args, drop=("work", "wait"), senior="20")[2])
        self.profile("pt-BR", "estimates:\n  quote: P50\n")
        self.assertIn("04/03/2026 16:30", self.good(*args, drop=("work", "wait"), senior="20")[2])

    # ---- usage

    def test_bad_input_exits_2_with_one_line(self):
        typo = self.history(name="typo.csv", human_wait_h="3h")
        text = os.path.join(self.d, "latin.csv")
        with open(text, "wb") as f:
            f.write(b"id;\xff\xfe\n")
        for a, over in ((("--history", os.path.join(self.d, "none.csv"), "--class", "bugfix"), {}),
                        (("--history", text, "--class", "bugfix"), {}), (("--history", self.d, "--class", "bugfix"), {}),
                        (("--history", self.history()), {}), (("--class", "nope"), {}), (("--risk", "high"), {}),
                        ((), {"work": "3-1"}), ((), {"work": "0-1"}), ((), {"work": "abc"}), ((), {"work": "nan-inf"}),
                        ((), {"work": "1-99999999"}), ((), {"wait": "ok=-1"}), ((), {"wait": "lunch=1"}),
                        ((), {"wait": "review"}), (("--wait", "none"), {}), (("--wait", "ok=1"), {}), ((), {"senior": "0"}),
                        ((), {"senior": "x"}), ((), {"needed_by": "tomorrow"}), ((), {"needed_by": "2026-03-06"}), (("--history", typo, "--class", "bugfix"), {}),
                        (("--agent-hours", "daily 20:00-32:00"), {}), ((), {"senior": "1", "why": "uma frase\rcom duas linhas"}), ((), {"start": "soon"}),
                        (("--time-zone", "Mars/Base"), {}), (("--time-zone", "../x"), {}), (("--work-hours", "9 to 5"), {}),
                        (("--lang", "xx"), {}), (("--precision",), {}), (("--senior", "3"), {}), (("--nope",), {})):
            with self.subTest(a=a, over=over):
                code, out, err = self.quote(*a, **over)
                self.assertEqual((code, out), (2, ""), err)
                self.assertTrue(err.strip())

    # ---- the readers

    def test_the_skills_that_read_a_card_or_a_review_call_it_before_a_number_goes_out(self):
        for rel in ("task-intake/SKILL.md", "fast-lane/SKILL.md", "deliver-task/references/review-round.md"):
            with open(os.path.join(CORE, rel), encoding="utf-8") as f:
                self.assertEqual(len(re.findall(r"plan-and-execute/scripts/quote\.py", f.read())), 1, rel)


if __name__ == "__main__":
    unittest.main(verbosity=1)
