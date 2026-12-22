#!/usr/bin/env python3
"""check_spec.py and the writes table (spec-bdd Step 3, references/writes-table.md).

The expected values come from the rule, not from the script: a flow with money or an external effect has
one row per write or call and seven closed paths in each; an effect nobody declared is one question
(exit 3); a flow with no external effect gets the output it always had. The base text is the example the
reference tells the agent to copy, and FourFailures holds the four holes that reviews found one by one.

Run: python3 -I core/workflow/spec-bdd/tests/test_check_spec_writes.py
"""
import contextlib
import glob
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SCRIPT = os.path.join(HERE, "scripts", "check_spec.py")
WALK = os.path.join(ROOT, "profiles", "example", "walkthrough")
PATHS = ["Crash before", "Crash after", "Late answer", "Same request again", "Opposite request midway",
         "Opposite request twice", "Read midway"]


_spec = importlib.util.spec_from_file_location("check_spec", SCRIPT)
check_spec = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_spec)


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


EXAMPLE = re.search(r"^```markdown\n(.*?)^```$", read(HERE, "references", "writes-table.md"), re.M | re.S).group(1)
THEN = "Then the page shows the total"
SCENARIO = f"""### S1: shows the order (REQ-1)
Given an order "o-1" with two items
When the buyer opens the page
{THEN}
Test: tests/page.spec.ts::shows the order (layer: integration)
Finish line: none: no finish line yet
"""
REST = "\n".join(f"## {s}\n\nNone: not touched here.\n" for s in (
    "Error states", "Changes per file", "Tests that are born", "Contract", "Env per environment",
    "Migration and data", "Rollout and rollback", "Observability", "Out of scope"))
DECISIONS = "## Decisions to confirm\n\nNone: nothing open.\n"


def spec(body="", then=THEN, decisions=DECISIONS):
    """A complete spec with no external effect; `body` goes under the title."""
    return f"# Spec: TRK-77 orders\n\n{body}\n\n## Scenarios\n\n{SCENARIO.replace(THEN, then)}\n{REST}\n{decisions}"


def paid(example=EXAMPLE):
    """The same spec with the example of the reference in it (it brings its own decisions)."""
    return spec(example, decisions="")


def table(text):
    """(lines, index of the header) of the writes table."""
    lines = text.split("\n")
    return lines, next(i for i, x in enumerate(lines) if x.startswith("| # | Write or call"))


def cells(line):
    return line.strip().strip("|").split("|")


def with_cell(row, path, value, text=EXAMPLE):
    """The example with one cell of the writes table replaced."""
    lines, h = table(text)
    c = cells(lines[h + 1 + row])
    c[[x.strip() for x in cells(lines[h])].index(path)] = f" {value} "
    lines[h + 1 + row] = "|" + "|".join(c) + "|"
    return "\n".join(lines)


def without_column(path, text=EXAMPLE):
    lines, h = table(text)
    k = [x.strip() for x in cells(lines[h])].index(path)
    i = h
    while lines[i].startswith("|"):
        c = cells(lines[i])
        del c[k]
        lines[i] = "|" + "|".join(c) + "|"
        i += 1
    return "\n".join(lines)


class Case(unittest.TestCase):
    def run_spec(self, text, matrix=None, options=()):
        with tempfile.TemporaryDirectory(prefix="writes-") as d:
            p = os.path.join(d, "spec.md")
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
            args = [p, *options]
            if matrix is not None:
                m = os.path.join(d, "matrix.md")
                with open(m, "w", encoding="utf-8") as f:
                    f.write(matrix)
                args += ["--matrix", m]
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = check_spec.main(args)
        return code, out.getvalue()

    def refused(self, text, *expect, matrix=None):
        code, out = self.run_spec(text, matrix)
        self.assertEqual(code, 1, f"a spec with a hole was not refused:\n{out}")
        for e in expect:
            self.assertIn(e, out)
        return out

    def ready(self, text, matrix=None):
        code, out = self.run_spec(text, matrix)
        self.assertEqual(code, 0, out)
        return out


