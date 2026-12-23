#!/usr/bin/env python3
"""Tests of tools/brief.py: the subagent brief generator and its check mode.

Sources of the expected values: core/workflow/plan-and-execute/references/subagent-brief.md (the three
fixed lines, entry skill by task), evals/REAL-WORK-BENCHMARK.md (lane table: slow R3 owes deliver-task,
task-intake, finish-line, impact-map, spec-bdd, test-strategy, tdd, implement, review by another agent,
secure-review by another agent, ship), and the request of the owner (21/12): the brief says "do not
review your own work" and the closing report ends with "Skills used".

The ready card (request of the owner, 22/12): the brief is made with the six fields of a card that
task-intake/scripts/ready.py passes, and --check refuses a brief without them. Both only with the ready card turned
on (review 1 of PR 141, settled by the conductor: the merge alone changes nothing); off, it warns and goes on.

Run: python3 -I tools/test-brief.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "brief.py")
# author part of slow R3 (REAL-WORK-BENCHMARK.md lane table, review slots go to another agent)
SLOW_R3_AUTHOR = ["deliver-task", "task-intake", "finish-line", "impact-map", "spec-bdd", "test-strategy",
                  "tdd", "implement", "ship"]
CARD = {"reader": ["the conductor", "card"], "format": ["a pull request", "house"], "size": ["one script", "card"],
        "in": ["the gate of the harness", "card"], "out": ["the merge gate", "answer"], "done": ["CI green", "house"]}
CONFIG = os.path.join(tempfile.mkdtemp(prefix="brief-"), "gate.json")
with open(CONFIG, "w") as fh:
    json.dump({"ready": {"on": True}}, fh)   # the file harness/README.md tells to write


def run(*args, card=CARD, on=True):
    if card is not None and "--check" not in args:
        args = (*args, "--card", json.dumps(card))
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True,
                       env={"PATH": os.environ["PATH"], "HOME": "/nonexistent", "SKILLS_GATE_CONFIG": CONFIG if on else "/nonexistent"})
    return r.returncode, r.stdout, r.stderr


def chain_line(text):
    return next(l for l in text.splitlines() if l.startswith("Chain:"))


class Generate(unittest.TestCase):
    def test_slow_r3_brief_passes_check(self):
        code, out, err = run("--lane", "slow", "--risk", "R3", "--task", "add X to the harness")
        self.assertEqual(code, 0, err)
        # the three fixed lines of subagent-brief.md, entry skill of the slow lane
        self.assertIn("First action", out)
        self.assertIn("deliver-task", out.split("\n2.")[0])
        self.assertIn("root cause only with evidence", out)
        self.assertIn("Skills used:", out)
        self.assertIn("Lane: slow, risk R3", out)
        chain = chain_line(out)
        for s in SLOW_R3_AUTHOR:
            self.assertIn(s, chain)
        # review is never the author's slot
        self.assertNotIn("review", chain.replace("secure-review", "").replace("review by", ""))
        self.assertIn("Do not review your own work", out)
        self.assertIn("add X to the harness", out)
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write(out)
        code, out2, err2 = run("--check", f.name)
        self.assertEqual(code, 0, out2 + err2)

    def test_fast_lane_entry_is_fast_lane(self):
        code, out, _ = run("--lane", "fast", "--task", "move the button")
        self.assertEqual(code, 0)
        self.assertIn("fast-lane", out.split("\n2.")[0])
        self.assertIn("Lane: fast", out)

    def test_slow_r0_has_no_tdd(self):
        # REAL-WORK-BENCHMARK.md: slow R0 = deliver-task, task-intake, finish-line, implement, review, ship
        code, out, _ = run("--lane", "slow", "--risk", "R0", "--task", "fix a typo")
        self.assertEqual(code, 0)
        self.assertNotIn("tdd", chain_line(out))
        self.assertIn("finish-line", chain_line(out))

    def test_a_review_round_has_no_intake(self):
        # deliver-task/references/review-round.md: same PR, no new intake
        code, out, _ = run("--lane", "round", "--task", "fix the comments of PR 12")
        self.assertEqual((code, chain_line(out)), (0, "Chain: deliver-task"))

    def test_task_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("task from a file\nsecond line\n")
        code, out, _ = run("--lane", "study", "--task-file", f.name)
        self.assertEqual(code, 0)
        self.assertIn("second line", out)

    def test_the_brief_carries_the_six_fields_and_the_decisions(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({**CARD, "size": {"looked": ["the request"], "changes_result": False, "default": "one page"},
                       "decisions": {"limit of the Pro plan": ["15 invites", "answer"]}}, f)
        code, out, err = run("--lane", "fast", "--task", "x", "--card", f.name, card=None)
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        for line in ("- Reader: the conductor (card)", "- Format: a pull request (house)", "- In: the gate of the harness (card)",
                     "- Out: the merge gate (answer)", "- Done: CI green (house)", "- limit of the Pro plan: 15 invites (answer)"):
            self.assertIn(line, lines)
        self.assertTrue(any(l.startswith("- Size: one page (default") for l in lines), out)
        self.assertLess(out.index("Ready card"), out.index("Task:"))

    def test_a_card_that_is_not_ready_makes_no_brief(self):
        ask = {"looked": ["the request"], "changes_result": True, "options": ["text", "a .docx"]}
        for card, word in (({**CARD, "request": "write it up", "format": ask}, "format"), ({k: v for k, v in CARD.items() if k != "done"}, "done"),
                           (None, "--card")):
            code, out, err = run("--lane", "fast", "--task", "x", card=card)
            self.assertEqual((code, out), (2, ""), card)
            self.assertIn(word, err)

    def test_with_the_card_off_a_brief_with_no_card_is_made_and_warns(self):
        code, out, err = run("--lane", "fast", "--task", "x", card=None, on=False)
        self.assertEqual(code, 0, err)
        self.assertNotIn("Ready card", out)
        self.assertIn("--card", err)
        code, old, _ = run("--lane", "fast", "--task", "x", card=None, on=False)
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write(old)
        code, out, err = run("--check", f.name, on=False)
        self.assertEqual((code, out.strip()), (0, "brief: ok"), err)
        self.assertIn("ready card", err)
        self.assertEqual(run("--check", f.name)[0], 1)      # on: the six fields are owed
        # a card that is given is checked, on or off
        self.assertEqual(run("--lane", "fast", "--task", "x", card={"format": 1}, on=False)[0], 2)

    def test_a_broken_gate_configuration_warns_and_goes_on(self):
        # review 2 of PR 141: the base made the brief, and the hooks go on with "not checked"
        with open(CONFIG + ".broken", "w") as f:
            f.write("{")
        r = subprocess.run([sys.executable, "-I", SCRIPT, "--lane", "fast", "--task", "x"], capture_output=True, text=True,
                           env={"PATH": os.environ["PATH"], "HOME": "/nonexistent", "SKILLS_GATE_CONFIG": CONFIG + ".broken"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Lane: fast", r.stdout)
        self.assertIn("not a valid gate configuration", r.stderr)

    def test_usage_errors_exit_2(self):
        for args in (["--lane", "slow", "--task", "x"],             # slow needs a risk
                     ["--lane", "nope", "--task", "x"],
                     ["--lane", "fast"],                             # no task
                     ["--check", "/nonexistent/brief.md"]):
            code, _, err = run(*args)
            self.assertEqual(code, 2, args)
            self.assertNotIn("Traceback", err)


class Check(unittest.TestCase):
    def setUp(self):
        _, self.good, _ = run("--lane", "slow", "--risk", "R3", "--task", "add X")

    def check(self, text):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write(text)
        return run("--check", f.name)

    def test_check_rejects_each_missing_item(self):
        cases = {
            "skills used": "\n".join(l for l in self.good.splitlines() if "Skills used" not in l),
            "tdd": self.good.replace(chain_line(self.good), chain_line(self.good).replace(", tdd", "")),
            "do not review your own work": self.good.replace("Do not review your own work", "Review as you go"),
            "lane": "\n".join(l for l in self.good.splitlines() if not l.startswith("Lane:")),
            "first action": self.good.replace("First action", "Start"),
            "root cause": self.good.replace("root cause only with evidence", "a guess"),
            "ready card: format": self.good.replace("- Format: a pull request (house)\n", ""),
            "ready card: size": self.good.replace("- Size: one script (card)", "- Size: unknown"),
            "ready card: done": self.good.replace("- Done: CI green (house)", "- Done:"),
            "ready card: reader": self.good.replace("Ready card", "Card"),
            # a line of the task text is not a line of the card
            "ready card: out": self.good.replace("- Out: the merge gate (answer)\n", "").replace("add X", "add X\n- Out: y"),
        }
        for item, text in cases.items():
            code, out, err = self.check(text)
            self.assertEqual(code, 1, item)
            self.assertIn(item, (out + err).lower(), item)

    def test_check_hand_written_brief_with_lane_line(self):
        # a conductor may write the brief by hand: it passes when every item is there
        code, out, err = self.check(self.good.upper().lower().replace("lane: slow, risk r3", "Lane: slow, risk R3"))
        self.assertEqual(code, 0, out + err)


if __name__ == "__main__":
    unittest.main(verbosity=1)
