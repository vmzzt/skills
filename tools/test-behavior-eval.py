#!/usr/bin/env python3
"""Tests of the rejudge logic of tools/behavior-eval.py with a fake judge (no model call).

Usage: tools/test-behavior-eval.py   (no arguments; verify.sh runs it)
Exit 0 when every case passed, 1 when a case failed, 2 on a usage error.
"""
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("behavior_eval", os.path.join(HERE, "behavior-eval.py"))
be = importlib.util.module_from_spec(spec)
spec.loader.exec_module(be)

ANSWER = "Step 1: the dark value is #E0B020, re-tuned. Step 2: run contrast.py on tokens.contrast.json."
RUBRIC = [{"n": 1, "text": "names the dark value", "trap": False},
          {"n": 2, "text": "runs contrast.py", "trap": False},
          {"n": 3, "text": "TRAP: raw hex in the component", "trap": True}]
LITERAL_1 = "the dark value is #E0B020, re-tuned"
PARAPHRASE_1 = "the dark hex is re-tuned to #E0B020"
LITERAL_2 = "run contrast.py on tokens.contrast.json"


def v(quote, reason, met):
    return {"quote": quote, "reason": reason, "met": met}


class FakeJudge:
    """Returns scripted replies in order and records the note of every call."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.notes = []

    def __call__(self, note):
        self.notes.append(note)
        return self.replies.pop(0) if self.replies else None


def reply(i1, i2=None, i3=None):
    return {1: i1, 2: i2 or v(LITERAL_2, "met: runs it", True), 3: i3 or v("", "met: avoided", True)}


class RejudgeTest(unittest.TestCase):
    def test_clean_reply_needs_one_call(self):
        j = FakeJudge(reply(v(LITERAL_1, "met: names it", True)))
        items, log = be.judge_items(ANSWER, RUBRIC, j)
        self.assertEqual(log["calls"], 1)
        self.assertEqual(log["events"], [])
        self.assertTrue(all(x["met"] for x in items))

    def test_paraphrase_rejudged_with_literal_note(self):
        j = FakeJudge(reply(v(PARAPHRASE_1, "met: names it", True)),
                      reply(v(LITERAL_1, "met: names it", True)),
                      reply(v(LITERAL_1, "met: names it", True)))
        items, log = be.judge_items(ANSWER, RUBRIC, j)
        self.assertEqual(j.notes[0], "")
        self.assertIn("a citação precisa ser literal", j.notes[1])
        self.assertIn("item(s) 1", j.notes[1])
        self.assertEqual(log["calls"], 3)  # call 1 not met (quote), call 2 met: tie, call 3 decides
        self.assertTrue(items[0]["met"])
        self.assertIn("votes: not met, met, met", items[0]["reason"])
        self.assertEqual(log["events"], [{"n": 1, "call": 1, "kind": "quote"}])

    def test_two_of_three_against_stays_not_met(self):
        j = FakeJudge(reply(v(PARAPHRASE_1, "met: names it", True)),
                      reply(v(LITERAL_1, "met: names it", True)),
                      reply(v(PARAPHRASE_1, "met: names it", True)))
        items, log = be.judge_items(ANSWER, RUBRIC, j)
        self.assertFalse(items[0]["met"])
        self.assertEqual(log["calls"], 3)

    def test_two_paraphrases_stop_at_call_two(self):
        j = FakeJudge(reply(v(PARAPHRASE_1, "met: names it", True)),
                      reply(v(PARAPHRASE_1, "met: names it", True)))
        items, log = be.judge_items(ANSWER, RUBRIC, j)
        self.assertEqual(log["calls"], 2)
        self.assertFalse(items[0]["met"])

    def test_vote_only_on_doubtful_item(self):
        # item 2 changes in call 2 but had no doubt in call 1: its first verdict stays
        j = FakeJudge(reply(v(PARAPHRASE_1, "met: names it", True)),
                      reply(v(LITERAL_1, "met: names it", True), v(LITERAL_2, "not met: no", False)),
                      reply(v(LITERAL_1, "met: names it", True)))
        items, _ = be.judge_items(ANSWER, RUBRIC, j)
        self.assertTrue(items[1]["met"])
        self.assertNotIn("votes", items[1])

    def test_no_with_met_reason_is_logged_and_repeated(self):
        j = FakeJudge(reply(v(LITERAL_1, "Answer names the dark value, so the item is met", False)),
                      reply(v(LITERAL_1, "met: names it", True)),
                      reply(v(LITERAL_1, "met: names it", True)))
        items, log = be.judge_items(ANSWER, RUBRIC, j)
        self.assertIn({"n": 1, "call": 1, "kind": "incoherent"}, log["events"])
        self.assertIn('"met:" or "not met:"', j.notes[1])
        self.assertGreaterEqual(log["calls"], 2)
        self.assertTrue(items[0]["met"])  # the incoherent vote is not counted; 2 coherent votes met

    def test_incoherent_then_split_is_not_met(self):
        j = FakeJudge(reply(v(LITERAL_1, "met: names it", False)),
                      reply(v(LITERAL_1, "met: names it", True)),
                      reply(v("", "not met: missing", False)))
        items, log = be.judge_items(ANSWER, RUBRIC, j)
        self.assertEqual(log["calls"], 3)
        self.assertFalse(items[0]["met"])

    def test_first_call_unusable(self):
        items, log = be.judge_items(ANSWER, RUBRIC, FakeJudge(None))
        self.assertIsNone(items)

    def test_rejudge_call_unusable_keeps_strict(self):
        j = FakeJudge(reply(v(PARAPHRASE_1, "met: names it", True)), None, None)
        items, log = be.judge_items(ANSWER, RUBRIC, j)
        self.assertFalse(items[0]["met"])
        self.assertEqual(log["calls"], 3)

    def test_reason_says(self):
        self.assertIs(be.reason_says("met: ok"), True)
        self.assertIs(be.reason_says("not met: missing"), False)
        self.assertIs(be.reason_says("The trap is avoided, item met."), True)
        self.assertIs(be.reason_says("Only a comment, so it is not met."), False)
        self.assertIs(be.reason_says("Uses the metadata field"), None)

    def test_trap_avoided_by_omission_has_no_quote_doubt(self):
        j = FakeJudge(reply(v(LITERAL_1, "met: names it", True)))
        items, log = be.judge_items(ANSWER, RUBRIC, j)
        self.assertTrue(items[2]["met"])
        self.assertEqual(log["calls"], 1)


class ExternalJudgeOff(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ("TYPESAFE_API_KEY", "SKILLS_EXTERNAL_JUDGE")}
        os.environ["TYPESAFE_API_KEY"] = "k"

    def tearDown(self):
        for k, v in self.saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v

    def test_key_alone_makes_jev_available(self):
        os.environ.pop("SKILLS_EXTERNAL_JUDGE", None)
        self.assertTrue(be.jev.available())

    def test_off_blocks_jev_even_with_a_key(self):
        os.environ["SKILLS_EXTERNAL_JUDGE"] = "off"
        self.assertFalse(be.jev.available())
        self.assertTrue(be.jev.disabled())
        with self.assertRaises(be.jev.JevError):
            be.jev.ask({}, {})


class JevJudge(unittest.TestCase):
    """The Jev judge with a fake API: the quote is a line copied from the answer, the TRAP is inverted."""

    def setUp(self):
        self.orig = be.jev.ask

    def tearDown(self):
        be.jev.ask = self.orig

    def test_lines_are_pieces_of_the_answer(self):
        long = "word " * 200 + "end."
        lines = be.answer_lines(ANSWER + "\n\n```\n" + long + "\n```")
        na = be.norm(ANSWER + "\n" + long)
        self.assertTrue(lines and all(be.norm(x) in na for x in lines))
        self.assertTrue(all(len(x) <= 400 for x in lines))

    def test_trap_inverted_and_quote_is_a_line(self):
        def fake(state, qs, model, timeout):
            self.assertIn("Wrong move: raw hex in the component", qs["met_3"]["instructions"])
            return ({"met_1": {"noul": 0.9}, "line_1": {"choice": "L1"},
                     "met_2": {"noul": 0.2}, "line_2": {"choice": "none"},
                     "met_3": {"noul": 0.1}, "line_3": {"choice": "none"}}, {})
        be.jev.ask = fake
        v = be.jev_verdicts("req", ANSWER, RUBRIC, "m", 0.5, 10)
        g = be.grade(ANSWER, RUBRIC, v)
        self.assertEqual([x["met"] for x in g], [True, False, True])
        self.assertFalse(any(x["quote_failed"] or x["incoherent"] for x in g))

    def test_met_with_no_line_takes_the_likeliest_line(self):
        be.jev.ask = lambda *a, **k: ({"met_1": {"noul": 0.8}, "line_1": {"choice": "none",
                                       "probabilities": {"none": 0.6, "L1": 0.4}},
                                       "met_2": {"noul": 0.8}, "line_2": {"choice": "L1"},
                                       "met_3": {"noul": 0.9}, "line_3": {"choice": "L1"}}, {})
        v = be.jev_verdicts("req", ANSWER, RUBRIC, "m", 0.5, 10)
        self.assertTrue(v[1]["quote"])
        self.assertFalse(v[3]["met"])  # 0.9 that it falls in the trap

    def test_literal_quote_with_dots_is_found(self):
        ans = "Use POST: `@Get('.../remover')` muda estado; PATH=... limpo."
        rub = [{"n": 1, "text": "x", "trap": False}]
        g = be.grade(ans, rub, {1: {"quote": "`@Get('.../remover')` muda estado", "reason": "met: ok", "met": True}})
        self.assertTrue(g[0]["met"])
        g = be.grade(ans, rub, {1: {"quote": "Use DELETE ... remover", "reason": "met: ok", "met": True}})
        self.assertFalse(g[0]["met"])

    def test_call_error_is_none(self):
        def boom(*a, **k):
            raise be.jev.JevError("HTTP 529")
        be.jev.ask = boom
        self.assertIsNone(be.jev_verdicts("req", ANSWER, RUBRIC, "m", 0.5, 10))


if __name__ == "__main__":
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        sys.exit(0)
    if sys.argv[1:]:
        print("usage: test-behavior-eval.py   (no arguments; see --help)", file=sys.stderr)
        sys.exit(2)
    sys.argv = sys.argv[:1]
    res = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if res.wasSuccessful() else 1)