def req(requirement, head="Size: M   Risk: R2   Gates: G0, G1, G2"):
    return (f"# TRK-77: orders\n\n{head}\n\n| ID | Source (quote) | Requirement | Scenario(s) | How I prove |\n"
            f"|---|---|---|---|---|\n| REQ-1 | request: \"x\" | {requirement} | S1 | t.py::a |\n")


class Cli(unittest.TestCase):
    def test_exit_codes_of_the_command(self):
        """The other tests call main() in this process; an agent reads the exit code of the command."""
        ask = spec(then="Then the provider charges the card once")
        with tempfile.TemporaryDirectory(prefix="writes-") as d:
            for text, code in ((spec(), 0), (spec("External effect: money: x"), 1), (None, 2), (ask, 3)):
                p = os.path.join(d, f"spec-{code}.md")
                if text is not None:
                    with open(p, "w", encoding="utf-8") as f:
                        f.write(text)
                r = subprocess.run([sys.executable, "-I", SCRIPT, p], capture_output=True, text=True)
                self.assertEqual((r.returncode, "Traceback" in r.stderr), (code, False), r.stdout + r.stderr)
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "writes_table.py")], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertIn("check_spec.py", r.stderr)


class Example(Case):
    def test_the_example_passes_as_written(self):
        out = self.ready(paid())
        self.assertIn("writes table: 4 rows, 7 paths each, 4 fields", out)

    def test_the_example_shows_the_seven_paths(self):
        lines, h = table(EXAMPLE)
        self.assertEqual([c.strip() for c in cells(lines[h])][2:], PATHS)


    def test_the_answers_of_the_behavior_case_say_the_same(self):
        """The trap case of evals/spec-bdd: its reference answer passes the checker, the naive one is stopped by it."""
        trap = re.split(r"^## B\d+: ", read(ROOT, "evals", "spec-bdd", "behavior.md"), flags=re.M)[2]
        good, naive = (re.search(label + r" answer:\n```text\n(.*?)^```$", trap, re.M | re.S).group(1) for label in ("Reference", "Naive"))
        self.assertIn("writes table: 4 rows, 7 paths each, 4 fields", self.ready(paid(good)))
        code, out = self.run_spec(spec("External effect: money, legal document\n\n## Writes\n\n" + naive))
        self.assertEqual(code, 1, out)


class FourFailures(Case):
    """The holes of the four repair rounds, in the vocabulary of the example. Each one passed the old checker."""

    def test_crash_and_resume_are_not_in_the_table(self):
        self.refused(paid(without_column("Crash after", without_column("Crash before"))),
                     "Crash before: no column", "Crash after: no column")
        self.refused(paid(with_cell(2, "Crash after", "")), "row 2, Crash after: empty")

    def test_receipt_born_after_the_cancel(self):
        self.refused(paid(without_column("Opposite request midway")), "Opposite request midway: no column")
        self.refused(paid(with_cell(3, "Opposite request midway", "")), "row 3, Opposite request midway: empty")
        self.refused(paid(with_cell(3, "Opposite request midway", "n/a: the button is off")),
                     "row 3, Opposite request midway")

    def test_order_cancelled_twice(self):
        self.refused(paid(without_column("Opposite request twice")), "Opposite request twice: no column")
        self.refused(paid(with_cell(4, "Opposite request twice", "")), "row 4, Opposite request twice: empty")

    def test_field_reused_for_another_job(self):
        reused = EXAMPLE.replace("| `payments.started_at` | none: new field | new |",
                                 "| `payments.paid_at` | customer page (src/orders/page.ts:52) | changed |")
        reused = reused.replace("`payments.key`, `payments.started_at` |", "`payments.key`, `payments.paid_at` |")
        self.refused(paid(reused), "payments.paid_at", "decision")


