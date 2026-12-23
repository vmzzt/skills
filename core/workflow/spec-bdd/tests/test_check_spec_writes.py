#!/usr/bin/env python3
"""check_spec.py and the writes table (spec-bdd Step 3, references/writes-table.md).

The expected values come from the rule, not from the script: every spec says whether it has an external effect; with
one, each effect has its row and each row closes seven paths, in closed forms that need no guess about a sentence.
The base text is the example the reference tells the agent to copy. FourFailures holds the holes that reviews found
one by one; ReviewFindings holds the attacks that passed the first version of the checker.

Run: python3 -I core/workflow/spec-bdd/tests/test_check_spec_writes.py
"""
import contextlib
import glob
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SCRIPT = os.path.join(HERE, "scripts", "check_spec.py")
CHECK_MATRIX = os.path.join(os.path.dirname(HERE), "deliver-task", "scripts", "check_matrix.py")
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


def spec(body="External effect: none", then=THEN, decisions=DECISIONS):
    """A complete spec with no external effect; `body` goes under the title."""
    return f"# Spec: TRK-77 orders\n\n{body}\n\n## Scenarios\n\n{SCENARIO.replace(THEN, then)}\n{REST}\n{decisions}"


def paid(example=EXAMPLE):
    """The same spec with the example of the reference in it (it brings its own decisions)."""
    return spec(example, decisions="")


def table(text, k=0):
    """(lines, index of the header) of the writes table number k + 1."""
    lines = text.split("\n")
    return lines, [i for i, x in enumerate(lines) if x.startswith("| # | Write or call")][k]


def cells(line):
    return line.strip().strip("|").split("|")


def cell(row, path, text=EXAMPLE):
    lines, h = table(text)
    return cells(lines[h + 1 + row])[2 + PATHS.index(path)].strip()


def with_cell(row, path, value, text=EXAMPLE, k=0):
    """The example with one cell of the writes table replaced; path "Write or call" is the second column."""
    lines, h = table(text, k)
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


def without_row(n, text=EXAMPLE):
    """The example with row n of the first table out and the next rows renumbered."""
    lines, h = table(text)
    del lines[h + 1 + n]
    i = h + 1 + n
    while lines[i].startswith("|"):
        lines[i] = re.sub(r"^\| \d+", f"| {i - h - 1}", lines[i])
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
        ask = spec("")
        with tempfile.TemporaryDirectory(prefix="writes-") as d:
            for text, code in ((spec(), 0), (spec("External effect: charge card"), 1), (None, 2), (ask, 3)):
                p = os.path.join(d, f"spec-{code}.md")
                if text is not None:
                    with open(p, "w", encoding="utf-8") as f:
                        f.write(text)
                r = subprocess.run([sys.executable, "-I", SCRIPT, p], capture_output=True, text=True)
                self.assertEqual((r.returncode, "Traceback" in r.stderr), (code, False), r.stdout + r.stderr)
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "writes_table.py")], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertIn("check_spec.py", r.stderr)


NOTE = "writes table: 4 effects, 8 rows, 7 paths each, 5 fields"


class Example(Case):
    def test_the_example_passes_as_written(self):
        self.assertIn(NOTE, self.ready(paid()))

    def test_the_answers_of_the_behavior_case_say_the_same(self):
        """The trap case of evals/spec-bdd: its reference answer passes the checker, the naive one is stopped by it."""
        trap = re.split(r"^## B\d+: ", read(ROOT, "evals", "spec-bdd", "behavior.md"), flags=re.M)[2]
        good, naive = (re.search(label + r" answer:\n```text\n(.*?)^```$", trap, re.M | re.S).group(1) for label in ("Reference", "Naive"))
        self.assertIn(NOTE, self.ready(paid(good)))
        self.refused(spec("External effect: charge card, issue receipt\n\n## Writes\n\n" + naive), "no table")


