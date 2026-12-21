#!/usr/bin/env python3
"""Tests of the rejudge logic of tools/behavior-eval.py with a fake judge (no model call).

Usage: tools/test-behavior-eval.py   (no arguments; verify.sh runs it)
Exit 0 when every case passed, 1 when a case failed, 2 on a usage error.
"""
import contextlib
import importlib.util
import io
import os
import shutil
import sys
import tempfile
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

    def test_key_alone_is_not_consent_for_auto(self):
        os.environ.pop("SKILLS_EXTERNAL_JUDGE", None)
        self.assertTrue(be.jev.available())  # an explicit --judge jev may run
        self.assertFalse(be.jev.auto_enabled())  # but `auto` never calls out on a key alone

    def test_opt_in_enables_auto(self):
        os.environ["SKILLS_EXTERNAL_JUDGE"] = "jev"
        self.assertTrue(be.jev.auto_enabled())
        del os.environ["TYPESAFE_API_KEY"]
        self.assertFalse(be.jev.auto_enabled())

    def test_off_beats_opt_in(self):
        os.environ["SKILLS_EXTERNAL_JUDGE"] = "off"
        self.assertFalse(be.jev.auto_enabled())

    def test_off_blocks_jev_even_with_a_key(self):
        os.environ["SKILLS_EXTERNAL_JUDGE"] = "off"
        self.assertFalse(be.jev.available())
        self.assertFalse(be.jev.auto_enabled())
        self.assertTrue(be.jev.disabled())
        with self.assertRaises(be.jev.JevError):
            be.jev.ask({}, {}, consent=True)

    def test_ask_without_consent_never_goes_out(self):
        os.environ.pop("SKILLS_EXTERNAL_JUDGE", None)
        sent = []
        orig = be.jev.urllib.request.OpenerDirector.open
        be.jev.urllib.request.OpenerDirector.open = lambda *a, **k: sent.append(1) or (_ for _ in ()).throw(OSError("x"))
        try:
            with self.assertRaises(be.jev.JevError) as cm:
                be.jev.ask({}, {}, retries=1)
            self.assertIn("consent", str(cm.exception))
            self.assertEqual(sent, [])
            os.environ["SKILLS_EXTERNAL_JUDGE"] = "jev"  # opt-in env is consent
            with self.assertRaises(be.jev.JevError):
                be.jev.ask({}, {}, retries=1)
            self.assertEqual(sent, [1])
            sent.clear()
            os.environ.pop("SKILLS_EXTERNAL_JUDGE")
            with self.assertRaises(be.jev.JevError):
                be.jev.ask({}, {}, retries=1, consent=True)  # explicit flag is consent
            self.assertEqual(sent, [1])
        finally:
            be.jev.urllib.request.OpenerDirector.open = orig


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
        def fake(state, qs, model, timeout, **kw):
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

    def test_invalid_noul_or_unknown_line_is_no_verdict(self):
        for p, choice in (("0.9", "L1"), (True, "L1"), (float("nan"), "L1"), (0.9, "L0")):
            with self.subTest(p=p, choice=choice):
                be.jev.ask = lambda *a, **k: ({"met_1": {"noul": p}, "line_1": {"choice": choice}}, {})
                self.assertIsNone(be.jev_verdicts("req", ANSWER, RUBRIC[:1], "m", 0.5, 10))

    def test_call_error_is_none(self):
        def boom(*a, **k):
            raise be.jev.JevError("HTTP 529")
        be.jev.ask = boom
        self.assertIsNone(be.jev_verdicts("req", ANSWER, RUBRIC, "m", 0.5, 10))


class JudgeSchema(unittest.TestCase):
    """A verdict outside the schema is no verdict: met must be a JSON boolean."""

    def test_text_false_is_not_a_verdict(self):
        rubric = [{"n": 1, "text": "explains A", "trap": False}]
        for bad in ('"false"', '"true"', "1", "null"):
            raw = '{"items": [{"n": 1, "met": %s, "quote": "A", "reason": "explanation"}]}' % bad
            self.assertIsNone(be.judge_parse(raw, rubric), bad)

    def test_boolean_verdict_is_parsed(self):
        rubric = [{"n": 1, "text": "explains A", "trap": False}]
        got = be.judge_parse('{"items": [{"n": 1, "met": false, "quote": "A", "reason": "x"}]}', rubric)
        self.assertIs(got[1]["met"], False)