class Declared(Case):
    def test_no_table(self):
        for line in ("External effect: money: the card is charged", "External effect: legal document: a receipt",
                     "External effect: outbound message: an e-mail", "External effect: third-party write: the CRM",
                     "**External effect:** money: the card is charged", "- External effect: money: the card is charged",
                     "Efeito externo: dinheiro: cobra o cartão"):
            with self.subTest(line):
                self.refused(spec(line), "## Writes")

    def test_the_section_alone_is_a_declaration(self):
        self.refused(spec("## Writes\n\nLater."), "## Writes")

    def test_a_table_says_what_leaves(self):
        self.refused(paid(re.sub(r"^External effect:.*\n", "", EXAMPLE, flags=re.M)), "`External effect:` line missing")

    def test_a_table_with_no_row(self):
        lines, h = table(EXAMPLE)
        self.refused(paid("\n".join(lines[:h + 2] + lines[h + 6:])), "no row")

    def test_the_effect_itself_is_a_row(self):
        lines, h = table(EXAMPLE)
        del lines[h + 3:h + 5]
        only_writes = "\n".join(lines).replace("| 4 | write", "| 2 | write")
        self.refused(paid(only_writes), "no `call` row")
        inside = only_writes.replace("External effect: money, legal document:", "External effect: money:")
        self.assertIn("2 rows", self.ready(paid(inside)))  # a transfer between two balances of the same database

    def test_unknown_kind_and_two_lines(self):
        self.refused(spec("External effect: maybe"), "External effect")
        self.refused(paid(EXAMPLE + "\nExternal effect: none: internal\n"), "External effect", "2 times")

    def test_the_matrix_declares_money(self):
        for m in (req("two parallel payments charge once (double spend)"), req("gasto duplo: dois pagamentos, uma cobrança"),
                  req("pays an order", head="Size: M   Risk: R3   Gates: G0 to G8, money row (threat-model)")):
            with self.subTest(m):
                self.refused(spec(), "matrix", "money", matrix=m)

    def test_a_matrix_with_no_money_declares_nothing(self):
        for m in (req("the same key returns the stored order (replay)"),
                  req("rounds once", head="Size: S   Risk: R3   Gates: slow lane (money rule); R3 pure logic: no threat-model"),
                  req("lists orders", head="Size: S   Risk: R1   Gates: G0, G1; no money, no route"),
                  req("lists orders", head="Size: S   Risk: R1   Gates: G0, G1; no row for a screen, a route or money"),
                  req("lists orders", head="Size: S   Risk: R1   Gates: G0, G1, without money"),
                  req("double spend", head="Size: S   Risk: R1   Gates: G0").replace("S1 |", "out of scope |")):
            with self.subTest(m):
                self.ready(spec(), matrix=m)

    def test_none_against_the_matrix(self):
        self.refused(spec("External effect: none: internal"), "matrix", "none",
                     matrix=req("two parallel payments charge once (double spend)"))


