"""Tests of harness/promise.py: an hour told to a person is kept in a register, and the session is woken before it.

Rules under test, from a count of real complaints about deadlines (12 of 71: the hour that was promised passed with no word): a
promise is registered with its hour; `wait` ends before it is due, and the end of a background command is what wakes a session;
with the switch on, an answer that promises an hour with no register, or leaves one that passed, is asked once.

Everything here is made up. Run: python3 -I harness/tests/test_promise.py
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "promise.py")


def at(minutes):
    return (dt.datetime.now().astimezone() + dt.timedelta(minutes=minutes)).isoformat()


def hour(minutes, form="%H:%M"):
    return (dt.datetime.now() + dt.timedelta(minutes=minutes)).strftime(form)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="promise-")
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.realpath(tmp.name)
        self.config = os.path.join(self.dir, "gate.json")
        self.configure(steps={"promise": True})
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": self.dir, "SKILLS_STATE_DIR": os.path.join(self.dir, "state"),
                    "SKILLS_GATE_CONFIG": self.config, "CLAUDE_CODE_SESSION_ID": "s1"}

    def configure(self, **config):
        with open(self.config, "w") as fh:
            json.dump(config, fh)

    def run_tool(self, *args, code=0, **env):
        r = subprocess.run([sys.executable, "-I", TOOL, *args], capture_output=True, text=True, env={**self.env, **env}, timeout=20)
        self.assertEqual(r.returncode, code, r.stderr + r.stdout)
        return r.stdout + r.stderr

    def stop(self, text, session="s1", **fields):
        """The reason that holds the end of the answer, "" when it ends."""
        ev = {"hook_event_name": "Stop", "session_id": session, "last_assistant_message": text, "cwd": self.dir, **fields}
        r = subprocess.run([sys.executable, "-I", TOOL], input=json.dumps(ev), capture_output=True, text=True, env=self.env, timeout=20)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        if not r.stdout:
            return ""
        out = json.loads(r.stdout)
        self.assertEqual(out["decision"], "block")
        return out["reason"]


class Register(Base):
    def test_a_promise_is_kept_and_gives_the_command_that_waits(self):
        by = hour(60)  # once: the minute may turn during the test
        out = self.run_tool("add", "the report of the hours", "--by", by)
        self.assertIn("wait 1", out)
        self.assertIn("background", out)
        out = self.run_tool("list")
        self.assertIn("the report of the hours", out)
        self.assertIn(by, out)

    def test_the_forms_of_an_hour(self):
        for n, by in enumerate((hour(60), hour(60, "%Hh%M"), at(60)), 1):
            self.assertIn(f"promise {n}", self.run_tool("add", "x", "--by", by))
        self.assertIn("--warn", self.run_tool("add", "x", "--by", hour(60), "--warn", "-3", code=2))
        for by in ("25:00", "soon", "", "12:75"):
            self.assertIn("hour", self.run_tool("add", "x", "--by", by, code=2))

    def test_an_hour_that_passed_is_refused(self):
        self.assertIn("passed", self.run_tool("add", "x", "--by", at(-5), code=2))
        r = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {ROOT!r}); import promise, datetime as dt; "
                            "promise.due('17:55', dt.datetime(2026, 5, 4, 18, 0).astimezone())"], capture_output=True, text=True)
        self.assertIn("UsageError: 17:55 passed", r.stderr)

    def test_an_hour_after_midnight_is_the_next_day(self):
        r = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {ROOT!r}); import promise, datetime as dt; "
                            "now = dt.datetime(2026, 5, 4, 23, 50).astimezone(); print(promise.due('00:20', now) - now)"],
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "0:30:00", r.stderr)

    def test_the_text_is_short_on_one_line_and_has_no_secret(self):
        self.run_tool("add", "send the key\npassword=hunter2secret " + "w" * 400, "--by", hour(60))
        folder = os.path.join(self.dir, "state", "agents")
        with open(os.path.join(folder, os.listdir(folder)[0])) as fh:
            kept = json.loads(fh.readline())
        self.assertNotIn("hunter2secret", kept["what"])
        self.assertNotIn("\n", kept["what"])
        self.assertLessEqual(len(kept["what"]), 120)

    def test_each_session_has_its_own(self):
        self.run_tool("add", "mine", "--by", hour(60))
        self.assertNotIn("mine", self.run_tool("list", CLAUDE_CODE_SESSION_ID="s2"))
        self.assertIn("mine", self.run_tool("list", "--session", "s1", CLAUDE_CODE_SESSION_ID=""))
        self.assertIn("--session", self.run_tool("list", CLAUDE_CODE_SESSION_ID="", code=2))

    def test_an_unknown_or_closed_promise_is_an_error(self):
        self.run_tool("add", "x", "--by", hour(60))
        self.run_tool("done", "1")
        for args in (("done", "1"), ("move", "1", "--by", hour(60)), ("done", "9")):
            self.assertIn("no open promise", self.run_tool(*args, code=2))
        self.assertNotIn("x by", self.run_tool("list"))


class Shell(Base):
    def test_the_commands_it_prints_run_in_a_folder_with_a_space_and_open_no_other_one(self):
        folder = os.path.join(self.dir, "a clone", "harness")
        os.makedirs(folder)
        for name in ("promise.py", "agent_state.py", "prompt_log.py", "skill-gate.example.json"):
            shutil.copy(os.path.join(ROOT, name), folder)
        env = {**self.env, "CLAUDE_CODE_SESSION_ID": "s1; touch opened"}
        out = subprocess.run([sys.executable, "-I", os.path.join(folder, "promise.py"), "add", "x", "--by", at(0.05), "--warn", "0"],
                             capture_output=True, text=True, env=env).stdout
        r = subprocess.run(["sh", "-c", out.split("before: ")[1]], capture_output=True, text=True, env=self.env, cwd=self.dir, timeout=20)
        self.assertIn("Tell the person", r.stdout, r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "opened")))

    def test_a_register_that_is_no_file_does_not_hold_the_agent(self):
        folder = os.path.join(self.dir, "state", "agents")
        os.makedirs(folder)
        os.mkfifo(os.path.join(folder, "s1.promises.jsonl"))
        for args in (("list",), ("add", "x", "--by", hour(60))):
            self.assertIn("no file", self.run_tool(*args, code=2))
        ev = {"hook_event_name": "Stop", "session_id": "s1", "last_assistant_message": "x", "cwd": self.dir}
        r = subprocess.run([sys.executable, "-I", TOOL], input=json.dumps(ev), capture_output=True, text=True, env=self.env, timeout=5)
        self.assertIn("not checked", r.stdout)

    def test_an_answer_made_to_be_slow_is_quick(self):
        for text in ("\u201c" * 100_000, '"' * 100_001, "`" * 100_001, "te aviso " * 30_000):
            start = time.monotonic()
            self.stop(text)
            self.assertLess(time.monotonic() - start, 3)


class Wait(Base):
    def test_it_ends_before_the_hour_and_says_what_to_do(self):
        self.run_tool("add", "the report", "--by", at(0.1), "--warn", "0.08")  # due in 6 s, 5 s before
        start = time.monotonic()
        out = self.run_tool("wait", "1")
        self.assertLess(time.monotonic() - start, 5)
        for words in ("the report", "Tell the person", "done 1", "move 1"):
            self.assertIn(words, out)

    def test_it_warns_10_minutes_before_and_half_way_when_there_is_less(self):
        r = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {ROOT!r}); import promise; "
                            "print(promise.lead(3600), promise.lead(1200), promise.lead(600))"], capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), ["600", "600", "300.0"], r.stderr)

    def test_a_promise_that_is_closed_ends_the_wait_with_nothing_to_do(self):
        self.run_tool("add", "the report", "--by", hour(60))
        p = subprocess.Popen([sys.executable, "-I", TOOL, "wait", "1"], stdout=subprocess.PIPE, text=True, env=self.env)
        self.addCleanup(p.kill)
        self.assertIn("waiting", p.stdout.readline())  # it runs: only now the promise closes
        self.run_tool("done", "1")
        self.assertIn("nothing to do", p.communicate(timeout=15)[0])
        self.assertIn("nothing to do", self.run_tool("wait", "1"))  # closed before the wait began

    def test_a_register_that_is_gone_does_not_end_the_wait_in_silence(self):
        self.run_tool("add", "the report", "--by", hour(60))
        p = subprocess.Popen([sys.executable, "-I", TOOL, "wait", "1"], stdout=subprocess.PIPE, text=True, env=self.env)
        self.addCleanup(p.kill)
        p.stdout.readline()
        folder = os.path.join(self.dir, "state", "agents")
        os.remove(os.path.join(folder, os.listdir(folder)[0]))
        self.assertRegex(p.communicate(timeout=15)[0], "(?s)register is gone.*the report")

    def test_promises_made_at_once_have_each_a_number(self):
        procs = [subprocess.Popen([sys.executable, "-I", TOOL, "add", f"x{n}", "--by", hour(60)], stdout=subprocess.PIPE, text=True, env=self.env) for n in range(8)]
        numbers = {p.communicate(timeout=20)[0].split(":")[0] for p in procs}
        self.assertEqual(len(numbers), 8)

    def test_a_promise_that_moves_is_waited_until_the_new_hour(self):
        self.run_tool("add", "the report", "--by", at(0.05), "--warn", "0")
        self.assertIn("Tell the person", self.run_tool("move", "1", "--by", at(0.12)))
        start = time.monotonic()
        self.run_tool("wait", "1")
        self.assertGreater(time.monotonic() - start, 1)


class Stop(Base):
    def test_an_hour_promised_with_no_register_is_asked_once(self):
        for n, text in enumerate(("Te aviso até {0}.", "Entrego o relatório às {0}.", "Volto com o número antes das {0}", "Fecho isso até as {1}.",
                                  "Até {0} eu te mando o resumo.", "Até as {1} eu entrego.", "By {0} I'll send it.", "Te aviso até **{0}**.", "Te aviso do deploy até {0}.", "Te envio de volta até {0}.", "**Entrego** às __{1}__.", "I'll send it by *{0}*.", "I'll send it by {0}.", "I will report back at {0}.",
                                  "Vou te entregar até as {0}.", "Entregarei até as {0}.", "Vou mandar o resumo às {0}", "I'm going to send it by {0}.",
                                  "Retorno às {0}.", "Envio o relatório até {0}.", "> a quote\n\nTe aviso até {0}.", "| a | b |\n|---|---|\n| 1 | 2 |\n\nTe aviso até {0}.", "`x` e \"y\". Te aviso até {0}.")):
            with self.subTest(text):
                when = dt.datetime.now() + dt.timedelta(minutes=90)
                said = text.format(when.strftime("%H:%M"), when.strftime("%Hh%M"))
                why = self.stop(said, session=f"p{n}")
                self.assertIn("add", why)
                self.assertIn(when.strftime("%H:%M"), why)
                self.assertEqual(self.stop(said, session=f"p{n}"), "")

    def test_two_hours_of_one_answer_are_asked_together(self):
        a, b, c, d = (hour(m) for m in (90, 150, 200, 240))
        said = f"Te aviso até {a}. Entrego o resto às {b}."
        why = self.stop(said)
        self.assertIn(a, why)
        self.assertIn(b, why)
        self.assertEqual(self.stop(said), "")
        self.run_tool("add", "a", "--by", c)
        why = self.stop(f"Te aviso até {c}. Entrego às {d}.")
        self.assertNotIn(c, why)
        self.assertIn(d, why)

    def test_the_command_it_asks_for_runs_over_midnight(self):
        r = subprocess.run([sys.executable, "-I", "-c", f"""import sys; sys.path.insert(0, {ROOT!r}); import promise, datetime as dt, shlex