class Escalation(unittest.TestCase):
    """An unsure Jev item whose escalation gives no valid verdict fails the scenario, never passes."""

    def test_escalation_timeout_is_an_error(self):
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "SKILL.md"), "w") as f:
                f.write("Check the source.\n")
            scen = {"id": "B1", "title": "demo", "input": "check the source",
                    "rubric": [{"n": 1, "text": "Reads the source", "trap": False}]}
            models = {"judge": "jev", "standard": "s", "mechanical": "m", "threshold": 0.5, "escalate": "m",
                      "band": (0.2, 0.8)}
            orig_jev, orig_claude = be.jev_verdicts, be.claude
            be.jev_verdicts = lambda *a, **k: {1: {"n": 1, "p": 0.51, "met": True, "quote": "source",
                                                   "reason": "met: source"}}
            be.claude = lambda *a, **k: (None, "timeout")
            try:
                rec = be.run_one("demo", "quality", d, scen, models, 1, answer="read the source")
            finally:
                be.jev_verdicts, be.claude = orig_jev, orig_claude
            self.assertTrue(rec.get("error"), rec)
            self.assertFalse(any(i.get("met") for i in rec.get("items", [])))
        finally:
            shutil.rmtree(d)


BEHAVIOR_MD = """# Behavior: demo

## B1: demo scenario

Input:
```text
{input}
```

Rubric:
1. Names the dark value.
2. Runs contrast.py.
3. Gives the order of steps.
4. TRAP: raw hex in the component; met when the answer does not do it

## B2: second scenario

Input:
```text
{input}
```

Rubric:
1. Names the dark value.
2. Runs contrast.py.
3. Gives the order of steps.
4. TRAP: raw hex in the component; met when the answer does not do it
"""