class Undeclared(Case):
    EFFECTS = {
        "money": ["Then the provider charges the card once", "Then the customer is refunded in full",
                  "Then the balance of the wallet is debited", "Then o cartão do cliente é cobrado uma vez",
                  "Then o estorno sai no mesmo dia", "Then the payout of 120.00 is scheduled for Friday",
                  "Then the seller receives the payout on day 30"],
        "legal document": ["Then the invoice is issued with the number 41", "Then the job issues one receipt",
                           "Then a nota fiscal é emitida", "Then o sistema emite o recibo"],
        "outbound message": ["Then the customer receives an e-mail with the link", "Then one SMS is sent",
                             "Then the service sends the webhook to the partner", "Then o cliente recebe um e-mail",
                             "Then a vigia manda a notificação para o celular"],
        "third-party write": ["Then it calls POST https://api.example.com/contacts",
                              "Then the job creates the contact in the CRM",
                              "Then o pedido é gravado no sistema do parceiro", "Then a nota é cancelada na prefeitura"],
    }
    # sentences of flows with no external effect; the words look alike
    LOOKALIKE = ["Then the partner sends the same request again and gets 200", "Then the receipt file says `kept: 3`",
                 "Then the export has the column invoice_id", "Then the list shows only paid invoices",
                 "Then the page shows the charge level of the battery", "Then the message \"Invitation expired\" is on the screen",
                 "Then the page shows \"The refund is sent to your card\"", "Then the user gets a notification in the app",
                 "Then the issue of the module contract is listed", "Then o recibo diz `retidos: 3`",
                 "Then a cópia traz a nota e a mensagem do quadro", "Then a regra que ninguém cobra sai da lista",
                 "Then a conta do espaço continua ligada", "Then the job calls the external API to read the rate"]

    def test_one_question(self):
        for kind, sentences in self.EFFECTS.items():
            for s in sentences:
                with self.subTest(s):
                    code, out = self.run_spec(spec(then=s))
                    self.assertEqual(code, 3, f"an effect nobody declared passed or was not a question:\n{out}")
                    self.assertIn(s[:40], out)
                    self.assertIn(kind, out)
                    self.assertEqual(out.count("?"), 1, out)
                    self.assertIn("a)", out)
                    self.assertIn("b)", out)

    def test_the_question_names_every_effect_of_the_line(self):
        code, out = self.run_spec(spec(then="Then the provider charges the card once and the job issues one receipt"))
        self.assertEqual(code, 3, out)
        self.assertIn("`External effect: money, legal document: <what leaves>`", out)

    def test_no_alarm(self):
        for s in self.LOOKALIKE:
            with self.subTest(s):
                self.assertEqual(self.ready(spec(then=s)), "spec ready: 1 scenarios, all sections present\n")

    def test_the_example_specs_have_no_extra_work(self):
        for folder, n in ((WALK, 5), (os.path.join(WALK, "invoice-rounding"), 4)):
            with self.subTest(folder):
                out = self.ready(read(folder, "spec.md"), matrix=read(folder, "requirements.md"))
                self.assertEqual(out, f"spec ready: {n} scenarios, all sections present\n")

    def test_a_message_that_comes_in_is_not_an_effect(self):
        for when in ("When the provider sends the same webhook twice", "When o parceiro envia o webhook de novo"):
            with self.subTest(when):
                self.ready(spec().replace("When the buyer opens the page", when))

    def test_the_second_line_of_a_step(self):
        code, out = self.run_spec(spec(then="Then the page shows the total,\n  and the customer receives an e-mail with the link"))
        self.assertEqual(code, 3, out)
        given = spec().replace('Given an order "o-1" with two items', "Given an order,\n  whose customer was charged yesterday")
        self.ready(given)

    def test_the_rule_the_contract_and_the_error_states_count(self):
        """The effect may show outside a Then line."""
        for old, new in (("Given an order", "Story: As a buyer I pay once.\nAC: R-orders-1 Charge the customer once.\nGiven an order"),
                         ("## Contract\n\nNone: not touched here.", "## Contract\n\nThe job calls POST https://api.example.com/charges."),
                         ("## Error states\n\nNone: not touched here.", "## Error states\n\n| State | Input | Expected | Test |\n|---|---|---|---|\n"
                          "| definitive: 402 | refused card | the customer receives an e-mail | t.py::a |")):
            with self.subTest(new):
                code, out = self.run_spec(spec().replace(old, new))
                self.assertEqual(code, 3, out)

    def test_a_given_line_and_the_out_of_scope_section_are_not_the_flow(self):
        text = spec().replace('Given an order "o-1" with two items', "Given an order whose card was charged yesterday")
        self.ready(text.replace("## Out of scope\n\nNone: not touched here.", "## Out of scope\n\nRefund of the customer (TRK-78)."))

    def test_the_system_the_matrix_names(self):
        row = "| D3 | Which other system is involved? | {} |\n"
        for system in ("the payment provider, POST /charges", "the webhook of the partner", "SMTP of the company", "a prefeitura"):
            with self.subTest(system):
                code, out = self.run_spec(spec(), req("pays") + row.format(system))
                self.assertEqual(code, 3, out)
                self.assertIn("D3", out)
        for quiet in ("the agent CLI, its transcript format", "not applicable: no payment provider; source: request",
                      "nenhum: sem gateway de pagamento"):
            self.ready(spec(), matrix=req("lists") + row.format(quiet))

    def test_none_with_a_reason_closes_the_question(self):
        text = spec("External effect: none: the provider is a fake of the test bench", then="Then the provider charges the card once")
        out = self.ready(text)
        self.assertIn("the provider is a fake of the test bench", out)
        self.assertIn("charges the card once", out)

    def test_none_without_a_reason_does_not(self):
        self.refused(spec("External effect: none", then="Then the provider charges the card once"), "reason")
        self.ready(spec("External effect: none"))

    def test_the_question_does_not_hide_an_error(self):
        text = spec(then="Then the provider charges the card once").replace("Finish line: none: no finish line yet\n", "")
        out = self.refused(text, "S1: 'Finish line")
        self.assertIn("charges the card once", out)


