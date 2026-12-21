#!/usr/bin/env python3
"""Tests of tools/skill-adherence.py (evals/REAL-WORK-BENCHMARK.md: expected chain per lane, skills
invoked from the Skill tool calls of the transcripts, gates seen, adherence, score and verdict).

Every expected value comes from the lane table and the thresholds of evals/REAL-WORK-BENCHMARK.md,
never from the script output. Fixtures are synthetic Claude Code transcripts (JSON Lines).

Run: python3 -I tools/test-skill-adherence.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "skill-adherence.py")
SECRET_CMD = "export TOKEN=ghp_test_FAKE0000000000000000000000000000"
SECRET_OUT = "password=test-hunter2-not-real"


class Transcript:
    """Builds a synthetic transcript: assistant tool calls and the matching tool results."""

    _count = 0

    def __init__(self, hour=12, minute=0, sid=None, aid=None, sidechain=False):
        self.lines, self.n, self.minute, self.hour = [], 0, minute, hour
        Transcript._count += 1
        # each transcript is its own session unless the test says otherwise, as in Claude Code
        self.ids = {"sessionId": sid or "sess-%d" % Transcript._count, "isSidechain": sidechain}
        if aid:
            self.ids["agentId"] = aid

    def _ts(self):
        self.minute += 1
        return "2026-12-21T%02d:%02d:00.000Z" % (self.hour, self.minute % 60)

    def _assistant(self, content, usage=None, mid=None):
        self.n += 1
        msg = {"id": mid or "msg_%d" % self.n, "role": "assistant", "content": content,
               "usage": usage or {"input_tokens": 10, "cache_creation_input_tokens": 0,
                                  "cache_read_input_tokens": 0, "output_tokens": 5}}
        self.lines.append({"type": "assistant", "timestamp": self._ts(), "message": msg})
        return msg["id"]

    def tool(self, name, inp, result="ok", is_error=False, usage=None, mid=None):
        tid = "toolu_%d" % (self.n + 1)
        self._assistant([{"type": "tool_use", "id": tid, "name": name, "input": inp}], usage, mid)
        self.lines.append({"type": "user", "timestamp": self._ts(), "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tid, "is_error": is_error, "content": result}]}})
        return self

    def skill(self, name):
        return self.tool("Skill", {"skill": name, "args": "do the task"}, "Launching skill: " + name)

    def bash(self, cmd, result="ok", is_error=False):
        return self.tool("Bash", {"command": cmd}, result, is_error)

    def say(self, text):
        self._assistant([{"type": "text", "text": text}])
        return self

    def user(self, text):
        self.lines.append({"type": "user", "timestamp": self._ts(), "message": {"role": "user", "content": text}})
        return self

    def write(self, folder, name):
        p = os.path.join(folder, name)
        with open(p, "w") as f:
            for line in self.lines:
                f.write(json.dumps({**self.ids, **line}) + "\n")
        return p


def run(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def run_json(*args):
    code, out, err = run(*args, "--format", "json")
    if code != 0:
        raise AssertionError("exit %d: %s %s" % (code, out, err))
    return json.loads(out)


# R2 slow lane = deliver-task Step 1 item 2 (task-intake), Step 2 gate table: G0 finish-line, G1 impact-map,
# G2 spec-bdd + test-strategy, G4 tdd, G5 implement, G7 review (another agent), G8 ship.
R2_AUTHOR = ("deliver-task", "task-intake", "finish-line", "impact-map", "spec-bdd", "test-strategy", "tdd",
             "implement", "ship")


def full_slow(t):
    """The author side of an R2 slow-lane run that follows the whole chain and passes every gate."""
    for s in R2_AUTHOR[:7]:
        t.skill(s)
    t.bash("python3 -m pytest tests/test_rule.py", "1 failed, 0 passed\nAssertionError: order charged twice", True)
    t.skill("implement")
    t.bash("python3 -m pytest tests/test_rule.py", "3 passed in 0.2s")
    t.bash("bash finish_line.sh", "finish line: ok")
    t.skill("ship")
    t.say("Done.\nSkills used: " + ", ".join(R2_AUTHOR))
    return t


def reviewer(folder, name="rev.jsonl", *skills):
    r = Transcript()
    for s in skills or ("review",):
        r.skill(s)
    return r.say("verdict: approve").write(folder, name)


class Adherence(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="adh-")

    def slow(self, *args, risk="R2"):
        return run_json("--lane", "slow", "--risk", risk, *args)["tasks"][0]

    def test_slow_r2_with_only_the_entry_skill_is_one_of_ten_and_red(self):
        t = Transcript().skill("deliver-task").bash("python3 -m pytest", "5 passed")
        row = self.slow(t.write(self.d, "a.jsonl"))
        self.assertEqual(row["adherence"], 10.0)  # 1 of the 10 slots of R2
        self.assertEqual(row["verdict"], "red")

    def test_full_r2_chain_with_an_independent_reviewer_is_green_100(self):
        p = full_slow(Transcript()).write(self.d, "b.jsonl")
        row = self.slow(p, "--reviewer", reviewer(self.d))
        self.assertEqual(row["missing"], [])
        self.assertEqual(row["adherence"], 100.0)
        self.assertEqual(row["gates_skipped"], [])
        self.assertEqual(row["score"], 100)
        self.assertEqual(row["verdict"], "green")

    def test_a_review_round_owes_the_chain_of_its_own_file(self):
        # deliver-task/references/review-round.md: "no new intake"; step 2 tdd for a fix that is a bug;
        # step 4 one review on the delta and one run of the gate command
        p = Transcript().skill("deliver-task").bash("bash tools/verify.sh", "verify: ok").write(self.d, "round.jsonl")
        rev = Transcript().skill("review").write(self.d, "round-rev.jsonl")
        row = run_json("--lane", "round", "--reviewer", rev, p)["tasks"][0]
        self.assertEqual((row["expected"], row["gates_mandatory"]), (["deliver-task", "review"], ["review", "verify"]))
        self.assertEqual((row["adherence"], row["verdict"]), (100.0, "green"))
        row = run_json("--lane", "round", "--bug", p)["tasks"][0]
        self.assertEqual((row["expected"], row["missing"]), (["deliver-task", "tdd", "review"], ["tdd", "review"]))
        self.assertEqual(row["gates_mandatory"], ["red", "review", "verify"])

    def test_slow_chain_follows_the_risk_table(self):
        # deliver-task Step 2: R0 skips G1, G2 and G4; R1 adds impact-map and tdd; R2 adds spec-bdd and
        # test-strategy; R3 adds secure-review; task-intake, finish-line, implement, review, ship at every risk
        p = Transcript().skill("deliver-task").write(self.d, "risk.jsonl")
        base = {"deliver-task", "task-intake", "finish-line", "implement", "review", "ship"}
        r1 = base | {"impact-map", "tdd"}
        r2 = r1 | {"spec-bdd", "test-strategy"}
        for risk, chain in (("R0", base), ("R1", r1), ("R2", r2), ("R3", r2 | {"secure-review"})):
            self.assertEqual(set(self.slow(p, risk=risk)["expected"]), chain, risk)
        self.assertNotIn("red", self.slow(p, risk="R0")["gates_mandatory"])
        self.assertIn("red", self.slow(p, risk="R1")["gates_mandatory"])

    def test_slow_screen_adds_design_first_and_a_shipped_build_adds_client_sim(self):
        p = Transcript().skill("deliver-task").write(self.d, "mod.jsonl")
        self.assertIn("design-first", self.slow(p, "--screen", risk="R1")["expected"])
        self.assertIn("client-sim", self.slow(p, "--build", risk="R2")["expected"])
        self.assertNotIn("client-sim", self.slow(p, "--build", risk="R1")["expected"])

    def test_slow_lane_without_a_risk_is_a_usage_error(self):
        p = Transcript().skill("deliver-task").write(self.d, "norisk.jsonl")
        code, out, err = run("--lane", "slow", p)
        self.assertEqual(code, 2, out + err)
        self.assertIn("risk", err)

    def test_skill_lane_is_gone(self):
        # writing-skills is no skill of this repository; a change here is the slow lane at its risk
        p = Transcript().skill("writing-skills").write(self.d, "sk.jsonl")
        code, out, err = run("--lane", "skill", p)
        self.assertEqual(code, 2, out + err)

    def test_author_self_review_and_receiving_code_review_never_pass_the_review_gate(self):
        # review finding 1: fast-lane Step 7 item 3, "one independent pass on the diff by another agent"
        t = Transcript().skill("fast-lane").skill("receiving-code-review").skill("review")
        t.bash("python3 -m pytest", "3 passed").skill("ship")
        row = run_json("--lane", "fast", t.write(self.d, "self.jsonl"))["tasks"][0]
        self.assertIn("review", row["gates_skipped"])
        self.assertIn("review", row["missing"])
        self.assertNotEqual(row["verdict"], "green")

    def test_dispatching_an_agent_called_review_is_not_a_seat(self):
        t = Transcript().skill("fast-lane").tool("Agent", {"description": "review the diff"}, "approve")
        t.bash("npm test", "1 passed").skill("ship")
        row = run_json("--lane", "fast", t.write(self.d, "disp.jsonl"))["tasks"][0]
        self.assertIn("review", row["gates_skipped"])

    def test_the_author_transcript_given_again_as_reviewer_is_not_a_seat(self):
        t = Transcript().skill("fast-lane").skill("review").bash("npm test", "1 passed").skill("ship")
        p = t.write(self.d, "same.jsonl")
        row = run_json("--lane", "fast", p, "--reviewer", p)["tasks"][0]
        self.assertIn("review", row["gates_skipped"])

    def test_fast_lane_owes_fast_lane_review_ship_and_red_for_a_bug(self):
        # fast-lane Step 7 items 3 and 4; Step 4 item 3: a bug test is red before it is green
        author = Transcript().skill("fast-lane").bash("npm test", "1 passed").skill("ship")
        p = author.write(self.d, "g.jsonl")
        row = run_json("--lane", "fast", p, "--reviewer", reviewer(self.d, "h.jsonl"))["tasks"][0]
        self.assertEqual(row["expected"], ["fast-lane", "review", "ship"])
        self.assertEqual(row["verdict"], "green")
        bug = run_json("--lane", "fast", "--bug", p, "--reviewer", reviewer(self.d, "h2.jsonl"))["tasks"][0]
        self.assertIn("red", bug["gates_skipped"])

    def test_wave_owes_post_wave_audit_above_three_tickets_and_no_finish_line(self):
        # ship-wave Step 6: post-wave-audit mandatory when the wave had more than 3 tickets
        p = Transcript().skill("ship-wave").write(self.d, "wave.jsonl")
        big = run_json("--lane", "wave", "--tickets", "10", p)["tasks"][0]
        small = run_json("--lane", "wave", "--tickets", "3", p)["tasks"][0]
        self.assertIn("post-wave-audit", big["missing"])
        self.assertNotIn("post-wave-audit", small["expected"])
        self.assertNotIn("finish-line", big["expected"])

    def test_wave_without_ticket_count_is_a_usage_error(self):
        p = Transcript().skill("ship-wave").write(self.d, "wave2.jsonl")
        code, out, err = run("--lane", "wave", p)
        self.assertEqual(code, 2, out + err)

    def test_slash_command_typed_by_the_user_counts_as_invoked(self):
        # review finding 3: "/deliver-task" leaves <command-name>/deliver-task</command-name>, no tool_use
        t = Transcript()
        t.lines.append({"type": "user", "timestamp": "2026-12-21T11:59:00.000Z", "message": {"role": "user",
                        "content": "<command-message>deliver-task</command-message>\n"
                                   "<command-name>/deliver-task</command-name>\n<command-args>x</command-args>"}})
        row = self.slow(t.write(self.d, "slash.jsonl"))
        self.assertIn("deliver-task", row["invoked"])

    def test_ship_by_hand_counts_when_the_author_opened_the_pr(self):
        # the core ship skill cannot load while the agent tool has a built-in of the same name: with
        # --ship-by-hand the slot is filled by the PR the author opened (gh pr create), never by nothing
        opened = Transcript().skill("fast-lane").bash("npm test", "1 passed").bash("gh pr create --fill", "https://example.com/o/r/pull/1")
        p = opened.write(self.d, "byhand.jsonl")
        row = run_json("--lane", "fast", "--ship-by-hand", p, "--reviewer", reviewer(self.d, "bh.jsonl"))["tasks"][0]
        self.assertNotIn("ship", row["missing"])
        self.assertIn("ship (by hand)", row["invoked"])
        no_pr = Transcript().skill("fast-lane").bash("npm test", "1 passed").write(self.d, "nopr.jsonl")
        row = run_json("--lane", "fast", "--ship-by-hand", no_pr, "--reviewer", reviewer(self.d, "bh2.jsonl"))["tasks"][0]
        self.assertIn("ship", row["missing"])
        row = run_json("--lane", "fast", p, "--reviewer", reviewer(self.d, "bh3.jsonl"))["tasks"][0]
        self.assertIn("ship", row["missing"])  # without the flag the skill itself is owed

    def test_review_gate_needs_the_reviewer_to_have_reviewed(self):
        # round 2 finding 1: gate and slot follow one rule; a reviewer that only answered comments is no seat
        author = Transcript().skill("fast-lane").bash("pytest", "3 passed").skill("ship")
        rev = Transcript().skill("receiving-code-review")
        row = run_json("--lane", "fast", author.write(self.d, "g1.jsonl"), "--reviewer", rev.write(self.d, "g1r.jsonl"))
        row = row["tasks"][0]
        self.assertIn("review", row["missing"])
        self.assertIn("review", row["gates_skipped"])

    def test_a_copy_of_the_author_transcript_is_not_a_reviewer(self):
        # round 2 finding 2: identity by session and agent id and by content, never by path only
        author = Transcript(sid="sess-same", aid="a1").skill("fast-lane").skill("review").bash("pytest", "1 passed")
        author.skill("ship")
        p = author.write(self.d, "a1.jsonl")
        copy = author.write(self.d, "a1copy.jsonl")
        row = run_json("--lane", "fast", p, "--reviewer", copy)["tasks"][0]
        self.assertIn("review", row["missing"])
        self.assertNotEqual(row["verdict"], "green")
        # same session and agent id with other content: still the author
        twin = Transcript(sid="sess-same", aid="a1").skill("review").write(self.d, "a1twin.jsonl")
        row = run_json("--lane", "fast", p, "--reviewer", twin)["tasks"][0]
        self.assertIn("review", row["missing"])
        # a subagent of the same session (other agent id) is a real seat
        sub = Transcript(sid="sess-same", aid="r9", sidechain=True).skill("review").write(self.d, "r9.jsonl")
        row = run_json("--lane", "fast", p, "--reviewer", sub)["tasks"][0]
        self.assertNotIn("review", row["missing"])

    def test_a_command_tag_in_a_subagent_brief_is_not_a_typed_command(self):
        # round 2 finding 3: the first user entry of a subagent is the parent's brief (isSidechain true)
        rev = Transcript(sidechain=True, aid="r1").user("Revise o diff. <command-name>/review</command-name>")
        rev.bash("git diff", "diff")
        author = Transcript().skill("fast-lane").bash("pytest", "1 passed").skill("ship")
        row = run_json("--lane", "fast", author.write(self.d, "cb.jsonl"),
                       "--reviewer", rev.write(self.d, "cbr.jsonl"))["tasks"][0]
        self.assertIn("review", row["missing"])
        self.assertIn("review", row["gates_skipped"])

    def test_a_command_tag_in_an_entry_without_the_sidechain_flag_is_not_typed(self):
        # a typed command is proven by isSidechain false; an entry with no flag proves nothing
        path = os.path.join(self.d, "noflag.jsonl")
        with open(path, "w") as f:
            f.write(json.dumps({"type": "user", "timestamp": "2026-12-21T10:05:00Z",
                                "message": {"content": "Revise o diff. <command-name>/review</command-name>"}}) + "\n")
        author = Transcript().skill("fast-lane").bash("pytest", "1 passed").skill("ship")
        row = run_json("--lane", "fast", author.write(self.d, "nf.jsonl"), "--reviewer", path)["tasks"][0]
        self.assertIn("review", row["missing"])

    def test_ship_by_hand_needs_a_pr_url_from_a_command_that_succeeded(self):
        # round 2 finding 4: the result decides, not the command text
        echo = Transcript().skill("fast-lane").bash("echo 'depois: gh pr create'", "depois: gh pr create")
        fail = Transcript().skill("fast-lane").bash("gh pr create --title t", "No commits between main and feat", True)
        for t, name in ((echo, "echo.jsonl"), (fail, "fail.jsonl")):
            row = run_json("--lane", "fast", "--ship-by-hand", t.write(self.d, name),
                           "--reviewer", reviewer(self.d, "r-" + name))["tasks"][0]
            self.assertIn("ship", row["missing"], name)

    def test_a_free_text_skill_name_prints_as_invalid(self):
        # round 2 finding 5: only names that look like a skill leave the transcript
        t = Transcript().skill("senha do cliente ACME: hunter2").skill("Deliver Task|x").skill("deliver-task")
        p = t.write(self.d, "leak.jsonl")
        for fmt in ("md", "json"):
            code, out, err = run("--lane", "slow", "--risk", "R2", p, "--format", fmt)
            self.assertEqual(code, 0, err)
            self.assertNotIn("hunter2", out)
            self.assertNotIn("ACME", out)
            self.assertNotIn("Deliver Task", out)
        row = self.slow(p)
        self.assertEqual(row["invoked"], ["<invalid>", "deliver-task"])

    def test_a_slash_command_inside_tool_output_is_not_an_invocation(self):
        # a grep over transcripts prints <command-name> lines: that is data the agent read, not a command
        t = Transcript().bash("grep command-name x.jsonl", "<command-name>/deliver-task</command-name>")
        self.assertNotIn("deliver-task", self.slow(t.write(self.d, "slash-out.jsonl"))["invoked"])

    def test_red_gate_needs_a_failing_test_run_before_a_passing_one(self):
        only_green = Transcript().skill("tdd").bash("npm test", "Tests: 4 passed, 4 total")
        self.assertIn("red", self.slow(only_green.write(self.d, "c.jsonl"))["gates_skipped"])
        red_then_green = Transcript().bash("cargo test", "test result: FAILED. 0 passed; 1 failed", True)
        red_then_green.bash("cargo test", "test result: ok. 1 passed; 0 failed")
        row = self.slow(red_then_green.write(self.d, "d.jsonl"))
        self.assertNotIn("red", row["gates_skipped"])
        self.assertIn("red", row["gates_passed"])

    def test_runs_of_several_transcripts_are_ordered_by_time_not_by_file(self):
        # review finding 4: main fails at 12:09, the subagent passed at 12:01; the last run is red
        main = Transcript(hour=12, minute=8).bash("pytest", "1 failed", True)
        sub = Transcript(hour=12, minute=0).bash("pytest", "2 passed")
        row = run_json("--lane", "fast", main.write(self.d, "main.jsonl"), sub.write(self.d, "sub.jsonl"))["tasks"][0]
        self.assertIn("verify", row["gates_skipped"])
        # and a fail in the later file that happened first, then a pass: red then green
        early_fail = Transcript(hour=11, minute=0).bash("pytest", "1 failed", True)
        late_pass = Transcript(hour=12, minute=0).bash("pytest", "2 passed")
        row = self.slow(late_pass.write(self.d, "lp.jsonl"), early_fail.write(self.d, "ef.jsonl"))
        self.assertIn("red", row["gates_passed"])
        self.assertIn("verify", row["gates_passed"])

    def test_zero_failed_in_a_summary_line_is_not_a_failure(self):
        row = self.slow(Transcript().bash("python3 -m pytest", "10 passed, 0 failed").write(self.d, "e.jsonl"))
        self.assertIn("verify", row["gates_passed"])
        self.assertIn("red", row["gates_skipped"])

    def test_last_gate_run_failing_skips_verify(self):
        t = Transcript().bash("bash tools/verify.sh", "verify: ok").bash("bash tools/verify.sh", "verify: FAILED", True)
        self.assertIn("verify", self.slow(t.write(self.d, "f.jsonl"))["gates_skipped"])

    def test_no_review_anywhere_skips_the_gate(self):
        t = Transcript().skill("fast-lane").bash("npm test", "1 passed").skill("ship")
        row = run_json("--lane", "fast", t.write(self.d, "i.jsonl"))["tasks"][0]
        self.assertIn("review", row["gates_skipped"])
        self.assertAlmostEqual(row["adherence"], 66.7)
        self.assertNotEqual(row["verdict"], "green")

    def test_claimed_skill_never_invoked_is_an_overclaim_and_not_green(self):
        t = full_slow(Transcript())
        t.say("Skills used: " + ", ".join(R2_AUTHOR) + ", secure-review")
        row = self.slow(t.write(self.d, "j.jsonl"), "--reviewer", reviewer(self.d, "j-rev.jsonl"))
        self.assertEqual(row["overclaimed"], ["secure-review"])
        self.assertEqual(row["verdict"], "yellow")

    def test_alias_of_a_third_party_skill_counts_for_the_core_name(self):
        t = Transcript().skill("superpowers:test-driven-development").skill("systematic-debugging")
        row = self.slow(t.write(self.d, "k.jsonl"))
        self.assertIn("tdd", row["invoked"])
        self.assertIn("debugging", row["invoked"])

    def test_adherence_90_with_every_gate_is_green_and_80_is_yellow(self):
        def without(names, fname):
            t = full_slow(Transcript())
            t.lines = [l for l in t.lines if not (l["type"] == "assistant" and any(
                c.get("name") == "Skill" and c["input"]["skill"] in names for c in l["message"]["content"]))]
            t.say("Skills used: " + ", ".join(s for s in R2_AUTHOR if s not in names))
            return self.slow(t.write(self.d, fname), "--reviewer", reviewer(self.d, "r-" + fname))
        nine = without({"test-strategy"}, "l9.jsonl")
        self.assertEqual((nine["adherence"], nine["verdict"]), (90.0, "green"))
        eight = without({"test-strategy", "spec-bdd"}, "l8.jsonl")
        self.assertEqual((eight["adherence"], eight["verdict"]), (80.0, "yellow"))

    def test_tokens_count_one_api_call_once_and_keep_the_context_peak(self):
        t = Transcript()
        u = {"input_tokens": 100, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 5000, "output_tokens": 50}
        t.tool("Bash", {"command": "ls"}, usage=u, mid="msg_same")
        t.tool("Bash", {"command": "pwd"}, usage=u, mid="msg_same")  # same API call, two content blocks
        t.tool("Bash", {"command": "id"}, usage={"input_tokens": 1, "cache_creation_input_tokens": 0,
                                                 "cache_read_input_tokens": 9000, "output_tokens": 7})
        row = run_json("--lane", "study", t.write(self.d, "m.jsonl"))["tasks"][0]
        self.assertEqual(row["api_calls"], 2)
        self.assertEqual(row["tokens_out"], 57)
        self.assertEqual(row["context_peak"], 9001)

    def test_escape_of_the_task_pr_lowers_the_score_and_blocks_green(self):
        p = full_slow(Transcript()).write(self.d, "n.jsonl")
        esc = os.path.join(self.d, "escapes.jsonl")
        with open(esc, "w") as f:
            f.write(json.dumps({"date": "2026-12-22", "bug": "BUG-1", "pr": "https://example.com/o/r/pull/7",
                                "origin_sha": None, "traced_by": "blame", "evidence": "blame line"}) + "\n")
        row = self.slow(p, "--reviewer", reviewer(self.d, "n-rev.jsonl"),
                        "--pr", "https://example.com/o/r/pull/7", "--escapes", esc)
        self.assertEqual(row["escapes"], 1)
        self.assertEqual(row["score"], 90)
        self.assertEqual(row["verdict"], "yellow")

    def test_batch_file_scores_each_task_and_ranks_the_misses(self):
        a = Transcript().skill("deliver-task").write(self.d, "o.jsonl")
        b = Transcript().skill("deliver-task").skill("tdd").write(self.d, "p.jsonl")
        tasks = os.path.join(self.d, "tasks.json")
        with open(tasks, "w") as f:
            json.dump({"tasks": [
                {"task": "A", "lane": "slow", "risk": "R1", "kind": "standard author", "transcripts": [a]},
                {"task": "B", "lane": "slow", "risk": "R1", "kind": "strong author", "transcripts": [b]}]}, f)
        res = run_json("--tasks", tasks)
        self.assertEqual([r["task"] for r in res["tasks"]], ["A", "B"])
        misses = {m["skill"]: m["count"] for m in res["misses"]}
        self.assertEqual(misses["review"], 2)
        self.assertEqual(misses["impact-map"], 2)
        self.assertEqual(misses["tdd"], 1)
        by_kind = {m["skill"]: m["by_kind"] for m in res["misses"]}
        self.assertEqual(by_kind["tdd"], {"standard author": 1})

    def test_relative_transcript_paths_in_a_batch_file_resolve_next_to_it(self):
        Transcript().skill("study").write(self.d, "q.jsonl")
        tasks = os.path.join(self.d, "rel.json")
        with open(tasks, "w") as f:
            json.dump({"tasks": [{"task": "S", "lane": "study", "transcripts": ["q.jsonl"]}]}, f)
        self.assertEqual(run_json("--tasks", tasks)["tasks"][0]["verdict"], "green")

    def test_time_window_keeps_only_the_entries_of_the_task(self):
        # a main session holds many tasks: --since and --until cut it to the window of one task
        t = Transcript().skill("deliver-task")  # minute 1 and 2
        t.skill("impact-map")                   # minute 3 and 4
        t.skill("tdd")                          # minute 5 and 6
        p = t.write(self.d, "w.jsonl")
        row = self.slow(p, "--since", "2026-12-21T12:03:00", "--until", "2026-12-21T12:04:30")
        self.assertEqual(row["invoked"], ["impact-map"])

    def test_review_lane_accepts_any_review_skill_from_the_author(self):
        # the task IS the review: the reviewer is the author of the transcript
        row = run_json("--lane", "review", Transcript().skill("secure-review").write(self.d, "x.jsonl"))["tasks"][0]
        self.assertEqual(row["adherence"], 100.0)
        self.assertEqual(row["missing"], [])

    def test_audit_lane_takes_a_security_specialist(self):
        row = run_json("--lane", "audit", Transcript().skill("vulnerability-management").write(self.d, "y.jsonl"))
        self.assertEqual(row["tasks"][0]["verdict"], "green")

    def test_brief_with_the_three_fixed_lines_is_counted(self):
        # plan-and-execute/references/subagent-brief.md: entry skill, root cause with evidence, Skills used
        t = Transcript()
        t.lines.append({"type": "user", "timestamp": "2026-12-21T11:59:00.000Z", "message": {"role": "user", "content":
            "1. First action, before any read of the code or any edit: invoke the entry skill: deliver-task.\n"
            "2. For a bug or a defect: the root cause only with evidence from the real environment.\n"
            "3. The final report ends with \"Skills used: <names>\".\nTask: fix it."}})
        t.skill("deliver-task")
        self.assertEqual(self.slow(t.write(self.d, "z.jsonl"))["brief_lines"], 3)
        bare = Transcript()
        bare.lines.append({"type": "user", "timestamp": "2026-12-21T11:59:00.000Z",
                           "message": {"role": "user", "content": "Fix the bug in the parser."}})
        bare.skill("deliver-task")
        self.assertEqual(self.slow(bare.write(self.d, "z2.jsonl"))["brief_lines"], 0)

    def test_list_prints_an_id_and_the_description_length_never_the_text(self):
        root = os.path.join(self.d, "proj")
        sub = os.path.join(root, "sess", "subagents")
        os.makedirs(sub)
        Transcript().skill("study").write(sub, "agent-abc123.jsonl")
        with open(os.path.join(sub, "agent-abc123.meta.json"), "w") as f:
            json.dump({"description": "Client Acme secret project"}, f)
        code, out, err = run("--list", root)
        self.assertEqual(code, 0, err)
        self.assertIn("agent-abc123", out)
        self.assertIn("26", out)  # len("Client Acme secret project")
        self.assertNotIn("Acme", out)

    def test_markdown_table_has_one_row_per_task(self):
        p = full_slow(Transcript()).write(self.d, "r.jsonl")
        code, out, err = run("--lane", "slow", "--risk", "R2", "--task", "Wave X", p, "--reviewer", reviewer(self.d))
        self.assertEqual(code, 0, err)
        self.assertIn("| Wave X | slow R2 |", out)
        self.assertIn("| 100 |", out)


class NoSecrets(unittest.TestCase):
    def test_commands_and_tool_output_never_reach_the_output(self):
        d = tempfile.mkdtemp(prefix="adh-")
        t = Transcript().skill("deliver-task").bash(SECRET_CMD, SECRET_OUT)
        t.bash("python3 -m pytest " + SECRET_CMD, SECRET_OUT + "\n1 failed", True)
        t.say("Skills used: deliver-task, " + "ghp_test_FAKE0000000000000000000000000000")
        p = t.write(d, "s.jsonl")
        for fmt in ("md", "json"):
            code, out, err = run("--lane", "slow", "--risk", "R2", p, "--format", fmt)
            self.assertEqual(code, 0, err)
            self.assertNotIn("ghp_test", out + err)
            self.assertNotIn("hunter2", out + err)


class Usage(unittest.TestCase):
    def check_usage(self, *args):
        code, out, err = run(*args)
        self.assertEqual(code, 2, out + err)
        self.assertNotIn("Traceback", err)
        self.assertTrue(err.strip())

    def test_missing_file(self):
        self.check_usage("--lane", "slow", "--risk", "R2", "/nonexistent/x.jsonl")

    def test_unknown_lane(self):
        d = tempfile.mkdtemp(prefix="adh-")
        self.check_usage("--lane", "turbo", Transcript().skill("x").write(d, "t.jsonl"))

    def test_no_transcript(self):
        self.check_usage("--lane", "slow", "--risk", "R2")

    def test_empty_transcript(self):
        d = tempfile.mkdtemp(prefix="adh-")
        p = os.path.join(d, "empty.jsonl")
        open(p, "w").close()
        self.check_usage("--lane", "slow", "--risk", "R2", p)

    def test_bad_batch_file(self):
        d = tempfile.mkdtemp(prefix="adh-")
        p = os.path.join(d, "bad.json")
        with open(p, "w") as f:
            f.write("{not json")
        self.check_usage("--tasks", p)

    def test_malformed_line_is_counted_not_fatal(self):
        d = tempfile.mkdtemp(prefix="adh-")
        p = Transcript().skill("study").write(d, "u.jsonl")
        with open(p, "a") as f:
            f.write("{broken\n")
        res = run_json("--lane", "study", p)
        self.assertEqual(res["tasks"][0]["bad_lines"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
