#!/usr/bin/env python3
"""quote.py: the date told to a person about one card or one review (plan-and-execute Step 2).

Every refusal exits 3 with the question to answer, a usage error exits 2 with no traceback, and a quote is at
most 3 lines: work, slack with its reason, date with its time zone. No network, no real history.

Run: python3 -I core/workflow/plan-and-execute/tests/test_quote.py
"""
import csv
import json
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
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.test", "GIT_CONFIG_GLOBAL": os.devnull}


class Quote(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="quote-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.env = dict(os.environ, SKILLS_STATE_DIR=os.path.join(self.d, "state"), **GIT_ENV)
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
        r = subprocess.run([sys.executable, "-I", SCRIPT, "--profile", self.prof, *a], capture_output=True, text=True,
                           env=self.env, cwd=self.d)
        self.assertNotIn("Traceback", r.stdout + r.stderr)
        return r.returncode, r.stdout, r.stderr

    def quote(self, *a, drop=(), **over):
        """A whole valid call (no history), with options replaced (`needed_by="..."`) or left out (`drop`)."""
        o = {"needed_by": "none", "senior": "8", "work": "0:20-0:28", "wait": "ok=2", "branch": "none", "check": "none", "start": START, **over}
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
        self.assertIn("3h15 (CI 0h15, ok 2h00, review 1h00)", slack)
        self.assertIn("nenhuma espera", self.good(wait="none")[1])
        self.refused("--wait", drop=("wait",))

    def test_an_ok_with_no_number_takes_the_wait_of_the_profile(self):
        self.assertIn("(ok 7h00)", self.good(wait="ok")[1])
        self.profile("pt-BR", "estimates:\n  wait_per_owner_ok_h: 3\n")
        self.assertIn("(ok 3h00)", self.good(wait="ok")[1])

    def test_with_no_work_hours_people_answer_in_office_hours_and_the_line_says_so(self):
        say = self.good(start="2026-03-04T19:00", work="1-2", wait="review=3")[2]
        self.assertIn("05/03/2026 12:00", say)
        self.assertIn("09:00-18:00", say)
        self.assertNotIn("09:00-18:00", self.good(wait="none")[2])
        self.profile("pt-BR", '  work_hours: "daily 00:00-24:00"\n')
        say = self.good(start="2026-03-04T19:00", work="1-2", wait="review=3")[2]
        self.assertIn("05/03/2026 00:00", say)
        self.assertNotIn("09:00-18:00", say)

    def test_a_wait_nobody_measured_is_asked_never_zero(self):
        args = ("--class", "bugfix", "--history")
        blank = self.history(human_wait_h="", review_wait_h="")
        self.refused("--wait", args=(*args, blank), drop=("work", "wait"))
        self.assertIn("(ok 2h00)", self.good(*args, blank, drop=("work",))[1])
        rows = [{"id": f"m{i}", "closed": "2026-02-01", "class": "bugfix", "risk": "R1", "agent_h": 9, "active_h": 2, "human_wait_h": 3 * (i < 5) or "",
                 "review_wait_h": 0 if i < 5 else ""} for i in range(20)]
        self.assertIn("Folga: 3h00 (ok)", self.good(*args, self.table("part.csv", COLS, rows), drop=("work", "wait"))[1])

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
        work, slack, say = self.good("--history", h, "--class", "bugfix", drop=("work", "wait"))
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

    # ---- did the base move?

    def git(self, repo, *a):
        r = subprocess.run(["git", "-C", os.path.join(self.d, repo), *a], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, f"git {a}: {r.stderr}")
        return r.stdout.strip()

    def commit(self, repo, text, *files):
        for name in files:
            with open(os.path.join(self.d, repo, name), "w", encoding="utf-8") as f:
                f.write(text)
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", "x")

    def branch(self, name="api"):
        """A worktree with a branch that changed a, b and c. Returns the value of --branch."""
        self.git(".", "init", "-q", "--bare", "-b", "main", name + ".git")
        self.git(".", "clone", "-q", name + ".git", name + "-team")
        self.commit(name + "-team", f"{name} one\n", "a", "b", "c", "d")
        self.git(name + "-team", "push", "-q", "origin", "HEAD:main")
        self.git(".", "clone", "-q", name + ".git", name)
        self.git(name, "checkout", "-q", "-b", "feat/x")
        self.commit(name, "ours\n", "a", "b", "c")
        return f"{os.path.join(self.d, name)}=origin/main"

    def base_moves(self, *files, name="api", fetch=True):
        self.commit(name + "-team", "theirs\n", *files)
        self.git(name + "-team", "push", "-q", "origin", "HEAD:main")
        if fetch:
            self.git(name, "fetch", "-q", "origin")

    def test_it_asks_if_the_base_moved_right_after_the_date(self):
        out = self.refused("ramo ou PR", "--branch none", drop=("branch", "senior", "work", "wait", "check"))
        self.assertEqual(out.count("?"), 1)
        self.profile("en")
        self.assertIn("branch or a PR", self.quote(drop=("branch",))[1])

    def test_each_file_in_conflict_with_the_base_is_time_of_its_own(self):
        here = self.branch()
        self.assertNotIn("base", self.good(branch=here)[1])
        self.base_moves("d")
        self.assertNotIn("base", self.good(branch=here)[1])
        self.base_moves("a", "b")
        work, slack, say = self.good(branch=here)
        self.assertIn("0h20 a 0h28", work)
        self.assertIn("3h00 (base 1h00, ok 2h00)", slack)
        self.assertIn("04/03/2026 13:30", say)
        self.profile("pt-BR", "estimates:\n  per_conflict_min: 45\n")
        self.assertIn("(base 1h30, ok 2h00)", self.good(branch=here)[1])

    def test_the_conflicts_of_every_branch_add_up(self):
        api, web = self.branch(), self.branch("web")
        self.base_moves("a")
        self.base_moves("a", "c", name="web")
        self.assertIn("(base 1h30, ok 2h00)", self.good("--branch", web, branch=api)[1])

    def test_a_base_older_than_the_remote_answers_nothing(self):
        here = self.branch()
        self.base_moves("a", fetch=False)
        self.refused("origin/main", "fetch", branch=here)

    # ---- the full check is a line of its own

    def runs(self, repo, *rows, name="pre-pr"):
        """Register of heavy_run.py: (minutes in the queue, minutes of the run, exit)."""
        folder = os.path.join(self.d, "state", "heavy")
        os.makedirs(folder, exist_ok=True)
        sha = self.git(repo, "rev-parse", "HEAD")
        with open(os.path.join(folder, "runs.jsonl"), "a", encoding="utf-8") as f:
            for queue, took, code in rows:
                f.write(json.dumps({"name": name, "commit": sha, "base": sha, "exit": code, "queued": "2026-03-01T10:00:00-03:00",
                                    "start": f"2026-03-01T{10 + queue // 60}:{queue % 60:02d}:00-03:00",
                                    "end": f"2026-03-01T{10 + (queue + took) // 60}:{(queue + took) % 60:02d}:00-03:00"}) + "\n")

    def test_the_full_check_has_to_be_said(self):
        self.refused("verificação completa", "--gate", "--check none", drop=("check",))

    def test_rounds_one_after_the_other_add_up_and_in_parallel_they_do_not(self):
        for args, check in (((), "0h20"), (("--prs", "5"), "1h40"), (("--prs", "5", "--queue", "0:05"), "1h45"),
                            (("--prs", "5", "--slots", "5"), "0h20"), (("--prs", "5", "--slots", "2"), "1h00")):
            with self.subTest(args=args):
                self.assertIn(f"(verificação {check}, ok 2h00)", self.good(*args, check="0:20")[1])

    def test_the_time_of_a_round_comes_from_the_register(self):
        here = self.branch()
        self.runs("api", (10, 20, 0), (10, 20, 0), (0, 3, 1))  # the red one says nothing about a whole round
        ask = {"branch": here, "drop": ("check",)}
        self.assertIn("(verificação 0h30, ok 2h00)", self.good("--gate", "pre-pr", **ask)[1])
        self.assertIn("(verificação 0h50, ok 2h00)", self.good("--gate", "pre-pr", "--prs", "2", **ask)[1])
        self.assertIn("(verificação 0h20, ok 2h00)", self.good("--gate", "pre-pr", "--queue", "0", **ask)[1])
        self.refused("--check", "pre-pr", args=("--gate", "pre-pr"), branch=here, check="0:05")

    def test_with_no_branch_yet_the_register_is_read_for_the_current_folder(self):
        self.branch()
        self.runs("api", (0, 20, 0))
        ask = ("--gate", "pre-pr", "--profile", self.prof, "--needed-by", "none", "--branch", "none", "--senior", "8", "--work",
               "0:20-0:28", "--wait", "none", "--start", START)
        for folder, code in (("api", 0), ("state", 2)):
            r = subprocess.run([sys.executable, "-I", SCRIPT, *ask], capture_output=True, text=True, env=self.env,
                               cwd=os.path.join(self.d, folder))
            self.assertEqual((r.returncode, "verificação 0h20" in r.stdout), (code, code == 0), r.stdout + r.stderr)

    def test_more_branches_than_prs_or_a_wrong_time_per_conflict_is_a_usage_error(self):
        api, web = self.branch(), self.branch("web")
        self.assertEqual(self.quote("--branch", web, "--prs", "1", branch=api)[0], 2)
        self.assertEqual(self.quote("--branch", api, branch=api)[0], 2)
        self.profile("pt-BR", "estimates:\n  per_conflict_min: soon\n")
        self.assertEqual(self.quote(branch=api)[0], 2)

    def test_a_round_of_another_repository_or_gate_is_no_measure(self):
        api, _ = self.branch(), self.branch("web")
        self.runs("web", (0, 50, 0))
        self.runs("api", (0, 50, 0), name="lint")
        self.refused("--check", "pre-pr", args=("--gate", "pre-pr"), branch=api, drop=("check",))
        self.assertIn("(verificação 0h20, ok 2h00)", self.good("--gate", "pre-pr", branch=api, check="0:20")[1])

    def test_each_repository_has_the_time_of_its_own_round(self):
        api, web = self.branch(), self.branch("web")
        self.runs("web", (0, 50, 0))
        self.runs("api", (0, 10, 0))
        self.assertIn("(verificação 1h00, ok 2h00)", self.good("--branch", web, "--gate", "pre-pr", branch=api, drop=("check",))[1])

    def test_base_and_check_add_to_what_the_history_says(self):
        here = self.branch()
        self.base_moves("a")
        slack = self.good("--history", self.history(), "--class", "bugfix", drop=("work", "wait"), branch=here, check="0:20")[1]
        self.assertIn("3h50 (base 0h30, verificação 0h20; ok, review e CI 3h00)", slack)

    def test_case_a_a_rule_lock_dropped_in_an_api_and_a_panel_with_five_prs(self):
        """Measured on a real delivery: 30 min of work, 1h45 of full checks (one per PR, with the queue), 32 min of CI and
        4 min for an OK; the base moved under it."""
        api, web = self.branch(), self.branch("web")
        self.base_moves("a")
        self.base_moves("a", name="web")
        work, slack, say = self.good(
            "--branch", web, "--prs", "5", "--queue", "0:05", "--wait", "ci=0:32", "--wait", "review=1", work="0:20-0:30",
            wait="ok=0:04", branch=api, check="0:20")
        self.assertIn("0h20 a 0h30", work)
        self.assertIn("4h21 (base 1h00, verificação 1h45, CI 0h32, ok 0h04, review 1h00). Total: 4h51", slack)
        self.assertIn("04/03/2026 15:00", say)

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
        self.assertEqual(got["bugfix"], ["7", "25%", "1/2", "1/2"])  # 1 h told for the 2 h one (50%), then 1 h for 1 h (0%)
        self.assertEqual(got["release"], ["4", "sem calibração", "-", "-"])
        self.assertEqual(got["study"], ["0", "sem calibração", "-", "-"])
        self.assertEqual(got["integration"], ["5", "nenhuma previsão conferida", "0/0", "0/0"])

    def test_a_history_the_profile_names_and_nobody_wrote_yet_is_no_history(self):
        self.profile("pt-BR", f'estimates:\n  history: "{self.d}/new.csv"\n')
        self.assertIn("sem calibração", self.good("--class", "bugfix")[0])

    def test_every_delivery_of_the_class_counts_whatever_its_age_or_risk(self):
        """On a real history (365 deliveries) the whole class held the P90 more often than its last 10, and than its risk."""
        rows = [{"id": i, "closed": f"2024-01-{i % 28 + 1:02d}", "class": "bugfix", "risk": "R3", "agent_h": 20, "active_h": 20,
                 "human_wait_h": 0, "review_wait_h": 0}
                for i in range(40)]
        rows += [{"id": f"n{i}", "closed": f"2026-01-{i + 1:02d}", "class": "bugfix", "risk": "R1", "agent_h": 1, "active_h": 1}
                 for i in range(10)]
        work = self.good("--history", self.table("h.csv", COLS, rows), "--class", "bugfix", drop=("work", "wait"), senior="20")[0]
        self.assertIn("20h00", work)
        self.assertIn("50 entregas", work)

    def test_few_rows_or_another_class_are_no_calibration(self):
        for args in (("--history", self.history(4, "few.csv"), "--class", "bugfix"), ("--history", self.history(9), "--class", "release")):
            self.assertIn("sem calibração", self.good(*args)[0])

    def test_the_profile_chooses_the_promised_number(self):
        rows = [{"id": i, "closed": "2026-01-01", "class": "bugfix", "risk": "R1", "agent_h": 99, "active_h": i + 1,
                 "human_wait_h": 0, "review_wait_h": 0} for i in range(11)]
        args = ("--history", self.table("h.csv", COLS, rows), "--class", "bugfix")
        work, _, say = self.good(*args, drop=("work", "wait"), senior="20")
        self.assertIn("6h00 a 10h00", work)
        self.assertIn("04/03/2026 20:00", say)  # nothing in the profile: P90
        self.profile("pt-BR", "estimates:\n  quote: P80\n")
        self.assertIn("04/03/2026 19:00", self.good(*args, drop=("work", "wait"), senior="20")[2])
        self.profile("pt-BR", "estimates:\n  quote: P50\n")
        self.assertIn("04/03/2026 16:00", self.good(*args, drop=("work", "wait"), senior="20")[2])

    # ---- usage

    def test_bad_input_exits_2_with_one_line(self):
        typo = self.history(name="typo.csv", human_wait_h="3h")
        text = os.path.join(self.d, "latin.csv")
        with open(text, "wb") as f:
            f.write(b"id;\xff\xfe\n")
        for a, over in ((("--history", os.path.join(self.d, "none.csv"), "--class", "bugfix"), {}),
                        (("--history", text, "--class", "bugfix"), {}), (("--history", self.d, "--class", "bugfix"), {}),
                        (("--history", self.history()), {}), (("--class", "nope"), {}), 
                        ((), {"work": "3-1"}), ((), {"work": "0-1"}), ((), {"work": "abc"}), ((), {"work": "nan-inf"}),
                        ((), {"work": "1-99999999"}), ((), {"wait": "ok=-1"}), ((), {"wait": "lunch=1"}),
                        ((), {"wait": "review"}), (("--wait", "none"), {}), (("--wait", "ok=1"), {}), ((), {"senior": "0"}),
                        ((), {"senior": "x"}), ((), {"needed_by": "tomorrow"}), ((), {"needed_by": "2026-03-06"}), (("--history", typo, "--class", "bugfix"), {}),
                        (("--agent-hours", "daily 20:00-32:00"), {}), ((), {"senior": "1", "why": "uma frase\rcom duas linhas"}), ((), {"start": "soon"}),
                        (("--time-zone", "Mars/Base"), {}), (("--time-zone", "../x"), {}), (("--work-hours", "9 to 5"), {}),
                        (("--lang", "xx"), {}), (("--precision",), {}), (("--senior", "3"), {}), (("--nope",), {}), ((), {"branch": "here"}),
                        ((), {"branch": os.path.join(self.d, "nowhere") + "=origin/main"}), (("--branch", "none"), {}),
                        (("--prs", "0"), {}), (("--prs", "x"), {}), (("--slots", "0"), {}), ((), {"check": "soon"}),
                        (("--queue", "-1"), {"check": "1"}), (("--gate", " "), {"check": "1"})):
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