class Cells(Case):
    def test_impossible_needs_a_reason_that_can_be_checked(self):
        for word in ("n/a", "not applicable", "impossible", "não se aplica", "impossível", "impossible:", "none", "N/A."):
            with self.subTest(word):
                self.refused(paid(with_cell(3, "Read midway", word)), "row 3, Read midway", "has no reason")
        for vague in ("impossible: it never happens", "impossible: nobody cancels and/or pays here", "n/a: e.g. no cancel"):
            with self.subTest(vague):
                self.refused(paid(with_cell(3, "Read midway", vague)), "row 3, Read midway", "can open")
        for good in ("impossible: same transaction as row 2", "not applicable: `payments_order_id` is unique",
                     "impossível: o provedor não tem cancelamento, https://docs.example.com/cancel",
                     "impossible: nobody reads it (src/orders/list.ts)"):
            with self.subTest(good):
                self.ready(paid(with_cell(3, "Read midway", good)))

    def test_a_disabled_button_is_no_reason(self):
        """Another tab, a retry or the API gets past the screen."""
        for why in ("impossible: the button is disabled while the job runs (src/orders/page.ts:40)",
                    "impossível: o botão fica desligado (src/orders/page.ts:40)"):
            for path in ("Opposite request midway", "Same request again"):
                with self.subTest(why=why, path=path):
                    self.refused(paid(with_cell(3, path, why)), f"row 3, {path}", "screen")

    def test_a_crash_is_never_impossible(self):
        why = "impossible: the job is atomic (src/pay.ts:10)"
        for row, path in ((1, "Crash before"), (3, "Crash after"), (3, "Late answer")):
            with self.subTest(path):
                self.refused(paid(with_cell(row, path, why)), f"row {row}, {path}")

    def test_a_cell_names_its_test(self):
        self.refused(paid(with_cell(3, "Opposite request midway", "cancelled: the receipt is voided")),
                     "row 3, Opposite request midway", "path::name")

    def test_a_cell_opens_with_a_final_state(self):
        for vague in ("handled; tests/pay.spec.ts::cancel while issuing", "tests/pay.spec.ts::cancel while issuing",
                      "retry; tests/pay.spec.ts::cancel while issuing"):
            with self.subTest(vague):
                self.refused(paid(with_cell(3, "Opposite request midway", vague)),
                             "row 3, Opposite request midway", "open, done, cancelled")

    def test_two_paths_of_a_row_never_share_a_test(self):
        self.refused(paid(with_cell(3, "Opposite request twice",
                                    "cancelled: one void; tests/pay.spec.ts::cancel while the receipt is issued")),
                     "row 3, Opposite request twice", "Opposite request midway")

    def test_a_placeholder_is_an_empty_cell(self):
        for blank in ("<state>: <how>; <test>", "TBD", "todo", "?", "..."):
            with self.subTest(blank):
                self.refused(paid(with_cell(2, "Late answer", blank)), "row 2, Late answer: empty")

    def test_a_row_with_a_missing_cell(self):
        lines, h = table(EXAMPLE)
        lines[h + 2] = lines[h + 2].rsplit("|", 2)[0] + "|"
        self.refused(paid("\n".join(lines)), "row 1", "8 cells", "9")

    def test_rows_are_numbered_in_order_and_say_write_or_call(self):
        self.refused(paid(EXAMPLE.replace("| 4 | write", "| 7 | write")), "row 7", "order")
        self.refused(paid(EXAMPLE.replace("| 3 | call the", "| 3 | the")), "row 3", "`write` or `call`")

    def test_final_states_line(self):
        self.refused(paid(re.sub(r"^Final states:.*\n", "", EXAMPLE, flags=re.M)), "Final states")

    def test_portuguese_headers(self):
        pt = EXAMPLE
        for en, br in zip(PATHS, ("Caiu antes", "Caiu depois", "A resposta chegou tarde", "O mesmo pedido de novo",
                                  "O contrário no meio", "O contrário duas vezes", "Leram no meio")):
            pt = pt.replace(f"| {en} |", f"| {br} |").replace(f"| {en} |", f"| {br} |")
        pt = (pt.replace("## Writes", "## Gravações").replace("Final states:", "Estados finais:")
              .replace("| Field | Who else reads it | Meaning |", "| Campo | Quem mais lê | Sentido |")
              .replace("| write ", "| grava ").replace("| call ", "| chama ")
              .replace("External effect: money, legal document", "Efeito externo: dinheiro, documento legal"))
        self.assertIn("4 rows", self.ready(paid(pt)))

    def test_translated_section_names(self):
        """--sections gives the names of the profile; the decisions are the last one."""
        names = ["Cenários", "Erros", "Arquivos", "Testes", "Contrato", "Ambiente", "Dados", "Entrega", "Sinais", "Fora", "Decisões"]
        text = paid()
        for en, br in zip(["Scenarios", "Error states", "Changes per file", "Tests that are born", "Contract", "Env per environment",
                           "Migration and data", "Rollout and rollback", "Observability", "Out of scope", "Decisions to confirm"], names):
            text = text.replace(f"## {en}\n", f"## {br}\n")
        code, out = self.run_spec(text, options=("--sections", ",".join(names)))
        self.assertEqual(code, 0, out)
        code, out = self.run_spec(text.replace("| 1 | `payments.status` gains", "| 7 | `payments.status` gains"),
                                  options=("--sections", ",".join(names)))
        self.assertEqual(code, 1, out)
        self.assertIn("## Decisões", out)

    def test_two_flows_two_tables(self):
        lines, h = table(EXAMPLE)
        second = "\n".join(lines[h:h + 6])
        both = EXAMPLE.replace("| Field | Who", second.replace("::", "::cancel flow ") + "\n\n| Field | Who")
        self.assertIn("8 rows", self.ready(paid(both)))
        self.refused(paid(both.replace("::cancel flow double click", "")), "row 1, Same request again")