class FourFailures(Case):
    """The holes of the four repair rounds, in the vocabulary of the example."""

    def test_crash_and_resume_are_not_in_the_table(self):
        self.refused(paid(without_column("Crash after", without_column("Crash before"))),
                     "Crash before: no column", "Crash after: no column")
        self.refused(paid(with_cell(2, "Crash after", "")), "row 2, Crash after: empty")

    def test_receipt_born_after_the_cancel(self):
        self.refused(paid(without_column("Opposite request midway")), "Opposite request midway: no column")
        for bad in ("", "n/a", "n/a: the button is off"):
            with self.subTest(bad):
                self.refused(paid(with_cell(3, "Opposite request midway", bad)), "row 3, Opposite request midway")

    def test_order_cancelled_twice(self):
        self.refused(paid(without_column("Opposite request twice")), "Opposite request twice: no column")
        self.refused(paid(with_cell(4, "Opposite request twice", "")), "row 4, Opposite request twice: empty")

    def test_field_reused_for_another_job(self):
        reused = EXAMPLE.replace("| `payments.started_at` | none: new field | new |",
                                 "| `payments.paid_at` | customer page (src/orders/page.ts:52) | changed |")
        reused = reused.replace("`payments.key`, `payments.started_at` |", "`payments.key`, `payments.paid_at` |")
        self.refused(paid(reused), "payments.paid_at", "decision")


