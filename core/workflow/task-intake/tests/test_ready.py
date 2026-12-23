#!/usr/bin/env python3
"""Tests of scripts/ready.py: a task starts when its card is clear; a doubt that changes the result is
asked, in one question.

Source of the expected values: the request of the owner (22/12, "in doubt you do not do it, you ask")
and the interface of the wave: exit 0 can start, 3 asks (prints the one question, closed options), 2 the
card is malformed; six fields (who reads or uses it, format, size, what goes in, what stays out, how to
know it is finished); a field says where its value came from or that it is not known and where the agent
looked; a point that does not change the result goes on with a default that is written down. And review 1 of PR 141, as
the conductor settled it: the card comes on the command line or in a file, and a value of the request is in its words.

Run: python3 -I core/workflow/task-intake/tests/test_ready.py
"""
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "ready.py")
REPORT = "faz o relatório das horas para o fulano"
KNOWN = {"reader": ["who approves the hours", "card"], "format": ["a table in the chat", "history"],
         "size": ["one line per day", "history"], "in": ["hours of December, by project", "card"],
         "out": ["other months", "house"], "done": ["the total matches the time sheet", "house"]}
BUTTON = {"request": "troca o texto do botão X para Y na tela Z", "reader": ["quem usa a tela Z", "request"],
          "format": ["o texto do botão X", "request"], "size": ["um texto", "request"], "in": ["X vira Y", "request"],
          "out": ["o resto da tela", "house"], "done": ["a tela Z mostra Y", "request"]}


ASKING = {**KNOWN, "request": REPORT, "format": ["a table in the chat", "card"]}  # a card with a question quotes the request it is about


def gap(*options, looked=("the request", "the last 3 reports"), **more):
    return {"looked": list(looked), "changes_result": True, "options": list(options), **more}