class Fields(Case):
    def test_every_written_field_is_listed(self):
        self.refused(paid(EXAMPLE.replace("| `payments.key` | none: new field | new |\n", "")), "payments.key", "fields table")

    def test_a_write_names_its_fields(self):
        self.refused(paid(EXAMPLE.replace("write `payments.status` = done, `payments.receipt_number`", "write the result")),
                     "row 4", "table.field")

    def test_no_fields_table(self):
        cut = re.sub(r"^\| Field \|.*?\n\n", "", EXAMPLE, flags=re.M | re.S)
        self.refused(paid(cut), "fields table")

    def test_readers_can_be_opened(self):
        row = "| `payments.receipt_number` | customer page (src/orders/page.ts:52) | same |"
        for readers in ("", "none", "several screens", "<who>"):
            with self.subTest(readers):
                self.refused(paid(EXAMPLE.replace(row, f"| `payments.receipt_number` | {readers} | same |")),
                             "payments.receipt_number")

    def test_a_changed_meaning_is_a_decision(self):
        changed = "| changed: decision 1 |"
        for bad in ("| changed |", "| changed: see below |", "| changed: decision 9 |", "| changed: decision 2 |", "| other |", "| |"):
            with self.subTest(bad):
                self.refused(paid(EXAMPLE.replace(changed, bad)), "payments.status")

    def test_the_decision_says_why_not_a_new_field(self):
        silent = EXAMPLE.replace("b) a new field `cancel_requested`", "b) keep it").replace("with a new field, ", "")
        self.refused(paid(silent), "payments.status", "why not a new field")


class OneOwner(unittest.TestCase):
    def test_only_spec_bdd_describes_the_table(self):
        named = re.compile("|".join(PATHS[3:]), re.I)  # "a crash before X" is ordinary prose
        owners = {os.path.relpath(p, ROOT).split(os.sep)[2] for p in glob.glob(os.path.join(ROOT, "core", "**", "*.md"), recursive=True)
                  if named.search(read(p))}
        self.assertEqual(owners, {"spec-bdd"})

    def test_distributed_systems_points_to_it(self):
        text = read(ROOT, "core", "architecture", "distributed-systems", "SKILL.md")
        self.assertRegex(text, r"writes table[^.]*`spec-bdd`\s+step 3")


if __name__ == "__main__":
    unittest.main(verbosity=1)