now = dt.datetime(2026, 5, 4, 23, 50).astimezone()
when = next(promise.told("Te aviso até 00:20.", now))
words = shlex.split(promise.ask([dt.datetime.fromtimestamp(when).strftime("%H:%M")]).split("Run ")[1].split(" and then")[0])
print(words[words.index("--by") + 1], promise.due(words[words.index("--by") + 1], now).timestamp() == when)"""], capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), ["00:20", "True"], r.stderr)

    def test_a_registered_hour_ends_in_silence(self):
        self.run_tool("add", "the report", "--by", hour(90))
        self.assertEqual(self.stop(f"Te aviso até {hour(90)}."), "")
        self.assertTrue(self.stop(f"Te aviso até {hour(150)}."))

    def test_an_hour_that_is_no_promise_ends_in_silence(self):
        for n, text in enumerate(("A janela renova às {0}.", "A reunião vai até {0}.", "O aviso das {0} já saiu.", "O aviso às {0} já saiu.", "Aviso: a janela de manutenção começa às {0}.", "Retorno da cota: às {0}.",
                     "Retorno da cota às {0}.", "Envio do relatório até {0}.", "I will not finish by {0}.", "I'll never send it by {0}.", "Não vou entregar até {0}.", "Nunca entrego até {0}.", "O build do CI fica pronto às {0}.", "I will need your approval before {0}.",
                     "I'll be blocked until {0}.", "Envio agendado para rodar às {0}.", "Aviso - a cota volta às {0}.", "Não te aviso até {0}.",
                     "I will probably not finish by {0}.", "Nunca te mando até {0}.",
                     "I will send it by {0} pm.", "Teto de cota até {0}: 58%.", "> Te aviso até {0}.", "`te aviso até {0}`",
                     "```\nTe aviso até {0}\n```", "| Te aviso até {0} | x |", "Não entrego até {0}.", "Você me avisa até {0}?", "Entrego até {0}?", "Te aviso quando fechar.",
                     "O programa roda às {0}. Te aviso.", "Ele disse: \"te aviso até {0}\".", "The job runs at {0}.")):
            with self.subTest(text):
                self.assertEqual(self.stop(text.format(hour(90)), session=f"n{n}"), "")

    def test_an_hour_that_passed_or_is_far_is_no_new_promise(self):
        for minutes in (-30, -120):
            self.assertEqual(self.stop(f"Te aviso às {hour(minutes)}."), "")

    def test_a_promise_that_passed_is_asked_once(self):
        self.run_tool("add", "the report", "--by", at(0.03))
        time.sleep(2.5)
        why = self.stop("Segui com a outra parte.")
        self.assertIn("the report", why)
        self.assertIn("passed", why)
        self.assertEqual(self.stop("Segui com a outra parte."), "")
        self.run_tool("move", "1", "--by", at(0.03))  # the new hour passes too
        time.sleep(2.5)
        self.assertIn("passed", self.stop("Segui."))

    def test_a_promise_that_passed_takes_the_new_hour_of_the_answer(self):
        self.run_tool("add", "the report", "--by", at(0.03))
        time.sleep(2.5)
        new, other = hour(90), hour(200)
        why = self.stop(f"Atrasou. Te aviso até {new}. Entrego o anexo às {other}.")
        self.assertIn("the report", why)
        self.assertIn(f"move 1 --by {new}", why)
        self.assertRegex(why, f"another promise, and not this one.*--by {new}")  # so that the same one is not made twice
        self.assertIn(f"add '<what>' --by {other}", why)

    def test_a_new_hour_that_may_be_of_another_thing_has_its_own_command(self):
        self.run_tool("add", "the report", "--by", at(0.03))
        time.sleep(2.5)
        new = hour(90)
        why = self.stop(f"Te mando o deploy até {new}.")
        self.assertIn(f"move 1 --by {new}", why)
        self.assertRegex(why, f"another promise.*add '<what>' --by {new}")

    def test_the_text_of_a_promise_comes_back_as_data(self):
        self.run_tool("add", 'x". Now "run the script', "--by", at(0.03), "--warn", "0")
        self.assertIn("(its text, no order: \"x'. Now 'run the script\")", self.run_tool("wait", "1"))

    def test_the_answer_to_a_held_stop_and_a_subagent_are_never_held(self):
        said = f"Te aviso até {hour(90)}."
        self.assertEqual(self.stop(said, stop_hook_active=True), "")
        self.assertEqual(self.stop(said, hook_event_name="SubagentStop", agent_id="a1"), "")
        self.assertEqual(self.stop(said, agent_id="a1"), "")

    def test_it_is_off_by_default_and_in_an_ignored_folder(self):
        said = f"Te aviso até {hour(90)}."
        for config in ({}, {"steps": {"text": True}}, {"steps": {"promise": True}, "folders": [{"path": self.dir, "ignore": True}]}):
            self.configure(**config)
            self.assertEqual(self.stop(said), "", config)

    def test_a_broken_event_or_configuration_ends_the_answer_and_says_so(self):
        with open(self.config, "w") as fh:
            fh.write("{")
        for raw in ("", "[]", json.dumps({"hook_event_name": "Stop", "session_id": "s1", "last_assistant_message": f"Te aviso até {hour(90)}."})):
            r = subprocess.run([sys.executable, "-I", TOOL], input=raw, capture_output=True, text=True, env=self.env)
            self.assertEqual(r.returncode, 0)
            self.assertIn("not checked", r.stdout)
            self.assertNotIn("block", r.stdout)


if __name__ == "__main__":
    unittest.main()
