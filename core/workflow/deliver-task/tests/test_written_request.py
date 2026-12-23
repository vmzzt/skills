"""The written request of the owner as the spec, and the short matrix of a change whose only trigger is its size.

Sources of the expected values:
- deliver-task SKILL.md Step 1 item 2 and references/requirements-matrix.md "The written request as the spec": every
  item brings the rule, the value and the proof in the words of the request; link and hash of the text; one row per
  item; what is vague takes the path of today. The line and the items table are the ones task-intake signs.
- deliver-task references/special-paths.md "Size found after the diff": only when the changed lines of row 10 are
  the only signal of risk_scan.py.

Run: python3 -I core/workflow/deliver-task/tests/test_written_request.py
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECK = os.path.join(HERE, "scripts", "check_matrix.py")
NEW = os.path.join(HERE, "scripts", "new_matrix.py")
SCAN = os.path.join(os.path.dirname(HERE), "fast-lane", "scripts", "risk_scan.py")
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
LINK = "https://tracker.example.com/TRK-7"

REQUEST = """# Orders page

Two small changes, for the sales team.

1. The page size goes from 20 to **50 rows**, proven by
   the listing test that asks for page 2.
2. The export button reads "Export CSV" in the header, proven by the header test.
"""
ITEM_1 = "| 1 | The page size goes from 20 to 50 rows | 50 rows | the listing test that asks for page 2 |"
ITEM_2 = '| 2 | The export button reads "Export CSV" in the header | Export CSV | the header test |'
ROW_1 = "| REQ-1 | request 1 | The list shows 50 rows | | tests/orders.spec.ts::page 2 starts at row 51 | list | link | in code |"
ROW_2 = "| REQ-2 | [request 2] | The button reads Export CSV | | `npm run shot -- header` | header | link | in code |"
OUT = ("## Out of PR\n\n| Item | Why | Where it went |\n|---|---|---|\n"
       "| Orders page | title | |\n| Two small changes, for the sales team. | context | |\n")
DISCOVERY = "\n".join(f"| D{i} | question | not applicable: a label, src 1 |" for i in range(1, 12))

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


def sha(text):
    words = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    return "sha256:" + hashlib.sha256(words.encode("utf-8")).hexdigest()[:12]


def run(script, *args, cwd=None):
    r = subprocess.run([sys.executable, "-I", script, *args], capture_output=True, text=True, cwd=cwd)
    return r.returncode, r.stdout + r.stderr


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def put(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def matrix(self, rows=(ROW_1, ROW_2), items=(ITEM_1, ITEM_2), line=None, discovery=DISCOVERY, tail="", out=OUT,
               request=REQUEST, signed=None, where=LINK, role="owner", head="Size: S   Risk: R2   Gates: G0 G1 G2 G4 G5 G7 G8"):
        line = f"Request is the spec: src 1 {sha(signed or request)}" if line is None else line
        return self.put("matrix.md", "\n".join([
            "# TRK-7: orders page", "", "## Sources", "", "| # | Kind | Where | Date | Author role |", "|---|---|---|---|---|",
            f"| 1 | card | {where} | 22/12 | {role} |", "", "> src 1, verbatim:",
            *("> " + text if text else ">" for text in request.splitlines()), "",
            head, line, "", "## Request items", "",
            "| # | Rule | Value | Proof |", "|---|---|---|---|", *items, "", "## Requirements", "",
            "| ID | Source (quote) | Requirement | Scenario(s) | How I prove | Consumer(s) | Evidence | State |",
            "|---|---|---|---|---|---|---|---|", *rows, "", "## Discovery", "", "| ID | Question | Answer |", "|---|---|---|",
            discovery, "", out, tail, ""]))

    def check(self, matrix, *extra, stage="code", cwd=None):
        return run(CHECK, matrix, "--stage", stage, *extra, cwd=cwd)

    def refused(self, words, *extra, **matrix):
        code, out = self.check(self.matrix(**matrix), *extra)
        self.assertEqual(code, 1, out)
        self.assertIn(words, out)
        return out


REFUND = """1. The late fee is rounded to 50 cents, proven by the test of the late fee.
2. The job must call the payment provider refund of 1 cent per invoice, proven by the refund test.
"""
R3 = "Size: S   Risk: R3   Gates: G0 G1 G2 G4 G5 G7 G8"
WRITES = os.path.join(os.path.dirname(HERE), "spec-bdd", "references", "writes-table.md")


class MoneyByWrittenRequest(Case):
    """The audit of 22/12: the request frees the second OK of the owner and nothing else. Before the code, the
    external effect is declared and `## Writes` is closed (spec-bdd step 3)."""

    def refund(self, head=R3, **more):
        items = ("| 1 | The late fee is rounded to 50 cents | 50 cents | the test of the late fee |",
                 "| 2 | The job must call the payment provider refund of 1 cent per invoice | 1 cent per invoice | the refund test |")
        return self.matrix(**{"request": REFUND, "items": items, "out": "", "head": head, **more})

    def spec(self, body):
        return self.put("spec.md", f"# Spec: TRK-7 refund\n\n{body}\n")

    def example(self):
        with open(WRITES, encoding="utf-8") as f:
            return re.search(r"^```markdown\n(.*?)^```$", f.read(), re.M | re.S).group(1)

    def test_r3_does_not_reach_the_code_without_a_spec(self):
        for stage in ("code", "ship", "close"):
            with self.subTest(stage):
                code, out = self.check(self.refund(), stage=stage)
                self.assertEqual(code, 2, out)
                for word in ("--spec", "Risk: R3", "External effect: none", "## Writes"):
                    self.assertIn(word, out)

    def test_money_or_another_system_below_r3_asks_the_same(self):
        effect = DISCOVERY.replace("| D3 | question | not applicable: a label, src 1 |", "| D3 | question | the payment provider |")
        self.assertNotEqual(effect, DISCOVERY)
        r2 = R3.replace("R3", "R2")
        for name, more, extra in (("money row", {"head": r2 + " slow lane (money rule)"}, ()), ("--money", {"head": r2}, ("--money",)),
                                  ("D3", {"head": r2, "discovery": effect}, ())):
            with self.subTest(name):
                code, out = self.check(self.refund(**more), *extra)
                self.assertEqual(code, 2, out)
                self.assertIn("--spec", out)

    def test_the_spec_says_the_effect_and_closes_the_writes(self):
        for body, words in (("Nothing.", "External effect"), ("External effect: refund card", "section missing: ## Writes")):
            with self.subTest(body):
                code, out = self.check(self.refund(), "--spec", self.spec(body))
                self.assertEqual(code, 1, out)
                self.assertIn(words, out)
        money = self.refund(head=R3 + " slow lane (money rule)")
        code, out = self.check(money, "--spec", self.spec("External effect: none"))
        self.assertEqual(code, 1, out)
        self.assertIn("the matrix says that money moves", out)

    def test_a_closed_spec_needs_no_other_ok(self):
        for body in ("External effect: none", self.example()):
            for stage in ("spec", "code", "ship"):
                with self.subTest(body[:30], stage=stage):
                    code, out = self.check(self.refund(), "--spec", self.spec(body), stage=stage)
                    self.assertEqual(code, 0, out)
                    self.assertIn("written request", out)

    def test_stage_spec_says_what_the_code_will_ask(self):
        code, out = self.check(self.refund(), stage="spec")
        self.assertEqual(code, 0, out)
        self.assertIn("--stage code needs --spec", out)
        self.assertNotIn("needs --spec", self.check(self.matrix(), stage="spec")[1])

    def test_a_matrix_the_owner_approved_before_goes_on_with_the_warning(self):
        """In work since before the rule: check_spec.py lets it pass with the same words (writes_table.py)."""
        rows = [r.replace("| | tests", "| S1 | tests").replace("| | `npm", "| S2 | `npm") for r in (ROW_1, ROW_2)]
        spec, line = self.spec("Old spec."), "Spec approved by owner at: 07/12 16:40 "
        head = R3 + " slow lane (money rule)"
        signed = run(CHECK, self.refund(head=head, line="", rows=rows), "--digest", "--spec", spec)[1].strip()
        for stage in ("code", "ship"):
            code, out = self.check(self.refund(head=head, line=line + signed, rows=rows), "--spec", spec, stage=stage)
            self.assertEqual(code, 0, out)
            self.assertIn("the next delta adds the line", out)
            self.assertIn("WARNING: close `## Writes` in the next delta", out)

    def test_without_spec_bdd_beside_it_r3_is_refused(self):
        import shutil
        alone = os.path.join(self.dir, "deliver-task")
        shutil.copytree(os.path.join(HERE, "scripts"), os.path.join(alone, "scripts"))
        script = os.path.join(alone, "scripts", "check_matrix.py")
        code, out = run(script, self.refund(), "--stage", "code", "--spec", self.spec("External effect: none"))
        self.assertEqual(code, 1, out)
        self.assertIn("spec-bdd", out)
        self.assertEqual(run(script, self.matrix(), "--stage", "code")[0], 0)


class TheRequestIsTheSpec(Case):
    def test_complete_request_needs_no_spec_file_and_no_other_ok(self):
        for stage in ("spec", "code", "ship"):
            code, out = self.check(self.matrix(), stage=stage)
            self.assertEqual(code, 0, (stage, out))
            self.assertIn("written request", out)

    def test_vague_item_goes_back_to_the_owner_ok(self):
        text = REQUEST.split("2. ")[0] + "2. Make the page feel faster.\n"
        out = self.refused("item 2 has no value", request=text,
                           items=(ITEM_1, "| 2 | Make the page feel faster | unknown | <how it is proven> |"))
        self.assertIn("item 2 has no proof", out)
        self.assertIn("spec-bdd", out)
        self.assertNotIn("item 1", out)

    def test_words_the_owner_did_not_write_are_refused(self):
        self.refused('item 1: the request does not say this value: 100 rows',
                     items=(ITEM_1.replace("| 50 rows |", "| 100 rows |"), ITEM_2))

    def test_six_requests_get_the_answer_check_brief_gives(self):
        """Review of #145, finding 3: any sentence cut in three passed as a spec."""
        for name, text, rule, value, proof, good in SIX:
            with self.subTest(name):
                code, out = self.check(self.matrix(request=text, rows=(ROW_1,), out="", items=(f"| 1 | {rule} | {value} | {proof} |",)))
                self.assertEqual(code, 0 if good else 1, out)
                self.assertEqual("how it is checked" in out, not good, out)

    def test_indentation_of_the_text_is_signed_as_check_brief_signs_it(self):
        text = "1. The page size goes from 20 to 50 rows, proven by the test of page 2.\n   - the test of page 2 stays   \n"
        path = self.matrix(request=text, rows=(ROW_1,), out="", items=(
            "| 1 | The page size goes from 20 to 50 rows, proven by the test of page 2. - the test of page 2 stays | 50 | the test of page 2 |",))
        brief = os.path.join(os.path.dirname(HERE), "task-intake", "scripts", "check_brief.py")
        self.assertIn("Request is the spec: src 1 " + sha(text), open(path, encoding="utf-8").read())
        out = subprocess.run([sys.executable, "-I", CHECK, path, "--stage", "code"], capture_output=True, text=True).stdout
        self.assertNotIn("the text of the request changed", out)
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n## Brief\n\n| Field | Value | Source |\n|---|---|---|\n")
        self.assertIn(sha(text), run(brief, path, "--request-digest", "1")[1])

    def test_item_left_out_is_refused_unless_it_is_out_of_the_pr(self):
        gone = '| "The export button reads "Export CSV" in the header, proven by the header test." | {} | TRK-8 |\n'
        ask = 'not in a row nor in "## Out of PR" with its reason: "The export button reads'
        self.refused(ask, rows=(ROW_1,), items=(ITEM_1,))
        self.refused(ask, rows=(ROW_1,), items=(ITEM_1,), out=OUT + gone.format("<reason>"))
        self.refused(ask, rows=(ROW_1,), items=(ITEM_1,), out=OUT + '| "The export button" | frozen | TRK-8 |\n')
        code, out = self.check(self.matrix(rows=(ROW_1,), items=(ITEM_1,), out=OUT + gone.format("the header is frozen this week")))
        self.assertEqual(code, 0, out)

    def test_short_words_of_one_item_never_cover_another(self):
        """Review of #145, finding 4: with the rule of item 1 cut to one word, item 2 left in silence."""
        text = ("1. The save button of the order turns green, proven by the button test.\n"
                "2. The status of the order shows in a table, proven by the button test.\n")
        whole = "| 1 | The save button of the order turns green | green | the button test |"
        for item in (whole, whole.replace("The save button of the order turns green", "order"),
                     whole.replace("The save button of the order turns green", "of the order")):
            with self.subTest(item=item):
                out = self.refused('with its reason: "The status of the order', request=text, rows=(ROW_1,), items=(item,), out="")
                self.assertEqual("The save button" in out, item != whole, out)

    def test_a_sentence_of_two_words_is_not_covered_by_one_of_them(self):
        text = "1. The page lists the orders by date, proven by the list test.\n2. Delete orders.\n"
        whole = "| 1 | The page lists the orders by date | {} | the list test |"
        for items, out in (((whole.format("orders"),), ""), ((whole.format("by date"), "| 3 | orders | by date | the list test |"), ""),
                           ((whole.format("by date"),), OUT + "| orders | context | |\n")):
            with self.subTest(items=items, out=out):
                self.refused('with its reason: "Delete orders.', request=text, rows=(ROW_1,), items=items, out=out)
        row = "| REQ-2 | request 2 | Orders go | | tests/orders.spec.ts::gone | list | link | in code |"
        code, out = self.check(self.matrix(request=text, rows=(ROW_1, row), out="", items=(
            whole.format("by date"), "| 2 | Delete orders | orders | the list test |")))
        self.assertEqual(code, 0, out)

    def test_every_sentence_counts_the_prose_the_title_and_the_end_of_a_sentence(self):
        self.refused('with its reason: "Two small changes, for the sales team.', out=OUT.replace("| context |", "| |"))
        self.refused('with its reason: "Orders page', out=OUT.replace("| Orders page | title | |\n", ""))
        text = REQUEST.replace("the header test.\n", "the header test.\n\nAlso delete the old report route.\n")
        self.refused('with its reason: "Also delete the old report route.', request=text)
        text = REQUEST.replace("page 2.", "page 2, and the old report route goes away.")
        self.refused('with its reason: "The page size goes from 20 to 50 rows', request=text)

    def test_every_item_has_a_requirement_and_every_requirement_an_item(self):
        self.refused("item 2 of the request has no REQ row", rows=(ROW_1,))
        self.refused("REQ-2: names no item of the request", rows=(ROW_1, ROW_2.replace("[request 2]", "it makes sense")))
        self.refused("REQ-2: names no item of the request", rows=(ROW_1, ROW_2.replace("[request 2]", "request 9")))
        third = ROW_2.replace("REQ-2", "REQ-3").replace("[request 2]", "request 1, request 2")
        code, out = self.check(self.matrix(rows=(ROW_1, ROW_2, third)))
        self.assertEqual(code, 0, out)

    def test_request_without_a_list_counts_each_sentence(self):
        text = "The limit goes from 20 to 50 rows, proven by the test of page 2. The old limit leaves the README.\n"
        self.refused('with its reason: "The old limit leaves the README', out="", request=text, rows=(ROW_1,),
                     items=("| 1 | The limit goes from 20 to 50 rows | 50 | the test of page 2 |",))

    def test_row_with_no_test_and_no_command_is_refused(self):
        self.refused("REQ-1: 'How I prove' names no test and no command",
                     rows=(ROW_1.replace("tests/orders.spec.ts::page 2 starts at row 51", "by hand"), ROW_2))

    def test_request_edited_after_the_signature_is_refused(self):
        self.refused("the text of the request changed", request=REQUEST.replace("page 2", "page 3"), signed=REQUEST,
                     items=(ITEM_1.replace("page 2", "page 3"), ITEM_2))

    def test_line_needs_the_source_the_hash_the_link_and_the_owner(self):
        for line in (f"Request is the spec: {sha(REQUEST)}", "Request is the spec: src 1", "Request is the spec: src 7 " + sha(REQUEST)):
            with self.subTest(line=line):
                self.assertEqual(self.check(self.matrix(line=line))[0], 1)
        self.refused("src 1 has no link", where="<link or place>")
        self.refused("src 1 is not of the owner", role="colleague")

    def test_quoted_or_fenced_line_does_not_count_and_two_origins_are_refused(self):
        good = f"Request is the spec: src 1 {sha(REQUEST)}"
        spec = self.put("spec.md", "x\n")
        for line in (f"> {good}", f"```text\n{good}\n```", f"| {good} |"):
            with self.subTest(line=line):
                self.assertEqual(self.check(self.matrix(line=line), "--spec", spec)[0], 1)
        self.refused("one origin", line=f"{good}\nSpec approved by owner at: 07/12 16:40 sha256:000000000000")
        self.refused("one origin", "--approval-label", "Fine by the owner at",
                     line=f"{good}\nFine by the owner at: 07/12 16:40 sha256:000000000000")

    def test_close_needs_the_same_records_as_any_task(self):
        m = self.matrix(tail="Missed by internal review: 0")
        code, out = self.check(m, stage="close")
        self.assertEqual(code, 1, out)
        self.assertIn("--deliveries", out)
        code, out = self.check(m, "--deliveries", self.put("deliveries.md", "TRK-7: 1 h, 1 h\n"), stage="close")
        self.assertEqual(code, 0, out)

    def test_row_of_a_review_or_qa_comment_may_join_later(self):
        late = '| REQ-3 | review: "page 2 shows the header twice" | Header once | | tests/orders.spec.ts::one header | list | link | in code |'
        code, out = self.check(self.matrix(rows=(ROW_1, ROW_2, late)))
        self.assertEqual(code, 0, out)

    def test_other_rules_of_the_matrix_still_hold(self):
        self.refused("D9: discovery row missing", discovery=DISCOVERY.replace("| D9 | question | not applicable: a label, src 1 |", ""))
        code, out = self.check(self.matrix(rows=(ROW_1.replace("| link |", "| |"), ROW_2)), stage="ship")
        self.assertEqual(code, 1, out)
        self.assertIn("REQ-1: no evidence link", out)
        self.refused("no REQ row for double spend", "--money", "--spec", self.put("spec.md", "# Spec: x\n\nExternal effect: none\n"))

    def test_long_dash_is_refused_in_our_text_and_kept_in_the_quote_of_the_owner(self):
        text = REQUEST.replace("Two small changes, for", "Two small changes \u2014 for")
        code, out = self.check(self.matrix(request=text))
        self.assertEqual(code, 0, out)
        self.refused("em dash found", rows=(ROW_1.replace("The list shows", "The list \u2014 shows"), ROW_2))

    def test_without_the_line_the_spec_file_is_still_required(self):
        code, out = self.check(self.matrix(line=""))
        self.assertEqual(code, 2, out)
        self.assertIn("--spec", out)