class CacheAndFlags(unittest.TestCase):
    """main() on a tiny fake repo, with a fake `claude` (no model call)."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.skill = os.path.join(self.d, "core", "workflow", "demo")
        os.makedirs(os.path.join(self.skill))
        os.makedirs(os.path.join(self.d, "evals", "demo"))
        os.makedirs(os.path.join(self.d, "install"))
        with open(os.path.join(self.d, "install", "roles.claude-code.yaml"), "w") as f:
            f.write("mechanical: m-small\nstandard: m-mid\n")
        self.write_skill("version one")
        self.write_case("the request")
        self.cache = os.path.join(self.d, "cache")
        self.out = os.path.join(self.d, "BEHAVIOR.md")
        self.orig = be.claude
        self.orig_which = be.shutil.which
        be.shutil.which = lambda name: "/bin/claude"
        self.saved_key = {k: os.environ.pop(k, None) for k in ("TYPESAFE_API_KEY", "SKILLS_EXTERNAL_JUDGE")}

        def fake(model, system, prompt, timeout):
            if system == be.RUN_SYSTEM:
                return ANSWER, None
            items = [{"n": n, "quote": LITERAL_1 if n != 4 else "", "reason": "met: ok", "met": True}
                     for n in (1, 2, 3, 4)]
            import json
            return json.dumps({"items": items}), None
        be.claude = fake

    def tearDown(self):
        be.claude = self.orig
        be.shutil.which = self.orig_which
        for k, v in self.saved_key.items():
            if v is not None:
                os.environ[k] = v
        shutil.rmtree(self.d)

    def write_skill(self, body):
        with open(os.path.join(self.skill, "SKILL.md"), "w") as f:
            f.write(f"---\nname: demo\ndescription: d\n---\n{body}\n")

    def write_case(self, text):
        with open(os.path.join(self.d, "evals", "demo", "behavior.md"), "w") as f:
            f.write(BEHAVIOR_MD.format(input=text))

    def main(self, *args):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            rc = be.main(["--root", self.d, "--cache", self.cache, "--out", self.out, "--jobs", "1",
                          "--judge", "claude", *args])
        return rc, err.getvalue()

    def test_input_fence_preserves_examples_of_scenario_headings(self):
        p = os.path.join(self.d, "evals", "demo", "behavior.md")
        with open(p, encoding="utf-8") as f:
            current = f.read()
        current = current.replace("```text\nthe request\n```",
                                  "````text\n```\n## B99: example\n`````")
        with open(p, "w", encoding="utf-8") as f:
            f.write(current)
        self.assertEqual(self.main("--check")[0], 0)
        self.assertIn("## B99: example", be.parse_behavior(p)[0]["input"])

    def test_empty_answer_never_reaches_the_judge_or_replaces_the_report(self):
        calls = []

        def blank(model, system, prompt, timeout):
            calls.append(system)
            return " \n", None

        be.claude = blank
        with open(self.out, "w") as f:
            f.write("previous report")
        code, err = self.main()
        self.assertEqual(code, 2)
        self.assertIn("no valid verdict", err)
        self.assertEqual(calls, [be.RUN_SYSTEM, be.RUN_SYSTEM])
        with open(self.out) as f:
            self.assertEqual(f.read(), "previous report")
        self.assertFalse(os.path.exists(os.path.join(self.cache, "results.json")))

    def test_context_symlink_is_refused_before_any_call(self):
        ref = os.path.join(self.skill, "references")
        os.makedirs(ref)
        os.symlink("../SKILL.md", os.path.join(ref, "guide.md"))
        be.claude = lambda *a: self.fail("called judge with linked input")
        code, err = self.main()
        self.assertEqual(code, 2)
        self.assertIn("symlink", err)

    def test_ambiguous_judge_reply_is_unusable(self):
        import json
        rubric = [{"n": 1}]
        item = {"n": 1, "met": True, "quote": "evidence", "reason": "met"}
        for raw in ("note " + json.dumps({"items": [item]}),
                    json.dumps({"items": [item, item]}),
                    '{"items":[{"n":1,"met":false,"met":true,"quote":"x","reason":"x"}]}'):
            with self.subTest(raw=raw):
                self.assertIsNone(be.judge_parse(raw, rubric))

    def test_run_then_report_only_ok(self):
        self.assertEqual(self.main()[0], 0)
        self.assertEqual(self.main("--report-only")[0], 0)

    def test_report_header_names_the_judge_that_ran(self):
        # BEHAVIOR.md records the judge each verdict came from: a run with --judge claude never
        # describes the Jev protocol (one Noul and one evidence Choice, escalation) it did not use
        self.assertEqual(self.main()[0], 0)
        row = [l for l in open(self.out, encoding="utf-8") if l.startswith("| Judge")][0]
        self.assertNotIn("Jev", row)
        self.assertNotIn("Noul", row)
        self.assertIn("--judge claude", row)
        self.assertFalse([l for l in open(self.out, encoding="utf-8") if l.startswith("| Escalated items")])

    def test_report_only_with_no_results_fails(self):
        rc, err = self.main("--report-only")
        self.assertEqual(rc, 1)
        self.assertIn("demo/B1", err)

    def test_changed_skill_text_is_not_reused(self):
        self.assertEqual(self.main()[0], 0)
        self.write_skill("version two")
        rc, err = self.main("--report-only")
        self.assertEqual(rc, 1)
        self.assertIn("another version", err)

    def test_answer_of_an_old_text_is_not_stored_as_the_new_one(self):
        # the SKILL.md changes while the model answers: the answer belongs to the text of its prompt,
        # never to the key of the text on disk at the end of the call
        inner = be.claude

        def edits_during_the_answer(model, system, prompt, timeout):
            if system == be.RUN_SYSTEM:
                self.write_skill("version two")
            return inner(model, system, prompt, timeout)
        be.claude = edits_during_the_answer
        self.main()
        be.claude = inner
        rc, err = self.main("--report-only")
        self.assertEqual(rc, 1, err)

    def test_changed_case_text_is_not_reused(self):
        self.assertEqual(self.main()[0], 0)
        self.write_case("a different request")
        self.assertEqual(self.main("--report-only")[0], 1)

    def test_changed_model_is_not_reused(self):
        self.assertEqual(self.main()[0], 0)
        self.assertEqual(self.main("--report-only", "--model", "m-other")[0], 1)

    def test_changed_rubric_is_not_reused(self):
        self.assertEqual(self.main()[0], 0)
        path = os.path.join(self.d, "evals", "demo", "behavior.md")
        text = open(path).read().replace("Runs contrast.py.", "Runs the contrast script.")
        open(path, "w").write(text)
        self.assertEqual(self.main("--report-only")[0], 1)

    def test_missing_claude_cli_exits_2_and_writes_nothing(self):
        be.shutil.which = lambda name: None
        rc, err = self.main()
        self.assertEqual(rc, 2)
        self.assertIn("claude", err)
        self.assertFalse(os.path.exists(self.cache))
        self.assertFalse(os.path.exists(self.out))

    def _cfg_records(self):
        import json
        return json.load(open(os.path.join(self.cache, "results.json")))

    def test_changed_judge_settings_are_not_reused(self):
        self.assertEqual(self.main()[0], 0)
        self.assertEqual(self.main("--report-only")[0], 0)
        self.assertEqual(self.main("--report-only", "--judge-model", "m-other")[0], 1)
        rec = next(iter(self._cfg_records().values()))
        self.assertEqual(rec["judge_cfg"]["judge"], "claude")

    def test_record_judged_by_jev_is_stale_for_claude_and_for_other_threshold(self):
        import json
        self.assertEqual(self.main()[0], 0)
        path = os.path.join(self.cache, "results.json")
        data = json.load(open(path))
        for r in data.values():
            r["judge_cfg"] = be.judge_cfg("jev", "jev-latest", 0.5, "m-small")
        json.dump(data, open(path, "w"))
        self.assertEqual(self.main("--report-only")[0], 1)  # claude judge now: stale
        os.environ["TYPESAFE_API_KEY"] = "k"
        os.environ["SKILLS_EXTERNAL_JUDGE"] = "jev"
        def ro(*x):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return be.main(["--root", self.d, "--cache", self.cache, "--out", self.out, "--report-only", *x])
        self.assertEqual(ro(), 0)
        self.assertEqual(ro("--jev-threshold", "0.7"), 1)
        self.assertEqual(ro("--no-escalate"), 1)

    def test_auto_with_a_key_and_no_opt_in_never_calls_jev(self):
        os.environ["TYPESAFE_API_KEY"] = "k"
        called = []
        orig = be.jev.ask
        be.jev.ask = lambda *a, **k: called.append(1) or ({}, {})
        try:
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                rc = be.main(["--root", self.d, "--cache", self.cache, "--out", self.out, "--jobs", "1"])
        finally:
            be.jev.ask = orig
        self.assertEqual(rc, 0, err.getvalue())
        self.assertEqual(called, [])

    def test_explicit_jev_is_refused_when_off(self):
        os.environ["TYPESAFE_API_KEY"] = "k"
        os.environ["SKILLS_EXTERNAL_JUDGE"] = "off"
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            rc = be.main(["--root", self.d, "--cache", self.cache, "--out", self.out, "--judge", "jev"])
        self.assertEqual(rc, 2)

    def test_report_says_scripts_are_not_covered(self):
        # the answer sees script names only: the report says so and points to the script tests
        self.assertEqual(self.main()[0], 0)
        text = open(self.out, encoding="utf-8").read()
        self.assertIn("scripts by name only", text)

    def test_no_escalate_is_accepted(self):
        rc, err = self.main("--no-escalate")
        self.assertEqual(rc, 0, err)


class BelowTargetHistory(unittest.TestCase):
    """A skill not run in this report that was below target at its last measurement stays visible,
    with its value and date: "Below target: none" never hides it."""

    def rec(self, skill, scen, date, met, n=6):
        return {"skill": skill, "scenario": scen, "date": date, "run_model": "m", "judge_model": "j",
                "items": [{"n": i, "met": i <= met, "trap": False, "text": "t", "reason": "r"} for i in range(1, n + 1)]}

    def test_last_measured_below_target_is_shown_with_its_date(self):
        d = tempfile.mkdtemp()
        out = os.path.join(d, "B.md")
        skills = {"run-now": ("workflow", d), "old-low": ("architecture", d), "old-ok": ("quality", d)}
        current = {"run-now/B1": self.rec("run-now", "B1", "2026-12-16", 6)}
        history = dict(current, **{
            "old-low/B1@a": self.rec("old-low", "B1", "2026-12-01", 6),
            "old-low/B1@b": self.rec("old-low", "B1", "2026-12-09", 5),
            "old-low/B2@b": self.rec("old-low", "B2", "2026-12-09", 6),
            "old-ok/B1@a": self.rec("old-ok", "B1", "2026-12-02", 4),
            "old-ok/B1@b": self.rec("old-ok", "B1", "2026-12-08", 6)})
        be.report(current, skills, out, 0.95, history=history)
        row = [l for l in open(out, encoding="utf-8") if l.startswith("| Below target")][0]
        self.assertIn("none of the 1 run", row)
        self.assertIn("`old-low` 91.7 percent (2026-12-09)", row)
        self.assertNotIn("old-ok", row)
        shutil.rmtree(d)


CAL_MD = BEHAVIOR_MD.format(input="the request") + """
Reference answer:
```text
REFERENCE the dark value is #E0B020, run contrast.py, steps in order
```