class Ready(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ready-")

    def run_script(self, *args, stdin=""):
        r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True, cwd=self.dir, input=stdin)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout, r.stderr

    def write(self, name, text):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as f:
            f.write(text)
        return name

    def check(self, card):
        return self.run_script("check", self.write("card.json", json.dumps(card, ensure_ascii=False)))

    def refused(self, card, *words):
        code, out, err = self.check(card)
        self.assertEqual((code, out), (2, ""), err)
        for w in words:
            self.assertIn(w, err)

    # --- the two cases of the owner ---------------------------------------------------------------
    def test_the_hours_report_stops_and_asks_the_format(self):
        options = ["three lines of text in the chat", "a .docx", "a .pdf"]
        code, out, err = self.check({**ASKING, "format": gap(*options)})
        self.assertEqual((code, err), (3, ""))
        self.assertIn(REPORT, out)
        line = next(l for l in out.splitlines() if "format" in l and options[0] in l)
        self.assertLess(line.index(options[0]), line.index(options[1]))
        self.assertLess(line.index(options[1]), line.index(options[2]))
        self.assertRegex(line, re.escape(options[0]) + r" \(recommended\)")
        self.assertEqual(line.count("recommended"), 1)

    def test_a_clear_task_passes_with_no_question_in_one_command_line(self):
        arg = json.dumps(BUTTON)
        code, out, err = self.run_script("check", arg)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("READY", out)
        self.assertNotIn("?", out)
        self.assertNotIn("a)", out)
        command = 'ready.py check ' + shlex.quote(arg)
        self.assertNotIn("\n", command)
        self.assertLess(len(command), 400)

    # --- one question -------------------------------------------------------------------------------
    def test_every_gap_goes_in_one_question(self):
        card = {**ASKING, "format": gap("text", "a .docx"), "size": gap("three lines", "one page", "all the detail"),
                "decisions": {"limit of the Pro plan": gap("15, the approved rule", "20, what the code does",
                              looked=["R-invites-4", "src/invites.py:42"], why="the rule says 15 and the code allows 20")}}
        code, out, _ = self.check(card)
        self.assertEqual(code, 3)
        points = [l for l in out.splitlines() if re.match(r"\d+\. ", l)]
        self.assertEqual([re.match(r"\d+\. ([^:(]+)", p).group(1).strip() for p in points],
                         ["format", "size", "limit of the Pro plan"])
        self.assertIn("the rule says 15 and the code allows 20", points[2])
        self.assertIn("src/invites.py:42", out)
        self.assertEqual(out.count("(recommended)"), 3)

    def test_more_than_seven_points_is_two_tasks(self):
        # task-intake Step 4: more than 7 questions, the task is two tasks
        many = {"point %d" % n: gap("yes", "no") for n in range(7)}
        self.assertEqual(self.check({**ASKING, "decisions": many})[0], 3)
        self.refused({**ASKING, "format": gap("text", "a .docx"), "decisions": many}, "8", "two tasks")

    # --- only what was looked for is asked ------------------------------------------------------------
    def test_a_question_says_where_the_agent_looked(self):
        for looked in ([], [""], ["  "], None, "the request", [3]):
            self.refused({**ASKING, "format": {**gap("text", "a .docx"), "looked": looked}}, "format", "looked")

    def test_a_question_quotes_the_request(self):
        # the request is the first place to look, so its words are always there to compare with the options
        self.refused({**KNOWN, "format": gap("text", "a .docx")}, "request", "quote")

    def test_a_point_the_card_answers_is_refused(self):
        self.write("trk-9.md", "Report of hours\n\nEntregar em DOCX, até sexta.\n")
        looked = {"looked": ["the request", "trk-9.md"]}
        self.refused({**ASKING, "format": gap("texto no chat", "docx", "pdf", **looked)}, "format", "trk-9.md:3", "docx")
        self.refused({**ASKING, "format": gap("texto no chat", "Word (.docx)", **looked)}, "trk-9.md:3")
        self.refused({**KNOWN, "request": REPORT + " em pdf", "format": gap("texto", "docx", "pdf")}, "request", "pdf")
        self.refused({**ASKING, "format": gap("texto no chat", "docx", looked=["trk-9.md:3"])}, "trk-9.md:3")
        # one line that says nothing about it; another word; a file that is not there is only a place
        self.assertEqual(self.check({**ASKING, "format": gap("texto no chat", "docx", looked=["trk-9.md:1"])})[0], 3)
        self.assertEqual(self.check({**ASKING, "format": gap("doc", "text", looked=["trk-9.md", "trk-10.md"])})[0], 3)

    def test_two_written_answers_are_a_conflict_and_a_common_word_is_no_answer(self):
        self.write("trk-9.md", "Entregar em docx.\n")
        both = {**KNOWN, "request": REPORT + " em PDF", "format": gap("pdf", "docx", looked=["trk-9.md"])}
        code, out, _ = self.check(both)
        self.assertEqual(code, 3)
        self.assertIn(REPORT + " em PDF", out)  # quoted as the owner wrote it
        yes_no = {"send it today": gap("sim", "não"), "keep the old one": gap("yes", "no")}
        self.assertEqual(self.check({**KNOWN, "request": "não mexe no resto", "decisions": yes_no})[0], 3)

    def test_a_point_with_a_value_and_a_question_is_refused(self):
        self.refused({**KNOWN, "format": {"value": "a .docx", "from": "card", **gap("text", "a .docx")}}, "format", "card")

    # --- not known, and it does not matter ----------------------------------------------------------------
    def test_a_point_that_does_not_change_the_result_goes_on_with_a_written_default(self):
        code, out, _ = self.check({**KNOWN, "size": {"looked": ["the request"], "changes_result": False, "default": "one page"}})
        self.assertEqual(code, 0)
        self.assertRegex(out, r"(?i)default.*size.*one page")
        for default in (None, "", " "):
            self.refused({**KNOWN, "size": {"looked": ["the request"], "changes_result": False, "default": default}},
                         "size", "default")

    # --- a malformed card -----------------------------------------------------------------------------------
    def test_a_malformed_field_is_refused(self):
        unsaid = {"looked": ["the request"], "options": ["a", "b"]}
        for name, field in (("no origin", ["a .docx"]), ("origin unknown", ["a .docx", "common sense"]), ("empty", ["", "card"]),
                            ("not known as a value", ["unknown", "card"]), ("not known, pt", ["não sei", "card"]), ("three items", ["text", "card", "card"]),
                            ("a placeholder", ["<format>", "card"]), ("a number", [3, "card"]), ("a text", "a .docx"),
                            ("null", None), ("changes_result not said", unsaid), ("a word", {**unsaid, "changes_result": "yes"}),
                            ("one option", gap("text")), ("four options", gap("a1", "b1", "c1", "d1")),
                            ("the same option", gap("Text", "text ")), ("an empty option", gap("text", "")),
                            ("a key with a typo", {**gap("text", "a .docx"), "optoins": []})):
            with self.subTest(name):
                self.refused({**KNOWN, "format": field}, "format")

    def test_a_missing_field_and_a_name_nobody_reads_are_refused(self):
        for name in KNOWN:
            self.refused({k: v for k, v in KNOWN.items() if k != name}, name)
        self.refused({**KNOWN, "readers": ["x", "card"]}, "readers")
        self.refused({**KNOWN, "decisions": ["limit"]}, "decisions")
        # a decision never hides one of the six fields
        self.refused({**KNOWN, "format": gap("text", "a .docx"), "decisions": {"format": ["text", "card"]}}, "decisions", "format")
        self.refused({**KNOWN, "request": ""}, "request")

    def test_the_origins_in_both_languages(self):
        for origin in ("request", "card", "code", "history", "memory", "house", "answer", "pedido", "código",
                       "histórico", "memória", "padrão da casa", "resposta", "Pedido"):
            self.assertEqual(self.check({**KNOWN, "request": "a report in docx", "format": ["a .docx", origin]})[0], 0, origin)

    def test_every_problem_is_listed_at_once(self):
        self.refused({**KNOWN, "format": ["x"], "size": ["", "card"]}, "format", "size")

    # --- a value of the request is in the request ----------------------------------------------------------------
    def test_the_origin_request_needs_its_words(self):
        # review 1, finding 5a: the measured case, a .docx nobody asked for
        self.refused({**KNOWN, "format": ["a .docx", "request"]}, "request", "words")
        for value in ("a .docx", "um relatório .docx", "um documento do Word", "a slide deck"):
            self.refused({**ASKING, "format": [value, "request"]}, "format", "request")
        self.refused({**ASKING, "reader": ["o de sempre", "request"]}, "reader")   # `o` and `de` say nothing
        for request, value in ((REPORT + " em docx", "a .docx"), (REPORT + " no Word", "a .docx"), (REPORT + " em docx", "um documento do Word"),
                               (REPORT + ", uma planilha do Excel", "um .xlsx"), (REPORT + " em texto", "um texto curto")):
            self.assertEqual(self.check({**KNOWN, "request": request, "format": [value, "request"]})[0], 0, (request, value))

    def test_a_file_whose_format_nobody_said_is_asked(self):
        # 22/12, real session: the agent chose .csv for "the file of the report"; a file and a report are no format
        request = "Preciso do arquivo do relatório das horas da semana, para eu anexar no e-mail do gerente"
        for value, origin in (("um .csv", "house"), ("um .xlsx", "history"), ("a .csv file", "code"), ("uma planilha do Excel", "memory"), ("um arquivo", "request"),
                              ("arquivo", "house"), ("the file", "house"), ("Relatório", "request"), ("um .csv", "request")):
            self.refused({**KNOWN, "request": request, "format": [value, origin]}, "format", "options")
        self.refused({**KNOWN, "format": ["um .csv", "house"]}, "format", "options")   # with no request text either
        self.refused({**KNOWN, "request": request, "format": {"looked": ["the request"], "changes_result": False, "default": "um .csv"}}, "format", "options")
        self.refused({**KNOWN, "request": request + " em csv", "format": ["um .csv e um .xlsx", "request"]}, "format", "options")
        self.assertEqual(self.check({**KNOWN, "request": request, "format": gap("arquivo", "um .pdf")})[0], 3)
        code, out, _ = self.check({**KNOWN, "request": request, "format": gap("uma planilha (.xlsx)", "um .csv", "um .pdf")})
        self.assertEqual(code, 3)
        self.assertIn(request, out)
        for text, value, origin in ((request, "um .csv", "answer"), (request, "um .csv", "card"), (request + " em csv", "um .csv", "request"),
                                    (request + ", numa planilha do Excel", "um .xlsx", "request"), ("um relatório em texto no chat", "texto curto no chat", "request"),
                                    ("me manda uma planilha das horas", "uma planilha", "request")):
            self.assertEqual(self.check({**KNOWN, "request": text, "format": [value, origin]})[0], 0, (text, value, origin))

    def test_a_file_in_the_request_of_a_code_task_is_no_question(self):
        # review 1 of PR 149, finding 1: ordinary tasks were told to ask the owner for a format
        for text, value, origin in (("fix the typo in the README file", "markdown", "code"), ("document the new endpoint", "markdown in docs/api.md", "house"),
                                    ("move the constants to another file", "a python module", "code"), ("corrige o texto do arquivo de login", "código python", "code"),
                                    ("cria testes para o arquivo de login", "um script de teste", "house"), ("arruma o arquivo de tradução", "linhas do json", "code"),
                                    ("add dark mode to the report page", "html and css", "code"), ("corrige a soma do relatório de vendas", "a correção no código", "house"),
                                    ("fix the report export", "a pull request", "house"), ("muda o texto do botão na tela do relatório", "o texto do botão", "request")):
            self.assertEqual(self.check({**KNOWN, "request": text, "format": [value, origin]})[0], 0, (text, value, origin))

    # --- how the card arrives ----------------------------------------------------------------------------------
    def test_the_long_form(self):
        long = {k: v if k == "request" else {"value": v[0], "from": v[1]} for k, v in BUTTON.items()}
        self.assertEqual(self.check(long)[0], 0)

    def test_the_card_comes_on_the_command_line_or_in_a_file(self):
        # review 1, finding 2: the script read stdin and the gate did not, so READY never opened it
        code, out, err = self.run_script("check", "-", stdin=json.dumps(BUTTON))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("command line", err)
        self.assertIn("file", err)
        self.assertNotIn("stdin", self.run_script("--help")[1])

    def test_usage_errors_exit_2(self):
        self.write("list.json", "[]")
        self.write("bad.json", "{")
        self.write("deep.json", '{"reader":' + "[" * 200000)
        with open(os.path.join(self.dir, "bin.json"), "wb") as f:
            f.write(b"\xff\xfe\x00")
        for args in ((), ("check",), ("check", "none.json"), ("check", "list.json"), ("check", "bad.json"), ("check", "."),
                     ("check", "bin.json"), ("check", "deep.json"), ("check", "{"), ("nope", "list.json"), ("check", "a.json", "b.json")):
            code, out, err = self.run_script(*args)
            self.assertEqual((code, out), (2, ""), args)
            self.assertTrue(err.strip(), args)


if __name__ == "__main__":
    unittest.main(verbosity=1)