class RepoCase(Case):
    def repo(self, files):
        subprocess.run(GIT + ["init", "-q", "-b", "main", self.dir], check=True)
        self.commit({"README.md": "x\n"})
        subprocess.run(GIT + ["-C", self.dir, "switch", "-qc", "work"], check=True)
        self.commit(files)
        return self.scan()

    def commit(self, files):
        for name, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(self.dir, name)), exist_ok=True)
            self.put(name, text)
            subprocess.run(GIT + ["-C", self.dir, "add", name], check=True)
        subprocess.run(GIT + ["-C", self.dir, "commit", "-qm", "c"], check=True)

    def scan(self, base="main"):
        out = subprocess.run([sys.executable, "-I", SCAN, "--repo", self.dir, "--base", base], capture_output=True, text=True)
        os.makedirs(os.path.join(self.dir, ".git", "x"), exist_ok=True)
        return self.put(".git/x/scan.json", out.stdout)


class SizeFoundAfterTheDiff(RepoCase):
    """The code is ready and the changed lines are the only signal: a short matrix, no discovery table."""

    def test_only_the_size_needs_no_discovery(self):
        scan = self.repo({"src/orders.py": "x = 1\n" * 350})
        code, out = self.check(self.matrix(discovery=""), "--scan", scan, stage="ship", cwd=self.dir)
        self.assertEqual(code, 0, out)
        self.assertIn("size only", out)
        code, out = self.check(self.matrix(discovery=""), stage="ship", cwd=self.dir)
        self.assertEqual(code, 1, out)
        self.assertIn("D1: discovery row missing", out)

    def test_any_other_trigger_takes_the_normal_path(self):
        scan = self.repo({"src/orders.py": "x = 1\n" * 350, "src/auth/user.py": "x\n"})
        code, out = self.check(self.matrix(discovery=""), "--scan", scan, stage="ship", cwd=self.dir)
        self.assertEqual(code, 1, out)
        self.assertIn("T4", out)
        self.assertIn("D1: discovery row missing", out)

    def test_scan_of_another_commit_or_a_broken_file_is_refused(self):
        scan = self.repo({"src/orders.py": "x = 1\n" * 350})
        self.commit({"src/auth/user.py": "x\n"})
        code, out = self.check(self.matrix(discovery=""), "--scan", scan, cwd=self.dir)
        self.assertEqual(code, 1, out)
        self.assertIn("scan again", out)
        for text in ("", "[]", '{"size_only": "yes"}'):
            code, out = self.check(self.matrix(discovery=""), "--scan", self.put(".git/x/bad.json", text), cwd=self.dir)
            self.assertNotEqual(code, 0, (text, out))
            self.assertNotIn("Traceback", out)

    def test_scan_against_another_base_is_refused(self):
        self.repo({"src/auth/user.py": "x\n"})
        self.commit({"src/orders.py": "x = 1\n" * 350})
        scan = self.scan("HEAD~1")
        with open(scan, encoding="utf-8") as f:
            self.assertIs(json.load(f)["size_only"], True)   # the access file of the first commit is out of sight
        code, out = self.check(self.matrix(discovery=""), "--scan", scan, "--base", "main", cwd=self.dir)
        self.assertEqual(code, 1, out)
        self.assertIn("another base", out)
        code, out = run(NEW, "TRK-7", "--out", os.path.join(self.dir, "b.md"), "--request", self.put("request.md", REQUEST),
                        "--link", LINK, "--scan", scan, "--base", "main", cwd=self.dir)
        self.assertEqual(code, 1, out)
        self.assertIn("another base", out)

    def test_scan_goes_only_with_a_written_request(self):
        scan = self.repo({"src/orders.py": "x = 1\n" * 350})
        m = self.matrix(line="Spec approved by owner at: 07/12 16:40 sha256:000000000000", discovery="")
        code, out = self.check(m, "--scan", scan, "--spec", self.put("spec.md", "x\n"), cwd=self.dir)
        self.assertEqual(code, 2, out)
        self.assertIn("written request", out)


