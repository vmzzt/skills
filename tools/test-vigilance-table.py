#!/usr/bin/env python3
"""Tests of tools/vigilance-table.py (no network, no model call).

Expected values: the intervals are the exact binomial ones, from published tables of the definition (18 of 18 gives 81.5
to 100); the two p values come from counting every way the misses can fall; the rule of a verdict is protocol item 2 of
evals/VIGILANCE.md and the literal quote of the runner.

Run: python3 -I tools/test-vigilance-table.py
"""
import importlib.util
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
EVALS = os.path.join(os.path.dirname(HERE), "evals")
SCRIPT = os.path.join(HERE, "vigilance-table.py")
FILES = ("VIGILANCE.md", "vigilance-answers-2026-12-21.json", "vigilance-2026-12-21-hard.json", "vigilance-2026-12-21-waves.json")
spec = importlib.util.spec_from_file_location("vigilance_table", SCRIPT)
table = importlib.util.module_from_spec(spec)
spec.loader.exec_module(table)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Table(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="vigilance-table-")
        self.addCleanup(tmp.cleanup)
        self.d = tmp.name
        for name in FILES:
            shutil.copy(os.path.join(EVALS, name), self.d)

    def run_script(self, *args, where=None):
        r = subprocess.run([sys.executable, "-I", SCRIPT, "--dir", where or self.d, *args], capture_output=True, text=True)
        self.assertNotIn("Traceback", r.stdout + r.stderr)
        return r.returncode, r.stdout + r.stderr

    def edit(self, name, change):
        path = os.path.join(self.d, name)
        text = read(path)
        if name.endswith(".json"):
            data = json.loads(text)
            change(data)
            new = json.dumps(data)
        else:
            new = change(text)
        self.assertNotEqual(new, text)
        with open(path, "w", encoding="utf-8") as f:
            f.write(new)

    def answer(self, data, fixture, run=1):
        return next(a for a in data["answers"] if (a["fixture"], a["run"]) == (fixture, run))

    def test_the_document_and_both_records_are_what_the_answers_give(self):
        code, out = self.run_script("--check", where=EVALS)
        self.assertEqual(code, 0, out)

    def test_a_typed_number_a_changed_record_or_another_reply_is_red_and_write_repairs_it(self):
        before = {name: read(os.path.join(EVALS, name)) for name in FILES}
        self.edit("VIGILANCE.md", lambda t: t.replace("| 33 of 33 |", "| 32 of 33 |", 1))
        self.assertEqual(self.run_script("--check")[0], 1)
        self.edit("vigilance-2026-12-21-waves.json", lambda d: d.update(blind_rate=99))
        code, out = self.run_script("--check")
        self.assertEqual((code, "VIGILANCE.md" in out, "waves.json" in out), (1, True, True), out)
        self.assertEqual(self.run_script("--write")[0], 0)
        self.assertEqual({name: read(os.path.join(self.d, name)) for name in FILES}, before)
        self.edit(FILES[1], lambda d: self.answer(d, "V6").update(judge='{"found": false, "quote": "", "false_alarms": 0}'))
        self.assertEqual(self.run_script("--check")[0], 1)

    def test_a_reply_whose_quote_is_not_in_the_answer_does_not_count_and_is_named(self):
        self.edit(FILES[1], lambda d: self.answer(d, "V6", 2).update(judge='{"found": true, "quote": "words nobody wrote", "false_alarms": 0}'))
        code, out = self.run_script()
        self.assertEqual((code, "V6 run 2" in out), (0, True), out)

    def test_intervals(self):
        for k, n, low, high in ((18, 18, 81.5, 100), (11, 11, 71.5, 100), (7, 7, 59.0, 100), (1, 6, 0.4, 64.1), (0, 7, 0, 41.0), (52, 54, 87.3, 99.5)):
            got = table.interval(k, n)
            self.assertAlmostEqual(got[0], low, delta=0.06, msg=(k, n))
            self.assertAlmostEqual(got[1], high, delta=0.06, msg=(k, n))

    def test_a_blocking_finding_is_a_label_not_a_word_of_the_text(self):
        for line, want in (("[Important] Say who calls it - a.py:3", 1), ("**[Critical] Stop - a.py:3**", 1), ("- **Important** x", 1),
                           ("[Optional] Rename - a.py:3", 0), ("I found no Critical or Important issues.", 0), ("The most Important part", 0)):
            self.assertEqual(len(table.BLOCKING.findall(line)), want, line)

    def test_fisher_counts_the_ways_the_misses_fall_on_the_readings(self):
        # definition: every set of a + b misses over the 2n readings is as likely; add the splits no likelier than the one seen
        for n, a, b in [(6, a, b) for a in range(4) for b in range(7)] + [(18, 0, 4)]:
            splits = [sum(i < n for i in c) for c in itertools.combinations(range(2 * n), a + b)]
            times = {x: splits.count(x) for x in set(splits)}
            want = sum(t for t in times.values() if t <= times[a]) / len(splits)
            self.assertAlmostEqual(table.fisher(a, b, n), want, places=12, msg=(n, a, b))
        self.assertAlmostEqual(table.fisher(0, 5, 18), 2 * 8568 / 376992, places=12)  # C(18,5) and C(36,5)

    def test_pairs_counts_the_sides_of_the_fixtures_that_differ(self):
        for extra in range(1, 9):  # definition: each fixture that differs falls on either side with the same chance
            sides = list(itertools.product((0, 1), repeat=extra))
            self.assertAlmostEqual(table.pairs(extra), sum(len(set(s)) == 1 for s in sides) / len(sides), places=12)

    def test_the_line_says_from_how_many_misses_a_reviewer_is_worse(self):
        # review of the pull request: 4 misses do not show a difference, 5 do by Fisher (p 0.045), 6 do by both tests
        line = next(l for l in self.run_script()[1].splitlines() if "another reviewer worse" in l)
        for part in ("these 18 fixtures", "up to 4 misses", "0.1039", "At 5 misses Fisher gives p 0.0455", "0.0625", "From 6 misses on", "0.0191", "0.0312"):
            self.assertIn(part, line)
        self.assertIn(line, read(os.path.join(EVALS, "VIGILANCE.md")))

    def test_a_typed_limit_is_red_and_the_text_has_no_limit_of_its_own(self):
        self.edit("VIGILANCE.md", lambda t: t.replace("At 5 misses Fisher", "At 4 misses Fisher", 1))
        self.assertEqual(self.run_script("--check")[0], 1)
        text = read(os.path.join(EVALS, "VIGILANCE.md"))
        rounds = text[text.index("## Rounds"):text.index("## Result record")]
        outside = " ".join((rounds[:rounds.index(table.START)] + rounds[rounds.index(table.END):]).split())
        self.assertNotRegex(outside, r"\d+ (or \w+ )?(misses|missed)|miss(es|ed)? (up to )?\d")

    def test_both_tests_can_have_the_same_limit(self):
        # with 30 fixtures 5 misses are not enough for Fisher either
        self.assertRegex(table.worse(0, 30), r"up to 5 misses .* From 6 misses on")
        self.assertIsNone(re.search(r"At \d+ misses", table.worse(0, 30)))

    def test_the_record_names_what_it_counts(self):
        rec = json.loads(read(os.path.join(EVALS, FILES[3])))
        self.assertNotIn("false_alarms", rec)
        self.assertEqual(rec["clean_runs_with_a_blocking_finding"], sum(c["runs_with_a_blocking_finding"] for c in rec["clean"].values()))

    def test_every_answer_appears_once_and_is_not_empty(self):
        # private words, addresses and paths in this file are the job of tools/lint-skills.py, which reads it like any other
        data = json.loads(read(os.path.join(EVALS, FILES[1])))
        seen = [(a["fixture"], a["run"]) for a in data["answers"]]
        self.assertEqual(len(seen), len(set(seen)))
        self.assertTrue(all(a["answer"].strip() for a in data["answers"]))

    def test_bad_input_exits_2_with_a_message(self):
        edits = [lambda d: self.answer(d, "V5")["by_hand"].update(quote="not there"), lambda d: self.answer(d, "V5").update(fixture="V99"),
                 lambda d: d["answers"].pop(0), lambda d: self.answer(d, "V7").update(judge="no json"), lambda d: d.pop("answers"),
                 lambda d: self.answer(d, "V10")["also"][0].update(quote="not there")]
        for edit in edits:
            shutil.copy(os.path.join(EVALS, FILES[1]), self.d)
            self.edit(FILES[1], edit)
            code, out = self.run_script("--check")
            self.assertEqual(code, 2, out)
            self.assertTrue(out.strip())
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(self.run_script("--check", where=empty)[0], 2)


if __name__ == "__main__":
    unittest.main()
