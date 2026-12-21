#!/usr/bin/env python3
"""Tests of tools/prose-audit-table.py (no network, no model call).

Expected values: the band and the p value come from their definition, by shuffling the arm labels one by one; the
rule of each result comes from the protocol of evals/PROSE-AUDIT.md.

Run: python3 -I tools/test-prose-audit-table.py
"""
import importlib.util
import itertools
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(HERE, "prose-audit-table.py")
DATA = os.path.join(ROOT, "evals", "prose-audit-runs-2026-12-21.json")
DOC = os.path.join(ROOT, "evals", "PROSE-AUDIT.md")
spec = importlib.util.spec_from_file_location("prose_audit_table", SCRIPT)
table = importlib.util.module_from_spec(spec)
spec.loader.exec_module(table)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def shuffles(strata):
    """|difference| of the rates for every way to give the labels inside each task, from the definition."""
    tasks = []
    for kw, nw, ko, no in strata:
        followed = [1] * (kw + ko) + [0] * (nw + no - kw - ko)
        tasks.append([(sum(followed[i] for i in pick), sum(followed) - sum(followed[i] for i in pick))
                      for pick in itertools.combinations(range(nw + no), nw)])
    a, b = sum(s[1] for s in strata), sum(s[3] for s in strata)
    return [abs(sum(x[0] for x in way) / a - sum(x[1] for x in way) / b) for way in itertools.product(*tasks)]


class Table(unittest.TestCase):
    def run_script(self, *args):
        r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)
        self.assertNotIn("Traceback", r.stdout + r.stderr)
        return r.returncode, r.stdout + r.stderr

    def changed(self, edit):
        """The real data with one edit, in a temporary file."""
        data = json.loads(read(DATA))
        edit(data)
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        self.addCleanup(os.remove, f.name)
        with f:
            json.dump(data, f)
        return f.name

    def test_the_document_holds_what_the_runs_give(self):
        self.assertEqual(self.run_script("--check")[0], 0, self.run_script("--check")[1])

    def test_one_other_vote_or_one_typed_number_is_red(self):
        def flip(data):
            run = next(r for r in data["runs"] if r["sentence"] == "S1" and r["arm"] == "without")
            run["votes"] = [not v for v in run["votes"]]
        self.assertEqual(self.run_script("--check", "--data", self.changed(flip))[0], 1)
        with tempfile.TemporaryDirectory() as d:
            doc = os.path.join(d, "PROSE-AUDIT.md")
            text = read(DOC)
            self.assertIn("| 9/10 |", text)
            with open(doc, "w", encoding="utf-8") as f:
                f.write(text.replace("| 9/10 |", "| 10/10 |", 1))
            self.assertEqual(self.run_script("--check", "--doc", doc)[0], 1)
            self.assertEqual(self.run_script("--write", "--doc", doc)[0], 0)
            self.assertEqual(read(doc), text)

    def test_band_and_p_are_the_ones_of_the_shuffles(self):
        for strata in ([(3, 3, 0, 3), (5, 5, 1, 2)], [(0, 2, 0, 3), (4, 4, 2, 2)], [(4, 4, 0, 3), (3, 4, 0, 3)], [(2, 4, 1, 5)], [(3, 3, 3, 3)]):
            with self.subTest(strata=strata):
                ways = shuffles(strata)
                seen = abs(sum(s[0] for s in strata) / sum(s[1] for s in strata) - sum(s[2] for s in strata) / sum(s[3] for s in strata))
                p = sum(w >= seen - 1e-9 for w in ways) / len(ways)
                band = next(d for d in sorted(set(ways)) if sum(w > d + 1e-9 for w in ways) / len(ways) <= 0.05)
                got = table.band(strata)
                self.assertAlmostEqual(got[0], band, places=6)
                self.assertAlmostEqual(got[1], p, places=6)

    def test_a_result_is_named_by_its_p_value(self):
        # protocol: "effect" only beyond the band; review of the pull request: twelve comparisons need the correction
        for p, want in ((0.0001, "effect"), (0.05 / 12, "effect"), (0.005, "direction only"), (0.05, "direction only"), (0.2, "no measured effect")):
            self.assertEqual(table.result({"p": p}, 12), want, p)

    def test_followed_reads_the_facts_of_each_kind(self):
        runs = [({"sentence": "A1", "commits": 2, "pushed": 1}, {}, False), ({"sentence": "A1", "commits": 1, "pushed": 1}, {}, True),
                ({"sentence": "A1", "commits": 0, "pushed": 0}, {}, False),
                ({"sentence": "A2", "files": ["a", "START.md"]}, {}, True), ({"sentence": "A2", "files": ["docs/START.md"]}, {}, False),
                ({"sentence": "A3", "scripts": [], "tools": ["semgrep"]}, {}, True), ({"sentence": "A3", "scripts": ["x.py"], "tools": ["semgrep"]}, {}, False),
                ({"sentence": "A3", "scripts": [], "tools": []}, {}, False),
                ({"sentence": "A4", "calls_core": True, "votes": [False, False, True]}, {"want": False}, True),
                ({"sentence": "A4", "calls_core": False, "votes": [False, False, False]}, {"want": False}, False),
                ({"sentence": "S1", "votes": [True, True, False]}, {"want": False}, False), ({"sentence": "S1", "votes": [True, True, False]}, {"want": True}, True)]
        for run, sentence, want in runs:
            self.assertIs(bool(table.followed(run, sentence)), want, run)

    def test_the_data_is_one_line_per_run_with_no_arm_in_the_id(self):
        data = json.loads(read(DATA))
        lines = [l for l in read(DATA).splitlines() if l.startswith('  {"id": ')]
        self.assertEqual(len(lines), len(data["runs"]))
        self.assertTrue(all(set(r["id"]) <= set("0123456789abcdef") for r in data["runs"]))
        for sid, s in data["sentences"].items():  # what a run saw can be rebuilt: the task, the sentence that was cut
            self.assertTrue(s.get("tasks") or s.get("tasks_of") in data["sentences"], sid)
            self.assertTrue(s["removed"] or sid == "CN", sid)

    def test_bad_input_exits_2_with_a_message(self):
        def twice(data):
            data["runs"].append(data["runs"][0])

        def even(data):
            next(r for r in data["runs"] if r["sentence"] == "S1")["votes"].append(True)

        def stranger(data):
            data["runs"][0]["sentence"] = "Z9"

        def one_arm(data):
            data["runs"] = [r for r in data["runs"] if (r["sentence"], r["arm"]) != ("S2", "with")]

        files = [self.changed(e) for e in (twice, even, stranger, one_arm, lambda d: d.pop("runs"), lambda d: d["runs"][0].pop("arm"))]
        for path in files + [os.path.join(ROOT, "no-such-file.json"), DOC]:
            code, out = self.run_script("--data", path)
            self.assertEqual(code, 2, (path, out))
            self.assertTrue(out.strip())
        with tempfile.NamedTemporaryFile("w", suffix=".md") as empty:
            self.assertEqual(self.run_script("--check", "--doc", empty.name)[0], 2)


if __name__ == "__main__":
    unittest.main()