class MatrixBornFromTheRequest(RepoCase):
    def new(self, *extra, request=REQUEST):
        out = os.path.join(self.dir, "born.md")
        if os.path.exists(out):
            os.remove(out)
        code, text = run(NEW, "TRK-7", "--title", "orders", "--out", out, "--request", self.put("request.md", request),
                         "--link", LINK, *extra, cwd=self.dir)
        return code, text, open(out, encoding="utf-8").read() if os.path.exists(out) else ""

    def rules(self, born):
        items = born.split("## Request items")[1].split("\n## ")[0]
        return re.findall(r"^\| \d+ \| ([^|]*) \| <exact words> \| <exact words> \|$", items, re.M)

    def test_one_item_and_one_row_per_item_with_the_text_and_its_hash(self):
        code, out, text = self.new()
        self.assertEqual(code, 0, out)
        self.assertIn(f"\nRequest is the spec: src 1 {sha(REQUEST)}\n", text)
        self.assertIn(f"| 1 | written request | {LINK} |", text)
        self.assertIn("> 1. The page size goes from 20 to **50 rows**, proven by\n>    the listing test", text)
        self.assertEqual(self.rules(text), ["The page size goes from 20 to 50 rows, proven by the listing test that asks for page 2.",
                                            'The export button reads "Export CSV" in the header, proven by the header test.'])
        self.assertEqual(re.findall(r"^\| REQ-\d+ \| (request \d+) \|", text, re.M), ["request 1", "request 2"])
        self.assertIn("## Discovery", text)
        self.assertNotIn("Spec approved by owner at", text)
        out_of = text.split("## Out of PR")[1]
        self.assertEqual(re.findall(r"^\| ([^|<]+) \| <why", out_of, re.M), ["Orders page", "Two small changes, for the sales team."])
        # born incomplete on purpose: the value, the proof and the test of each row are still to write
        code, out = self.check(os.path.join(self.dir, "born.md"))
        self.assertEqual(code, 1, out)
        self.assertIn("item 1 has no value", out)
        for wrong in ("changed", "The page size", "no link", "not of the owner", "does not say"):
            self.assertNotIn(wrong, out)

    def test_nested_line_code_block_and_prose_are_not_items(self):
        text = ("# T\n\nWhy: the team asked.\n\n1. Page size 50.\n   - nested detail\n\n   more of item 1\n```text\n- in a block\n```\n"
                "2) Button text.\n- Other list.\nstill the other list\n\nEnd of the note.\n")
        code, out, born = self.new(request=text)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.rules(born), ["Page size 50. - nested detail more of item 1 text - in a block", "Button text.",
                                            "Other list. still the other list"])

    def test_words_that_would_break_the_table_are_left_out_of_the_rule(self):
        text = '1. "Export CSV" | bold is the new text.\n2. The limit is 50 \u2014 it was 20.\n'
        code, out, born = self.new(request=text)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.rules(born), ['"Export CSV"', "The limit is 50"])
        code, out = self.check(os.path.join(self.dir, "born.md"))
        self.assertNotIn("does not say this rule", out)
        self.assertNotIn("dash", out)

    def test_short_matrix_needs_a_scan_with_only_the_size(self):
        scan = self.repo({"src/orders.py": "x = 1\n" * 350})
        code, out, text = self.new("--scan", scan)
        self.assertEqual(code, 0, out)
        self.assertNotIn("## Discovery", text)
        self.assertNotIn("## Brief", text)
        self.assertIn("Risk: R2", text)
        self.assertIn("## Request items", text)
        self.commit({"src/auth/user.py": "x\n"})
        code, out, text = self.new("--scan", self.scan())
        self.assertEqual((code, text), (1, ""), out)
        self.assertIn("T4", out)

    def test_request_and_link_go_together(self):
        for args in (["--request", self.put("request.md", REQUEST)], ["--link", LINK],
                     ["--request", os.path.join(self.dir, "none.md"), "--link", LINK],
                     ["--request", self.put("empty.md", "# only a title\n"), "--link", LINK],
                     ["--request", self.put("request.md", REQUEST), "--link", "no place"]):
            with self.subTest(args=args):
                code, out = run(NEW, "TRK-7", *args, cwd=self.dir)
                self.assertEqual(code, 2, out)
                self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