class ReviewFindings(Case):
    """One test per finding of the review of the first version; each attack passed with exit 0."""

    def test_1_each_declared_effect_has_its_row(self):
        self.refused(paid(without_row(3)), "`issue receipt` is an external effect and has no row")
        self.refused(paid(EXAMPLE.replace("External effect: charge card, ", "External effect: ")), "row 2", "`External effect:` line")

    def test_2_a_field_is_compared_by_its_name(self):
        write = "write `payments.status` = paying, `payments.key`, `payments.started_at`"
        self.refused(paid(with_cell(1, "Write or call", write + ", `paid_at`")), "paid_at: written by")
        self.refused(paid(with_cell(1, "Write or call", write + ", `payments.notes[].number`")), "payments.notes[].number: written by")
        self.refused(paid(with_cell(1, "Write or call", write + ", `items[].price`")), "items[].price: written by")
        self.ready(paid(with_cell(1, "Write or call", write.replace("payments.started_at", "started_at"))))
        self.ready(paid(EXAMPLE.replace("| `payments.started_at` | none", "| `started_at` | none")))
        self.ready(paid(EXAMPLE.replace("payments.", "order-payments.")))

    def test_2_an_ambiguous_name_asks_for_the_table(self):
        two = EXAMPLE.replace("| `payments.key` | none", "| `orders.started_at` | none: new field | new |\n| `payments.key` | none")
        two = two.replace("`payments.key`, `payments.started_at` |", "`payments.key`, `started_at` |")
        self.refused(paid(two), "orders.started_at, payments.started_at", "write the table")
        other = EXAMPLE.replace("| `payments.started_at` | none", "| `orders.started_at` | none")
        self.refused(paid(other), "payments.started_at: written by")

    def test_2_a_call_row_that_also_saves(self):
        for act in ("call the tax registry: issue the receipt, then save the time in `payments.paid_at`",
                    "call issue receipt with key `payments.key`, then save `payments.paid_at`", "call issue receipt and save `payments.paid_at`"):
            with self.subTest(act):
                self.refused(paid(with_cell(3, "Write or call", act)), "row 3", "`write` row of its own")

    def test_3_each_cell_has_its_own_test(self):
        self.refused(paid(with_cell(3, "Opposite request midway", cell(2, "Opposite request midway"))),
                     "row 3, Opposite request midway: same test as table 1, row 2, Opposite request midway")
        self.refused(paid(with_cell(3, "Crash before", cell(2, "Crash after"))), "row 3, Crash before: same test")
        self.refused(paid(with_cell(3, "Opposite request twice", "cancelled: x; ./tests/x/../pay.spec.ts::\"cancel while the receipt is issued\".")),
                     "row 3, Opposite request twice: same test")
        self.refused(paid(with_cell(2, "Crash after", cell(2, "Crash after"), k=1)), "table 2, row 2, Crash after: same test")

    def test_4_impossible_has_a_closed_list_of_reasons(self):
        attacks = ("the screen is locked while the job runs (src/orders/page.ts:40)", "the button is disabled (src/orders/page.ts:40)",
                   "the page hides the link (src/orders/page.ts:40)", "the interface blocks it (src/orders/page.ts:40)",
                   "the form cannot be sent (src/orders/page.ts:40)", "nobody cancels inside those 40 seconds (src/orders/cancel.ts:12)",
                   "rare, see row 2", "same transaction as row 2", "transaction", "transaction (see the code)", "",
                   "lock: the screen is locked (src/orders/page.ts:40)", "lock screen (src/orders/page.ts:40)",
                   "`lock` `screen` (src/orders/page.ts:40)", "transaction page (src/orders/page.ts:40)", "lock (src/orders/page.ts:40), the button is off")
        for why in attacks:
            with self.subTest(why):
                self.refused(paid(with_cell(3, "Opposite request midway", "impossible: " + why)), "row 3, Opposite request midway", "only accepted form")
        self.refused(paid(with_cell(3, "Read midway", "impossible: lock orders (src/pay.ts:12)")), "a name of one plain word (`lock orders`) stays out")
        for why in ("constraint `payments_order_id` (migrations/012_payments.sql:8)", "lock `payment_job` (src/pay.ts:12)",
                    "transaction (src/pay.ts:20)", "idempotency key `payments.key` (src/pay.ts:30)", "lock paymentJob (src/pay.ts:12)",
                    "constraint uq-orders (migrations/012_payments.sql:8)"):
            with self.subTest(why):
                self.ready(paid(with_cell(3, "Read midway", "impossible: " + why)))

    def test_5_the_question_does_not_depend_on_a_verb(self):
        """With no line it is always one question; with the line no sentence raises it."""
        sentences = ("Then the order is refunded", "Then the invoice is cancelled", "Then the user is notified by e-mail", "Then a nota é cancelada",
                     "Then o pedido é estornado", "Then the card is billed once", "Then the job cancels the invoice", "Then a venda é lançada no ERP",
                     "Then the refund button is disabled", "Then the payout report is exported to CSV", "Then o motivo do estorno é obrigatório")
        for s in sentences:
            with self.subTest(s):
                code, out = self.run_spec(spec("", then=s))
                self.assertEqual((code, out.count("?")), (3, 1), out)
                for part in ("a)", "b)", "`External effect: none`"):
                    self.assertIn(part, out)
                self.assertEqual(self.ready(spec(then=s)), "spec ready: 1 scenarios, all sections present\n")

    def test_6_the_undo_has_its_rows(self):
        lines, h = table(EXAMPLE, 1)
        self.assertEqual([cells(x)[1].strip().split(" with")[0] for x in lines[h + 3:h + 5]], ["call void receipt", "call refund card"])
        self.assertIn("crash between the void and the refund", lines[h + 4])
        self.refused(paid("\n".join(lines[:h] + lines[h + 6:])), "`void receipt` is an external effect and has no row", "Opposite flow")

    def test_6_the_opposite_flow_is_named(self):
        line = "Opposite flow: table 2"
        for bad in ("", "Opposite flow: later", "Opposite flow: table 1", "Opposite flow: table 3", "Opposite flow: <where>"):
            with self.subTest(bad):
                self.refused(paid(EXAMPLE.replace(line, bad)), "`Opposite flow:`")
        for good in ("Opposite flow: task TRK-78", "Opposite flow: none"):
            with self.subTest(good):
                self.ready(paid(EXAMPLE.replace(line, good)))

    def test_7_the_line_is_read_in_every_form_or_is_an_error(self):
        for line in ("* External effect: charge card", "- External effect: charge card", "> External effect: charge card",
                     "**External effect:** charge card", "External effects: charge card", "external effect: `Charge card`."):
            with self.subTest(line):
                self.refused(spec(line), "## Writes, for charge card")
        for line in ("External effect (money): the card", "External effect", "External effect:", "External effect: <none | names>",
                     "External effect: none, charge card", "External effect: none: internal", "External effect: money: the card is charged",
                     "External effect: none\nExternal effect: charge card"):
            with self.subTest(line):
                self.refused(spec(line), "under the title" if "\n" in line or ":" not in line or "(" in line else "External effect")

    def test_7_the_gates_line_with_text_around(self):
        for gates in ("Gates: G0, G1, G2 (threat-model, money), G4, G5, G7, G8 sem PR", "Gates: G0, money, no G3", "**Gates**: G0 to G8, money row",
                      "Size: M   Risk: R3   Gates: G0 (dinheiro), without screen"):
            with self.subTest(gates):
                self.refused(spec(), "matrix", "Gates", matrix=req("pays", head=gates))


