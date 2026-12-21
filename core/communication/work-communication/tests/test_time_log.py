"""Regression tests of scripts/time_log.py.

Run: python3 -I core/communication/work-communication/tests/test_time_log.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "time_log.py")
HEAD = "| start | end | activity | card | evidence |\n|---|---|---|---|---|\n"
GOOD = HEAD + ("| 09:00 | 10:30 | Fix of the expired-token check in repo api | TRK-12 | commit 3f2a1c0 10:24 |\n"
               "| 10:30 | 11:00 | Review of PR 41 in repo web | TRK-15 | PR 41 review 10:58 |\n")


def run(text, *args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, "-", "--json", *args], input=text,
                       capture_output=True, text=True)
    return r.returncode, (json.loads(r.stdout) if r.returncode in (0, 1) else None), r.stderr


def rules(text, *args):
    return [f["rule"] for f in run(text, *args)[1]["findings"]]


class Checks(unittest.TestCase):
    def test_good_log_renders_lines_and_exact_total(self):
        code, data, _ = run(GOOD)
        self.assertEqual(code, 0)
        self.assertEqual(data["total_minutes"], 120)
        self.assertEqual(data["lines"][0], "Fix of the expired-token check in repo api (TRK-12) 1h30")

    def test_missing_card_and_evidence_are_errors(self):
        code, data, _ = run(HEAD + "| 09:00 | 10:00 | Fix of the login redirect in repo web | | |\n")
        self.assertEqual(code, 1)
        self.assertEqual(sorted(f["rule"] for f in data["findings"]), ["missing-card", "no-evidence"])
        self.assertEqual(data["lines"], [])

    def test_allow_no_card_is_a_warning(self):
        code, data, _ = run(HEAD + "| 09:00 | 10:00 | Pairing session on the payment flow with QA | | call log 10:00 |\n",
                            "--allow-no-card")
        self.assertEqual(code, 0)
        self.assertEqual([f["severity"] for f in data["findings"]], ["warn"])

    def test_internal_work_is_refused_in_both_languages(self):
        self.assertIn("internal", rules(HEAD + "| 09:00 | 09:30 | Plan for tomorrow and own tooling | TRK-1 | note 09:30 |\n"))
        self.assertIn("internal", rules(HEAD + "| 09:00 | 09:30 | Limpeza do disco e ambiente local | TRK-1 | nota 09:30 |\n"))

    def test_client_planning_meeting_is_allowed(self):
        self.assertNotIn("internal", rules(HEAD + "| 09:00 | 10:00 | Sprint planning meeting with the client team | TRK-3 | invite 09:00 |\n"))

    def test_overlap_is_an_error_and_gap_asks_the_owner(self):
        text = HEAD + ("| 09:00 | 10:00 | Fix of the export job in repo api | TRK-1 | commit a1 09:55 |\n"
                       "| 09:45 | 10:15 | Review of PR 7 in repo web here | TRK-2 | review 10:10 |\n"
                       "| 11:00 | 11:30 | Answer to the review of PR 7 in repo web | TRK-2 | commit b2 11:25 |\n")
        code, data, _ = run(text)
        self.assertEqual(code, 1)
        r = {f["rule"]: f for f in data["findings"]}
        self.assertIn("overlap", r)
        self.assertIn("ASK OWNER", r["gap"]["message"])

    def test_evidence_without_a_time_is_an_error(self):
        # the docstring: evidence is a commit, PR, log or file WITH its time; no duration beyond it
        self.assertIn("evidence-time", rules(HEAD + "| 09:00 | 09:45 | Ajuste no resumo diário do painel | TRK-1 | relatorio.md |\n"))

    def test_evidence_time_outside_the_row_is_an_error(self):
        self.assertIn("evidence-time", rules(HEAD + "| 09:00 | 09:45 | Fix of the export job in repo api | TRK-1 | commit a1 11:20 |\n"))

    def test_evidence_file_that_does_not_exist_is_an_error(self):
        d = tempfile.mkdtemp(prefix="time-log-")
        text = HEAD + "| 09:00 | 09:45 | Ajuste no resumo diário do painel | TRK-1 | relatorio-inexistente.md 09:40 |\n"
        self.assertIn("evidence-missing", rules(text, "--root", d))
        with open(os.path.join(d, "relatorio-inexistente.md"), "w") as fh:
            fh.write("x")
        self.assertNotIn("evidence-missing", rules(text, "--root", d))

    def test_file_evidence_time_comes_from_the_file(self):
        # "no duration beyond its evidence": a typed time next to a file proves nothing; its time does
        import datetime as dt
        d = tempfile.mkdtemp(prefix="time-log-")
        f = os.path.join(d, "relatorio.md")
        with open(f, "w") as fh:
            fh.write("x")
        text = HEAD + "| 09:00 | 09:45 | Ajuste no resumo diário do painel | TRK-1 | relatorio.md 09:40 |\n"
        late = dt.datetime(2026, 12, 1, 11, 30).timestamp()
        os.utime(f, (late, late))
        self.assertIn("evidence-time", rules(text, "--root", d, "--day", "2026-12-01"))
        inside = dt.datetime(2026, 12, 1, 9, 40).timestamp()
        os.utime(f, (inside, inside))
        self.assertNotIn("evidence-time", rules(text, "--root", d, "--day", "2026-12-01"))
        self.assertIn("evidence-time", rules(text, "--root", d, "--day", "2026-12-02"))
        self.assertIn("evidence-time", rules(text, "--root", d))  # no --day: the file time cannot be read

    def test_commit_evidence_time_comes_from_the_repository(self):
        d = tempfile.mkdtemp(prefix="time-log-repo-")
        env = dict(os.environ, GIT_AUTHOR_DATE="2026-12-01T10:24:00", GIT_COMMITTER_DATE="2026-12-01T10:24:00",
                   TZ="UTC")
        g = ["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q", d], check=True)
        with open(os.path.join(d, "a.txt"), "w") as fh:
            fh.write("a")
        subprocess.run(g + ["add", "a.txt"], check=True)
        subprocess.run(g + ["commit", "-qm", "fix"], check=True, env=env)
        sha = subprocess.run(["git", "-C", d, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        typed = HEAD + f"| 09:00 | 09:45 | Fix of the export job in repo api | TRK-1 | commit {sha} 09:40 |\n"
        real = HEAD + f"| 09:00 | 10:30 | Fix of the export job in repo api | TRK-1 | commit {sha} 10:24 |\n"
        r = subprocess.run([sys.executable, "-I", SCRIPT, "-", "--json", "--repo", d, "--day", "2026-12-01"],
                           input=typed, capture_output=True, text=True, env=dict(os.environ, TZ="UTC"))
        self.assertIn("evidence-time", [f["rule"] for f in json.loads(r.stdout)["findings"]], r.stdout + r.stderr)
        r = subprocess.run([sys.executable, "-I", SCRIPT, "-", "--json", "--repo", d, "--day", "2026-12-01"],
                           input=real, capture_output=True, text=True, env=dict(os.environ, TZ="UTC"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # the commit is from 01/12: on another day, or with no day to compare, it proves no time of the log
        r = subprocess.run([sys.executable, "-I", SCRIPT, "-", "--json", "--repo", d, "--day", "2026-12-02"],
                           input=real, capture_output=True, text=True, env=dict(os.environ, TZ="UTC"))
        self.assertIn("evidence-time", [f["rule"] for f in json.loads(r.stdout)["findings"]], r.stdout)
        r = subprocess.run([sys.executable, "-I", SCRIPT, "-", "--json", "--repo", d],
                           input=real, capture_output=True, text=True, env=dict(os.environ, TZ="UTC"))
        self.assertIn("evidence-time", [f["rule"] for f in json.loads(r.stdout)["findings"]], r.stdout)

    def test_the_report_says_what_the_evidence_proves(self):
        # one event inside the row proves the work happened by then, not when it started
        code, out, err = run(GOOD)
        self.assertEqual(code, 0, err)
        self.assertIn("start", out.get("proves", ""))

    def test_bad_time_and_thin(self):
        self.assertIn("bad-time", rules(HEAD + "| 10:00 | 09:00 | Fix of the export job in repo api | TRK-1 | c 1 |\n"))
        self.assertIn("thin", rules(HEAD + "| 09:00 | 10:00 | Bug fix | TRK-1 | commit c1 09:58 |\n"))

    def test_csv_input(self):
        csv_text = ("start,end,activity,card,evidence\n"
                    "09:00,09:30,Fix of the export job in repo api,TRK-1,commit c1 09:28\n")
        self.assertEqual(run(csv_text)[0], 0)

    def test_extra_forbidden_words(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as t:
            t.write("# house words\nretro do agente\n")
        try:
            self.assertIn("internal", rules(HEAD + "| 09:00 | 09:30 | Retro do agente sobre o card | TRK-1 | nota 09:30 |\n",
                                            "--forbid", t.name))
        finally:
            os.unlink(t.name)


class CommitForms(unittest.TestCase):
    """Header: an evidence that names a commit --repo does not have is an error, however it is written."""

    @classmethod
    def setUpClass(cls):
        cls.repos = []
        for name in ("a", "b"):
            d = tempfile.mkdtemp(prefix=f"time-log-{name}-")
            env = dict(os.environ, TZ="UTC", GIT_AUTHOR_DATE="2026-12-01T10:24:00", GIT_COMMITTER_DATE="2026-12-01T10:24:00")
            subprocess.run(["git", "init", "-q", d], check=True)
            subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                            "commit", "-q", "--allow-empty", "-m", f"fix {name}"], check=True, env=env)
            sha = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            cls.repos.append((d, sha))

    def log(self, evidence, *repos):
        text = HEAD + f"| 09:00 | 10:30 | Fix of the export job in repo api | TRK-1 | {evidence} |\n"
        args = [x for r in repos for x in ("--repo", r)]
        r = subprocess.run([sys.executable, "-I", SCRIPT, "-", "--json", "--day", "2026-12-01", *args], input=text,
                           capture_output=True, text=True, env=dict(os.environ, TZ="UTC"))
        self.assertIn(r.returncode, (0, 1), r.stderr)
        return r.returncode, json.loads(r.stdout)

    FORMS = ("commit {} 10:24", "commit `{}` 10:24", "commits 09:31 and 10:18 ({})", "{} 10:24", "commit [{}] 10:24",
             "https://git.example.com/acme/api/commit/{} 10:24", "commit: {} 10:24", "PR merged 10:24, commit {}.",
             'commit "{}" 10:24', "commit '{}' 10:24", "commit <{}> 10:24", "commit={} 10:24", "commit {}: 10:24", "commit #{} 10:24",
             "api@{} 10:24", "**{}** 10:24", "_{}_ 10:24", "10:24 {}!", "commit/{} 10:24", "https://git.example.com/acme/api/pull/3/commits/{} 10:24")

    def test_an_invented_commit_is_an_error_in_every_form(self):
        for form in self.FORMS:
            code, data = self.log(form.format("deadbe1"), self.repos[0][0])
            self.assertEqual((code, [f["rule"] for f in data["findings"]]), (1, ["evidence-missing"]), form)

    def test_a_real_commit_passes_in_every_form(self):
        d, sha = self.repos[0]
        for form in self.FORMS:
            code, data = self.log(form.format(sha), d)
            self.assertEqual((code, data["findings"]), (0, []), form)

    def test_a_day_over_two_repositories(self):
        (a, _), (b, sha) = self.repos
        self.assertEqual(self.log(f"commit {sha} 10:24", a, b)[0], 0)
        self.assertEqual(self.log(f"commit {sha} 10:24", a)[0], 1)

    def test_a_build_id_is_not_read_as_a_commit(self):
        for e in ("build 3f2a1c0 10:24", "trace 4bf92f3577b34da6 10:24", "run `3f2a1c0` 10:24", "deploy 20261201a 10:24",
                  "id 3f2a1c0e-77b3-4da6-a3ce-929d0e0e4736 10:24", "https://ci.example.com/r/3f2a1c0 10:24"):
            self.assertEqual(self.log(e, self.repos[0][0])[1]["findings"], [], e)

    def test_both_ends_of_a_range_are_read(self):
        found = self.log("deadbe1..deadbe2 10:24", self.repos[0][0])[1]["findings"]
        self.assertEqual([f["rule"] for f in found], ["evidence-missing"] * 2)

    def test_a_file_at_the_end_of_a_sentence_is_checked(self):
        found = self.log("10:24, notes-that-do-not-exist.md.", self.repos[0][0])[1]["findings"]
        self.assertEqual([f["rule"] for f in found], ["evidence-missing"])

    def test_the_report_does_not_vouch_for_a_commit_it_did_not_read(self):
        code, data = self.log("commit `deadbe1` 10:24")
        self.assertEqual([f["rule"] for f in data["findings"]], ["evidence-unverified"])
        self.assertIn("not read", data["proves"])


class DeliveredOrWaiting(unittest.TestCase):
    """templates.md Time log: internal work is out; a screen the client received is in, whatever its name."""

    def internal(self, activity):
        return "internal" in rules(HEAD + f"| 09:00 | 09:30 | {activity} | TRK-1 | note 09:30 |\n")

    def test_a_delivered_screen_is_not_internal(self):
        for a in ("Tela da lista de espera no repositório web", "Fix of the waiting room page in repo web",
                  "Redução do tempo de espera da fila de pedidos", "Tempo de espera da fila reduzido de 9 s para 2 s", "Filtro de pedidos em espera na tela web",
                  "Lista de pedidos aguardando pagamento no painel", "Fix of the idle timeout of the session in api"):
            self.assertFalse(self.internal(a), a)

    def test_waiting_is_still_internal(self):
        for a in ("Waiting for the deploy of the api", "Meeting notes and waiting for the deploy", "Idle time between two builds today",
                  "Aguardando a revisão do PR de exportação", "Em espera do deploy da api", "Ajuste do painel, aguardando o CI",
                  "Tempo de espera do deploy em staging"):
            self.assertTrue(self.internal(a), a)


class Usage(unittest.TestCase):
    def call(self, *args, stdin=""):
        return subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True, input=stdin)

    def test_errors_exit_2_without_traceback(self):
        for args, stdin in ((["/nonexistent-skills-check/file"], ""), (["-"], "no table here"),
                            (["-", "--gap-min", "0"], GOOD), (["-", "--format", "{nope}"], GOOD),
                            (["-", "--format", "{activity.x}"], GOOD), (["-", "--format", "{activity[x]}"], GOOD),
                            (["-", "--format", "HH:MM to HH:MM <activity> (<card>)"], GOOD), (["-"], HEAD)):
            r = self.call(*args, stdin=stdin)
            self.assertEqual(r.returncode, 2, args)
            self.assertNotIn("Traceback", r.stderr)

    def test_help(self):
        r = self.call("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("usage", r.stdout.lower())


if __name__ == "__main__":
    unittest.main()
