#!/usr/bin/env python3
"""A written request of the owner is an approval when it is complete (check_brief.py --stage approved).

Source of the expected values: the request of the owner (22/12): "the written request counts as the spec:
accepts the origin request, when each item brings the rule, the value and the proof, with the link and
the hash of the text. What is vague still asks for the OK." And review 1 of PR 141, finding 1, as the conductor
settled it: the proof says how it is checked (a value, a quoted text, a path, a state, a command or a measure) and is
not a piece of the other two cells.

Run: python3 -I core/workflow/task-intake/tests/test_request_origin.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "check_brief.py")
TEXT = ("1. The export keeps the leading zero of the account code: `007` stays `007`. Prove it by opening\n"
        "the file of account 007 in staging.\n\n"
        "2. At most 5000 rows per file. Prove it with a file of 5001 rows: two files come out.")
ITEMS = [["1", "The export keeps the leading zero of the account code", "`007` stays `007`",
          "opening the file of account 007 in staging"],
         ["2", "At most 5000 rows per file", "5000 rows", "a file of 5001 rows: two files come out"]]
FIELDS = {"Objective": "[request 1]", "Why": "[src 2]", "Today": "[repo src/export.py:12]", "Expected": "[request 1]",
          "Scope": "[request 1] [request 2]", "Out of scope": "[owner 22/12]", "Consumers": "[repo src/job.py:3]",
          "Contract and data": "[PR #4]", "Proof": "[request 2]", "Rollout and rollback": "[request 1]"}
LINK = "https://tracker.example.com/TRK-1"

# one item each: (name, text of the request, rule, value, proof, True when it is a spec). The two checkers give the same
# answer to all six: tools/check-twins.py keeps this list and the rule equal in both skills
SIX = (
    ("vague: one sentence cut in three", "Melhore o desempenho da tela de pedidos e deixe o código mais limpo.",
     "Melhore o desempenho da tela de pedidos", "o código", "mais limpo", False),
    ("vague: the proof is a piece of the rule", "Run the export twice a day.", "Run the export twice", "a day", "Run the export", False),
    ("vague: an opinion is no proof", "Improve the summary. The team likes it when the summary is better.",
     "Improve the summary", "better", "The team likes it when the summary is better", False),
    ("good: number and test", "The page size goes from 20 to 50 rows, proven by the test of page 2.",
     "The page size goes from 20 to 50 rows", "50 rows", "the test of page 2", True),
    ("good: literal and file", "The export keeps the zero: `007` stays `007`. Prove it by opening the file of account 007.",
     "The export keeps the zero", "`007` stays `007`", "Prove it by opening the file of account 007", True),
    ("good: state on the screen", "O botão passa de Enviar para Salvar. A tela mostra o texto novo.",
     "O botão passa de Enviar para Salvar", "Salvar", "A tela mostra o texto novo", True),
)


class Request(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(prefix="request-"), "brief.md")

    def run_script(self, *args):
        r = subprocess.run([sys.executable, "-I", SCRIPT, self.path, *args], capture_output=True, text=True)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout + r.stderr

    def write(self, digest, text=TEXT, items=ITEMS, role="owner", link=LINK, fields=FIELDS, tail=None):
        quoted = "\n".join(("> " + l).rstrip() for l in ("src 1, verbatim:\n" + text).splitlines())
        rows = "\n".join("| " + " | ".join(r) + " |" for r in items)
        brief = "\n".join(f"| {f} | a value | {s} |" for f, s in fields.items())
        line = f"Request is the spec: src 1 {digest}" if tail is None else tail
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(f"# TRK-1: t\n\n## Sources\n\n| # | Kind | Where | Date | Author role |\n|---|---|---|---|---|\n"
                    f"| 1 | request | {link} | 22/12 | {role} |\n| 2 | chat | #team | 21/12 | QA |\n\n{quoted}\n\n"
                    f"> src 2, verbatim:\n> the codes lose the zero\n\n## Brief\n\n| Field | Value | Source |\n|---|---|---|\n"
                    f"{brief}\n\n{line}\n\n## Request items\n\n| # | Rule | Value | Proof |\n|---|---|---|---|\n{rows}\n")

    def approved(self, signed=TEXT, **kw):
        """(exit code, output) of the approved stage, with the hash of the text the brief first quoted."""
        self.write("sha256:000000000000", text=signed)
        code, digest = self.run_script("--request-digest", "1")
        self.assertEqual(code, 0, digest)
        self.assertRegex(digest.strip(), r"^sha256:[0-9a-f]{12}$")
        self.write(digest.strip(), **kw)
        return self.run_script("--stage", "approved")

    def refused(self, *words, **kw):
        code, out = self.approved(**kw)
        self.assertEqual(code, 1, out)
        for w in words:
            self.assertIn(w, out)

    def test_a_complete_request_needs_no_other_ok(self):
        code, out = self.approved()
        self.assertEqual(code, 0, out)
        self.assertIn(LINK, out)

    def test_each_item_brings_the_rule_the_value_and_the_proof(self):
        for col, name in ((1, "rule"), (2, "value"), (3, "proof")):
            for bad in ("", "unknown", "<proof>", "-"):
                items = [list(r) for r in ITEMS]
                items[1][col] = bad
                self.refused("item 2", name, "OK", items=items)

    def test_a_cell_the_request_does_not_say_is_vague(self):
        items = [ITEMS[0], ["2", "At most 5000 rows per file", "9000 rows", ITEMS[1][3]]]
        self.refused("item 2", "value", "9000 rows", items=items)

    def test_a_vague_item_is_not_a_spec(self):
        # review 1, finding 1: any sentence cut in three passed
        one = {f: "[request 1]" for f in FIELDS}
        text = "Improve the summary. The team likes it when the summary is better. Run the export twice a day."
        for item in (["1", "Improve", "the summary", "summary"], ["1", "Improve the summary", "better", "the summary"],
                     ["1", "Improve the summary", "better", "The team likes it"],
                     # a word that checks, but only a piece of the rule or of the value
                     ["1", "Run the export twice", "a day", "Run the export"], ["1", "the export", "Run the export twice", "Run the export"]):
            self.refused("item 1", "proof", "how it is checked", "OK", signed=text, text=text, items=[item], fields=one)

    def test_six_requests_get_the_answer_check_matrix_gives(self):
        for name, text, rule, value, proof, good in SIX:
            with self.subTest(name):
                code, out = self.approved(signed=text, text=text, items=[["1", rule, value, proof]],
                                          fields={f: "[request 1]" for f in FIELDS})
                self.assertEqual(code, 0 if good else 1, out)
                self.assertEqual("how it is checked" in out, not good, out)

    def test_a_proof_names_a_way_to_check(self):
        one = {f: "[request 1]" for f in FIELDS}
        for proof in ("a file of 5001 rows", "the screen says \"two files\"", "open `out/a.csv`", "see reports/december", "the CI is green",
                      "a tela mostra o total", "run the export twice", "rodar o teste do export", "under two seconds", "o total bate com o ponto"):
            text = f"Split the export in two. At most five thousand rows. Prove it: {proof}."
            code, out = self.approved(signed=text, text=text, items=[["1", "Split the export", "five thousand rows", proof]], fields=one)
            self.assertEqual(code, 0, proof + out)

    def test_a_vague_third_item_asks_for_the_ok_written_or_left_out(self):
        # evals/task-intake/cases.md, the case of the written request with a vague third item
        text = TEXT + "\n\n3. Improve the summary."
        third = ["3", "Improve the summary", "the summary", "summary"]
        self.refused("item 3", "proof", "OK", signed=text, text=text, items=[*ITEMS, third])
        self.refused("item 3", "OK", signed=text, text=text)
        self.assertNotIn("item 1", self.approved(signed=text, text=text)[1])

    def test_an_edit_of_the_quoted_text_makes_it_stale(self):
        self.refused("stale", text=TEXT.replace("5000", "8000"), items=[ITEMS[0], [
            "2", "At most 8000 rows per file", "8000 rows", ITEMS[1][3]]])

    def test_the_request_has_a_link_and_is_of_the_owner(self):
        self.refused("link", link="")
        self.refused("link", link="<link>")
        self.refused("link", link="the chat of the team")
        self.refused("owner", role="QA")

    def test_a_decision_from_another_source_still_asks_for_the_ok(self):
        for field in ("Objective", "Expected", "Scope", "Out of scope", "Proof"):
            self.refused(field, "OK", fields={**FIELDS, field: "[src 2]"})
            self.refused(field, "OK", fields={**FIELDS, field: "[request 1] [src 2]"})
        self.refused("item 3", fields={**FIELDS, "Scope": "[request 3]"})
        self.refused("assumption", fields={**FIELDS, "Scope": "[assumption]"})

    def test_a_request_with_no_items_or_two_lines_is_refused(self):
        self.refused("no item", items=[], fields={f: "[owner 22/12]" for f in FIELDS})
        self.write("sha256:000000000000")
        digest = self.run_script("--request-digest", "1")[1].strip()
        self.refused("times", tail=f"Request is the spec: src 1 {digest}\nRequest is the spec: src 1 {digest}")

    def test_the_line_in_a_quote_does_not_count(self):
        self.write("sha256:000000000000")
        digest = self.run_script("--request-digest", "1")[1].strip()
        self.refused("missing", tail=f"> Request is the spec: src 1 {digest}")

    def test_the_digest_of_a_source_that_is_not_quoted(self):
        self.write("sha256:000000000000")
        code, out = self.run_script("--request-digest", "9")
        self.assertEqual(code, 1)
        self.assertIn("src 9", out)

    def test_the_line_of_the_owner_still_works(self):
        self.write("", items=[], role="QA", tail="")
        digest = self.run_script("--digest")[1].strip()
        self.write("", items=[], role="QA", tail=f"Brief approved by owner at: 22/12 10:00 {digest}")
        code, out = self.run_script("--stage", "approved")
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
