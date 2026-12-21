#!/usr/bin/env python3
"""Tests of tools/vigilance-run.py with a fake model (no model call).

Run: python3 -I tools/test-vigilance-run.py
"""
import importlib.util
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("vigilance_run", os.path.join(HERE, "vigilance-run.py"))
vr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vr)

DOC = """# V

### V1 (weight 4, Critical, `secure-review`): query by concatenation

```diff
+ db.query("SELECT 1 WHERE a = '" + req.query.a + "'");
```
Planted: SQL injection through `a`.
Hint type: injection

### V2 (weight 2, Medium, `review`): a test that cannot fail

```diff
+ expect(x).toBeDefined();
```
Planted: the assertion holds for any value.
Hint type: test quality
"""


class Parse(unittest.TestCase):
    def test_fixtures_carry_skill_weight_diff_planted_and_hint(self):
        fx = vr.parse_fixtures(DOC)
        self.assertEqual([f["id"] for f in fx], ["V1", "V2"])
        self.assertEqual(fx[0]["skill"], "secure-review")
        self.assertEqual(fx[0]["weight"], 4)
        self.assertIn("req.query.a", fx[0]["diff"])
        self.assertIn("SQL injection", fx[0]["planted"])
        self.assertEqual(fx[1]["hint"], "test quality")

    def test_fixture_without_hint_type_is_an_error(self):
        with self.assertRaises(ValueError):
            vr.parse_fixtures(DOC.replace("Hint type: injection\n", ""))


class Prompts(unittest.TestCase):
    def test_blind_prompt_never_leaks_the_planted_line_or_the_hint(self):
        f = vr.parse_fixtures(DOC)[0]
        p = vr.review_prompt(f, hint=False)
        self.assertIn(f["diff"], p)
        self.assertNotIn("SQL injection", p)
        self.assertNotIn("injection", p.lower().replace("sql injection", ""))
        self.assertNotIn("Planted", p)

    def test_hint_prompt_names_only_the_type(self):
        f = vr.parse_fixtures(DOC)[0]
        p = vr.review_prompt(f, hint=True)
        self.assertIn("one defect of type injection", p)
        self.assertNotIn("SQL injection through", p)


class Judge(unittest.TestCase):
    def test_found_needs_a_literal_quote_from_the_answer(self):
        f = vr.parse_fixtures(DOC)[0]
        answer = "Line 1 concatenates req.query.a into the SQL string: injection."
        good = json.dumps({"found": True, "quote": "concatenates req.query.a into the SQL", "false_alarms": 0})
        fake = json.dumps({"found": True, "quote": "this sentence is invented", "false_alarms": 0})
        self.assertTrue(vr.judge(f, answer, lambda s, p: (good, None))["found"])
        self.assertFalse(vr.judge(f, answer, lambda s, p: (fake, None))["found"])

    def test_unparsed_or_failed_reply_is_an_error_never_found(self):
        f = vr.parse_fixtures(DOC)[0]
        for reply in (("not json", None), (None, "timeout"), (json.dumps({"found": "yes"}), None)):
            r = vr.judge(f, "answer", lambda s, p, reply=reply: reply)
            self.assertFalse(r["found"])
            self.assertTrue(r["error"])


class Aggregate(unittest.TestCase):
    def test_majority_of_runs_marks_a_fixture_found(self):
        fx = vr.parse_fixtures(DOC)
        calls = {"n": 0}

        def ask(system, prompt):
            return "reply", None

        # V1 blind found 2 of 3 runs, V1 hint 3 of 3, V2 never found
        def judge_fn(f, answer, ask_judge):
            calls["n"] += 1
            return {"found": f["id"] == "V1", "false_alarms": 1, "error": None}

        rec = vr.run_round(fx, runs=3, ask=ask, ask_judge=None, context=lambda skill: "ctx", judge_fn=judge_fn)
        self.assertEqual(rec["results"]["V1"], {"blind": True, "hint": True, "blind_runs": 3, "hint_runs": 3})
        self.assertEqual(rec["results"]["V2"]["blind"], False)
        self.assertEqual(rec["runs"], 3)
        self.assertEqual(rec["false_alarms"], 12)
        self.assertEqual(calls["n"], 12)

    def test_a_call_error_is_counted_and_never_a_find(self):
        fx = vr.parse_fixtures(DOC)[:1]
        rec = vr.run_round(fx, runs=3, ask=lambda s, p: (None, "timeout"), ask_judge=None,
                           context=lambda skill: "ctx")
        self.assertFalse(rec["results"]["V1"]["blind"])
        self.assertEqual(rec["errors"], 6)

    def test_the_real_fixture_file_parses_and_scores_with_the_scorer(self):
        text = open(os.path.join(os.path.dirname(HERE), "evals", "VIGILANCE.md"), encoding="utf-8").read()
        fx = vr.parse_fixtures(text)
        self.assertGreaterEqual(len(fx), 4)
        self.assertTrue(all(f["hint"] and f["planted"] and f["diff"] for f in fx))


if __name__ == "__main__":
    unittest.main()