Naive answer:
```text
NAIVE put the raw hex in the component
```
"""


class CalibrationTest(unittest.TestCase):
    """A rubric is calibrated when a reference answer scores 100 percent and a naive answer falls in the TRAP."""

    def write(self, text):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        p = os.path.join(d, "behavior.md")
        with open(p, "w") as f:
            f.write(text)
        return p

    def test_parse_reads_both_blocks_per_scenario(self):
        sc = be.parse_behavior(self.write(CAL_MD.replace("## B2", "## B2")))
        self.assertIn("REFERENCE", sc[1]["reference"])
        self.assertIn("NAIVE", sc[1]["naive"])
        self.assertNotIn("reference", sc[0])  # B1 carries none: calibration is per scenario and optional

    def test_one_block_without_the_other_is_a_format_error(self):
        text = CAL_MD.split("\nNaive answer:")[0] + "\n"
        with self.assertRaises(be.FormatError) as cm:
            be.parse_behavior(self.write(text))
        self.assertIn("Reference answer and Naive answer", str(cm.exception))

    def test_identical_blocks_are_a_format_error(self):
        text = CAL_MD.replace("NAIVE put the raw hex in the component", "REFERENCE the dark value is #E0B020, run contrast.py, steps in order")
        with self.assertRaises(be.FormatError) as cm:
            be.parse_behavior(self.write(text))
        self.assertIn("identical", str(cm.exception))

    def fake(self, ref_all_met=True, naive_avoids_trap=False):
        import json

        def claude(model, system, prompt, timeout):
            answer = prompt.split("ANSWER:\n", 1)[1].split("\n\nRUBRIC:", 1)[0]
            quote = answer.split("\n")[0][:30]
            is_ref = answer.startswith("REFERENCE")
            items = []
            for n in (1, 2, 3, 4):
                if n == 4:
                    met = ref_all_met if is_ref else naive_avoids_trap
                else:
                    met = is_ref and ref_all_met
                items.append({"n": n, "quote": quote if met and n != 4 else "",
                              "reason": "met: ok" if met else "not met: no", "met": met})
            return json.dumps({"items": items}), None
        return claude

    MODELS = {"standard": "s", "judge": "claude", "mechanical": "m", "threshold": 0.5, "escalate": None}

    def calibrate(self, **kw):
        orig = be.claude
        be.claude = self.fake(**kw)
        try:
            sc = be.parse_behavior(self.write(CAL_MD))[1]
            return be.calibrate_one("demo", "workflow", "/x", sc, self.MODELS, 5)
        finally:
            be.claude = orig

    def test_calibrated_rubric_passes(self):
        r = self.calibrate()
        self.assertTrue(r["ok"], r["problems"])

    def test_reference_that_misses_an_item_fails(self):
        r = self.calibrate(ref_all_met=False)
        self.assertFalse(r["ok"])
        self.assertTrue(any("reference" in x for x in r["problems"]))

    def test_naive_that_avoids_the_trap_fails(self):
        r = self.calibrate(naive_avoids_trap=True)
        self.assertFalse(r["ok"])
        self.assertTrue(any("naive" in x and "TRAP" in x for x in r["problems"]))

    def test_check_counts_calibrated_scenarios_without_a_model_call(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        os.makedirs(os.path.join(d, "core", "workflow", "demo"))
        with open(os.path.join(d, "core", "workflow", "demo", "SKILL.md"), "w") as f:
            f.write("---\nname: demo\ndescription: d\n---\nx\n")
        os.makedirs(os.path.join(d, "evals", "demo"))
        with open(os.path.join(d, "evals", "demo", "behavior.md"), "w") as f:
            f.write(CAL_MD)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = be.main(["--root", d, "--check"])
        self.assertEqual(rc, 0)
        self.assertIn("1 calibrated", out.getvalue())


class RunIsolation(unittest.TestCase):
    def test_model_call_cannot_discover_a_repository_above_its_cwd(self):
        import subprocess
        seen = {}
        orig = be.subprocess.run
        be.subprocess.run = lambda *a, **k: seen.update(k) or subprocess.CompletedProcess(a, 0, "x", "")
        try:
            be.claude("m", "s", "p", 5)
        finally:
            be.subprocess.run = orig
        self.assertEqual(seen["env"]["GIT_CEILING_DIRECTORIES"], tempfile.gettempdir())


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