class ApprovedBeforeTheLine(Case):
    """A spec the owner approved before the line existed: an edit would make the OK stale for nothing."""

    def signed(self, text, matrix, label="Spec approved by owner at"):
        """The matrix with an approval of `text`, the digest printed by the real check_matrix.py."""
        with tempfile.TemporaryDirectory(prefix="writes-") as d:
            for name, body in (("spec.md", text), ("matrix.md", matrix)):
                with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                    f.write(body)
            r = subprocess.run([sys.executable, "-I", CHECK_MATRIX, os.path.join(d, "matrix.md"), "--digest", "--spec", os.path.join(d, "spec.md")],
                               capture_output=True, text=True, check=True)
        return matrix + f"\n{label}: 07/12 16:40 {r.stdout.strip()}\n"

    def test_approved_and_equal_passes_with_a_note(self):
        out = self.ready(spec(""), matrix=self.signed(spec(""), req("lists orders")))
        self.assertIn("do not edit the approved spec; the next delta adds the line", out)
        self.assertNotIn("WARNING", out)

    def test_another_label_is_no_approval(self):
        """Only the label check_matrix.py reads: the default, or the one of the profile at --base."""
        for label in ("Spec refused by owner at", "Awaiting owner OK since", "Brief approved by owner at", "OK do dono"):
            with self.subTest(label):
                code, out = self.run_spec(spec(""), self.signed(spec(""), req("lists orders"), label))
                self.assertEqual(code, 3, out)

    def test_the_label_of_the_profile_at_the_base(self):
        with tempfile.TemporaryDirectory(prefix="writes-") as d:
            def git(*a):
                subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.test", *a], check=True, capture_output=True)
            git("init", "-q")
            with open(os.path.join(d, "AGENTS.md"), "w", encoding="utf-8") as f:
                f.write("## Profile\nrecords:\n  matrix_approval_line: \"OK do dono\"\n")
            git("add", "."), git("commit", "-qm", "base")
            here = os.getcwd()
            os.chdir(d)
            try:
                for label, want in (("OK do dono", 0), ("Spec approved by owner at", 3)):
                    code, out = self.run_spec(spec(""), self.signed(spec(""), req("lists orders"), label), ("--base", "HEAD"))
                    self.assertEqual(code, want, out)
                self.assertEqual(self.run_spec(spec(""), req("lists orders"), ("--base", "nope"))[0], 2)
                code, out = self.run_spec(spec(""), self.signed(spec(""), req("lists orders"), "OK do dono"))   # no --base
                self.assertEqual(code, 3, out)
                self.assertIn("run again with --base <base>", out)
                self.assertNotIn("--base", self.run_spec(spec(""), req("lists orders"))[1])     # nothing signed: no hint
            finally:
                os.chdir(here)

    def test_the_question_says_why_an_approval_was_not_read(self):
        self.assertIn("--matrix", self.run_spec(spec(""))[1])
        with tempfile.TemporaryDirectory(prefix="writes-") as d:
            shutil.copytree(os.path.join(HERE, "scripts"), os.path.join(d, "spec-bdd", "scripts"))
            for name, body in (("s.md", spec("")), ("m.md", self.signed(spec(""), req("lists orders")))):
                with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                    f.write(body)
            r = subprocess.run([sys.executable, "-I", os.path.join(d, "spec-bdd", "scripts", "check_spec.py"), os.path.join(d, "s.md"),
                                "--matrix", os.path.join(d, "m.md")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("`deliver-task` is not installed", r.stdout)

    def test_approved_with_money_or_another_system_passes_with_a_warning(self):
        d3 = "\n| D3 | Which other system is involved? | {} |\n"
        for m, warn in ((req("two parallel payments charge once (double spend)"), True), (req("pays") + d3.format("the tax registry"), True),
                        *((req("lists") + d3.format(x), False) for x in ("not applicable: no other system; source: request", "none", "`n/a`", "Nenhum.", "-", "None: local")),
                        (req("lists") + d3.format("none of ours, the tax registry"), True)):
            with self.subTest(m):
                out = self.ready(spec(""), matrix=self.signed(spec(""), m))
                self.assertEqual("WARNING: close `## Writes` in the next delta" in out, warn, out)

    def test_approved_and_changed_is_a_new_spec(self):
        signed = self.signed(spec(""), req("lists orders"))
        for text, matrix in ((spec("", then="Then the page shows two totals"), signed), (spec(""), signed.replace("lists orders", "lists invoices"))):
            code, out = self.run_spec(text, matrix)
            self.assertEqual(code, 3, out)

    def test_no_approval_is_a_new_spec(self):
        signed = self.signed(spec(""), req("lists orders"))
        for m in (req("lists orders"), re.sub(r" sha256:\w+", "", signed), signed.replace("Spec approved", "> Spec approved")):
            with self.subTest(m):
                code, out = self.run_spec(spec(""), m)
                self.assertEqual(code, 3, out)


class Declared(Case):
    def test_the_matrix_declares_money(self):
        for m in (req("two parallel payments charge once (double spend)"), req("gasto duplo: dois pagamentos, uma cobrança")):
            with self.subTest(m):
                self.refused(spec(), "matrix", "double spend", matrix=m)
                code, out = self.run_spec(spec(""), m)
                self.assertEqual(code, 3, out)
                self.assertIn("The matrix says that money moves", out)

    def test_a_matrix_with_no_money_declares_nothing(self):
        for m in (req("the same key returns the stored order (replay)"),
                  req("rounds once", head="Size: S   Risk: R3   Gates: slow lane (money rule); R3 pure logic: no threat-model"),
                  req("lists orders", head="Size: S   Risk: R1   Gates: G0, G1; no money, no route"),
                  req("lists orders", head="Size: S   Risk: R1   Gates: G0, G1, sem dinheiro"),
                  req("double spend", head="Size: S   Risk: R1   Gates: G0").replace("S1 |", "out of scope |")):
            with self.subTest(m):
                self.ready(spec(), matrix=m)

    def test_none_with_a_writes_section(self):
        self.refused(paid(EXAMPLE.replace("External effect: charge card, issue receipt, void receipt, refund card", "External effect: none")), "## Writes")

    def test_the_line_counts_only_under_the_title(self):
        code, out = self.run_spec(spec("").replace("## Contract\n", "## Contract\n\nExternal effect: none\n"))
        self.assertEqual(code, 3, out)

    def test_the_question_does_not_hide_an_error(self):
        out = self.refused(spec("").replace("Finish line: none: no finish line yet\n", ""), "S1: 'Finish line")
        self.assertIn("a) yes", out)

    def test_the_example_specs_cost_one_line(self):
        for folder, n in ((WALK, 5), (os.path.join(WALK, "invoice-rounding"), 4)):
            with self.subTest(folder):
                out = self.ready(read(folder, "spec.md"), matrix=read(folder, "requirements.md"))
                self.assertEqual(out, f"spec ready: {n} scenarios, all sections present\n")

    def test_a_transfer_between_two_balances_of_ours(self):
        """A write may be the effect itself; there is no call."""
        lines, h = table(EXAMPLE)
        body = "\n".join(["External effect: move balance", "", "## Writes", "", "Final states: open; done; cancelled", "Opposite flow: none", ""]
                         + lines[h:h + 3]) + "\n\n| Field | Who else reads it | Meaning |\n|---|---|---|\n| accounts.balance | none: only this job | same |\n"
        text = with_cell(1, "Write or call", "write move balance: `accounts.balance` = balance - 10", body)
        self.assertIn("1 effects, 1 rows", self.ready(spec(text)))
        self.refused(spec(with_cell(1, "Write or call", "write `accounts.balance`", body)), "`move balance`")


class Cells(Case):
    def test_a_crash_and_the_late_answer_of_a_call_are_never_impossible(self):
        for row, path in ((1, "Crash before"), (3, "Crash after"), (3, "Late answer")):
            with self.subTest(path):
                self.refused(paid(with_cell(row, path, "impossible: transaction (src/pay.ts:10)")), f"row {row}, {path}: never impossible")

    def test_a_cell_names_its_test(self):
        self.refused(paid(with_cell(3, "Opposite request midway", "cancelled: the receipt is voided")),
                     "row 3, Opposite request midway", "path::name")

    def test_a_cell_opens_with_a_final_state(self):
        for vague in ("handled; tests/a.spec.ts::b", "tests/a.spec.ts::b", "not applicable: transaction (src/pay.ts:10)"):
            with self.subTest(vague):
                self.refused(paid(with_cell(3, "Opposite request midway", vague)), "row 3, Opposite request midway", "open, done, cancelled")

    def test_a_placeholder_is_an_empty_cell(self):
        for blank in ("<state>: <how>; <test>", "TBD", "todo", "?", "..."):
            with self.subTest(blank):
                self.refused(paid(with_cell(2, "Late answer", blank)), "row 2, Late answer: empty")

    def test_a_row_with_a_missing_cell(self):
        lines, h = table(EXAMPLE)
        lines[h + 2] = lines[h + 2].rsplit("|", 2)[0] + "|"
        self.refused(paid("\n".join(lines)), "row 1", "8 cells", "9")

    def test_rows_are_numbered_in_order_and_say_write_or_call(self):
        self.refused(paid(with_cell(4, "#", "7")), "row 7", "order")
        self.refused(paid(with_cell(3, "Write or call", "issue receipt")), "row 3", "`write` or `call`")

    def test_a_table_with_no_row(self):
        lines, h = table(EXAMPLE)
        self.refused(paid("\n".join(lines[:h + 2] + lines[h + 6:])), "the writes table has no row")

    def test_final_states_line(self):
        self.refused(paid(re.sub(r"^Final states:.*\n", "", EXAMPLE, flags=re.M)), "`Final states:`")

    def test_a_column_name_is_exact(self):
        self.refused(paid(EXAMPLE.replace("| Crash before | Crash after", "| Crash before the deploy | Crash after", 1)), "Crash before: no column")

    def test_translated_section_names(self):
        """--sections gives the names of the profile; the decisions are the last one."""
        names = ["Cenários", "Erros", "Arquivos", "Testes", "Contrato", "Ambiente", "Dados", "Entrega", "Sinais", "Fora", "Decisões"]
        text = paid()
        for en, br in zip(["Scenarios", "Error states", "Changes per file", "Tests that are born", "Contract", "Env per environment",
                           "Migration and data", "Rollout and rollback", "Observability", "Out of scope", "Decisions to confirm"], names):
            text = text.replace(f"## {en}\n", f"## {br}\n")
        for body, want in ((text, 0), (text.replace("| 1 | `payments.status` gains", "| 7 | `payments.status` gains"), 1)):
            code, out = self.run_spec(body, options=("--sections", ",".join(names)))
            self.assertEqual(code, want, out)
        self.assertIn("## Decisões", out)


class Backticks(Case):
    """A closed value in backticks or bold is the same value, in every column."""

    def test_the_late_answer_of_a_call_in_backticks(self):
        for act in ("`call charge card with key payments.key`", "`call` charge card with key `payments.key`", "**call** charge card"):
            text = with_cell(2, "Write or call", act)
            with self.subTest(act):
                self.ready(paid(text))
                self.refused(paid(with_cell(2, "Late answer", "impossible: lock (src/pay.ts:20)", text)), "row 2, Late answer: never impossible")

    def test_the_other_closed_columns(self):
        for old, new in (("| 2 | call", "| `2` | call"), ("| write `payments.status` = done", "| `write` `payments.status` = done"), ("| none: new field | new |", "| none: new field | `new` |"),
                         ("| changed: decision 1 |", "| `changed: decision 1` |"), ("| 1 | `payments.status` gains", "| `1` | `payments.status` gains"),
                         ("| impossible: transaction (src/pay.ts:20) |", "| `impossible: transaction (src/pay.ts:20)` |"),
                         ("| done: same key, one receipt;", "| `done`: same key, one receipt;"), ("| Crash before |", "| `Crash before` |"), ("| Field |", "| `Field` |")):
            with self.subTest(new):
                self.assertIn(old, EXAMPLE)
                self.assertIn(NOTE, self.ready(paid(EXAMPLE.replace(old, new))))


class Fields(Case):
    def test_every_written_field_is_listed(self):
        self.refused(paid(EXAMPLE.replace("| `payments.key` | none: new field | new |\n", "")), "payments.key", "fields table")

    def test_a_write_names_only_its_fields(self):
        for act in ("write the result", "write", "write move money: `payments.status`", "write the number, `payments.status`"):
            with self.subTest(act):
                self.refused(paid(with_cell(4, "Write or call", act)), "row 4")

    def test_a_malformed_write_is_one_error(self):
        out = self.refused(paid(with_cell(1, "Write or call", "write the number, `payments.status`")), "only the fields")
        self.assertNotIn("Late answer", out)

    def test_no_fields_table(self):
        self.refused(paid(re.sub(r"^\| Field \|.*?\n\n", "", EXAMPLE, flags=re.M | re.S)), "no fields table")

    def test_readers_can_be_opened(self):
        row = "| `payments.receipt_number` | customer page (src/orders/page.ts:52) | same |"
        for readers in ("", "none", "several screens", "<who>"):
            with self.subTest(readers):
                self.refused(paid(EXAMPLE.replace(row, f"| `payments.receipt_number` | {readers} | same |")), "payments.receipt_number: say who")

    def test_a_changed_meaning_is_a_decision(self):
        for bad in ("| changed |", "| changed: see below |", "| changed: decision 9 |", "| changed: decision 2 |", "| other |", "| |"):
            with self.subTest(bad):
                self.refused(paid(EXAMPLE.replace("| changed: decision 1 |", bad)), "payments.status")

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
