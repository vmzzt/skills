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

    def __init__(self, start="2026-12-21T12:00:00.000Z"):
        self.lines, self.n, self.minute = [], 0, 0
        self.start = start

    def _ts(self):
        self.minute += 1
        return "2026-12-21T12:%02d:00.000Z" % (self.minute % 60)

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

    def write(self, folder, name):
        p = os.path.join(folder, name)
        with open(p, "w") as f:
            for line in self.lines:
                f.write(json.dumps(line) + "\n")
        return p


def run(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def run_json(*args):
    code, out, err = run(*args, "--format", "json")
    if code != 0:
        raise AssertionError("exit %d: %s %s" % (code, out, err))
    return json.loads(out)


def full_slow(t):
    """A slow-lane run that follows the whole chain and passes every gate."""
    for s in ("deliver-task", "impact-map", "tdd"):
        t.skill(s)
    t.bash("python3 -m pytest tests/test_rule.py", "1 failed, 0 passed\nAssertionError: order charged twice", True)
    t.bash("python3 -m pytest tests/test_rule.py", "3 passed in 0.2s")
    t.tool("Agent", {"description": "Independent review of the diff", "prompt": "review it"}, "verdict: approve")
    t.skill("review")
    t.skill("finish-line")
    t.bash("bash finish_line.sh", "finish line: ok")
    t.say("Done.\nSkills used: deliver-task, impact-map, tdd, review, finish-line")
    return t


class Adherence(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="adh-")

    def test_slow_lane_with_only_the_entry_skill_is_20_percent_and_red(self):
        # REAL-WORK-BENCHMARK.md lane table: slow = deliver-task, impact-map, tdd, review, finish-line
        t = Transcript().skill("deliver-task").bash("python3 -m pytest", "5 passed")
        t.say("Skills used: deliver-task")
        res = run_json("--lane", "slow", t.write(self.d, "a.jsonl"))
        row = res["tasks"][0]
        self.assertEqual(row["adherence"], 20.0)
        self.assertEqual(sorted(row["missing"]), ["finish-line", "impact-map", "review", "tdd"])
        self.assertEqual(row["verdict"], "red")

    def test_full_chain_with_every_gate_is_green_100(self):
        res = run_json("--lane", "slow", full_slow(Transcript()).write(self.d, "b.jsonl"))
        row = res["tasks"][0]
        self.assertEqual(row["adherence"], 100.0)
        self.assertEqual(row["gates_skipped"], [])
        self.assertEqual(row["score"], 100)
        self.assertEqual(row["verdict"], "green")

    def test_red_gate_needs_a_failing_test_run_before_a_passing_one(self):
        only_green = Transcript().skill("tdd").bash("npm test", "Tests: 4 passed, 4 total")
        res = run_json("--lane", "slow", only_green.write(self.d, "c.jsonl"))
        self.assertIn("red", res["tasks"][0]["gates_skipped"])
        red_then_green = Transcript().bash("cargo test", "test result: FAILED. 0 passed; 1 failed", True)
        red_then_green.bash("cargo test", "test result: ok. 1 passed; 0 failed")
        res = run_json("--lane", "slow", red_then_green.write(self.d, "d.jsonl"))
        self.assertNotIn("red", res["tasks"][0]["gates_skipped"])
        self.assertIn("red", res["tasks"][0]["gates_passed"])

    def test_zero_failed_in_a_summary_line_is_not_a_failure(self):
        t = Transcript().bash("python3 -m pytest", "10 passed, 0 failed")
        res = run_json("--lane", "slow", t.write(self.d, "e.jsonl"))
        self.assertIn("verify", res["tasks"][0]["gates_passed"])
        self.assertIn("red", res["tasks"][0]["gates_skipped"])

    def test_last_gate_run_failing_skips_verify(self):
        t = Transcript().bash("bash tools/verify.sh", "verify: ok").bash("bash tools/verify.sh", "verify: FAILED", True)
        res = run_json("--lane", "skill", t.write(self.d, "f.jsonl"))
        self.assertIn("verify", res["tasks"][0]["gates_skipped"])

    def test_reviewer_transcript_of_the_task_passes_the_review_gate(self):
        author = Transcript().skill("fast-lane").bash("npm test", "1 passed")
        reviewer = Transcript().skill("review").say("verdict: approve")
        res = run_json("--lane", "fast", author.write(self.d, "g.jsonl"), "--reviewer", reviewer.write(self.d, "h.jsonl"))
        row = res["tasks"][0]
        self.assertIn("review", row["gates_passed"])
        self.assertEqual(row["adherence"], 100.0)  # fast = fast-lane, review; review came from the reviewer seat

    def test_no_review_anywhere_skips_the_gate(self):
        t = Transcript().skill("fast-lane").bash("npm test", "1 passed")
        res = run_json("--lane", "fast", t.write(self.d, "i.jsonl"))
        row = res["tasks"][0]
        self.assertIn("review", row["gates_skipped"])
        self.assertEqual(row["adherence"], 50.0)
        self.assertNotEqual(row["verdict"], "green")

    def test_claimed_skill_never_invoked_is_an_overclaim_and_not_green(self):
        t = full_slow(Transcript())
        t.say("Skills used: deliver-task, impact-map, tdd, review, finish-line, secure-review")
        res = run_json("--lane", "slow", t.write(self.d, "j.jsonl"))
        row = res["tasks"][0]
        self.assertEqual(row["overclaimed"], ["secure-review"])
        self.assertEqual(row["verdict"], "yellow")

    def test_alias_of_a_third_party_skill_counts_for_the_core_name(self):
        t = Transcript().skill("superpowers:test-driven-development").skill("systematic-debugging")
        res = run_json("--lane", "slow", t.write(self.d, "k.jsonl"))
        self.assertIn("tdd", res["tasks"][0]["invoked"])
        self.assertIn("debugging", res["tasks"][0]["invoked"])

    def test_adherence_80_with_every_gate_is_yellow(self):
        t = full_slow(Transcript())
        lines = [l for l in t.lines if not (l["type"] == "assistant" and any(
            c.get("name") == "Skill" and c["input"]["skill"] == "impact-map" for c in l["message"]["content"]))]
        t.lines = lines
        t.say("Skills used: deliver-task, tdd, review, finish-line")
        res = run_json("--lane", "slow", t.write(self.d, "l.jsonl"))
        row = res["tasks"][0]
        self.assertEqual(row["adherence"], 80.0)
        self.assertEqual(row["gates_skipped"], [])
        self.assertEqual(row["verdict"], "yellow")

    def test_tokens_count_one_api_call_once_and_keep_the_context_peak(self):
        t = Transcript()
        u = {"input_tokens": 100, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 5000, "output_tokens": 50}
        t.tool("Bash", {"command": "ls"}, usage=u, mid="msg_same")
        t.tool("Bash", {"command": "pwd"}, usage=u, mid="msg_same")  # same API call, two content blocks
        t.tool("Bash", {"command": "id"}, usage={"input_tokens": 1, "cache_creation_input_tokens": 0,
                                                 "cache_read_input_tokens": 9000, "output_tokens": 7})
        res = run_json("--lane", "study", t.write(self.d, "m.jsonl"))
        row = res["tasks"][0]
        self.assertEqual(row["api_calls"], 2)
        self.assertEqual(row["tokens_out"], 57)
        self.assertEqual(row["context_peak"], 9001)

    def test_escape_of_the_task_pr_lowers_the_score_and_blocks_green(self):
        p = full_slow(Transcript()).write(self.d, "n.jsonl")
        esc = os.path.join(self.d, "escapes.jsonl")
        with open(esc, "w") as f:
            f.write(json.dumps({"date": "2026-12-22", "bug": "BUG-1", "pr": "https://example.com/o/r/pull/7",
                                "origin_sha": None, "traced_by": "blame", "evidence": "blame line"}) + "\n")
        res = run_json("--lane", "slow", p, "--pr", "https://example.com/o/r/pull/7", "--escapes", esc)
        row = res["tasks"][0]
        self.assertEqual(row["escapes"], 1)
        self.assertEqual(row["score"], 90)
        self.assertEqual(row["verdict"], "yellow")

    def test_batch_file_scores_each_task_and_ranks_the_misses(self):
        a = Transcript().skill("deliver-task").write(self.d, "o.jsonl")
        b = Transcript().skill("deliver-task").skill("tdd").write(self.d, "p.jsonl")
        tasks = os.path.join(self.d, "tasks.json")
        with open(tasks, "w") as f:
            json.dump({"tasks": [
                {"task": "A", "lane": "slow", "kind": "standard author", "transcripts": [a]},
                {"task": "B", "lane": "slow", "kind": "strong author", "transcripts": [b]}]}, f)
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
        res = run_json("--tasks", tasks)
        self.assertEqual(res["tasks"][0]["verdict"], "green")

    def test_time_window_keeps_only_the_entries_of_the_task(self):
        # a main session holds many tasks: --since and --until cut it to the window of one task
        t = Transcript().skill("deliver-task")  # minute 1 and 2
        t.skill("impact-map")                   # minute 3 and 4
        t.skill("tdd")                          # minute 5 and 6
        p = t.write(self.d, "w.jsonl")
        res = run_json("--lane", "slow", p, "--since", "2026-12-21T12:03:00", "--until", "2026-12-21T12:04:30")
        self.assertEqual(res["tasks"][0]["invoked"], ["impact-map"])

    def test_review_lane_accepts_any_review_skill(self):
        # lane table: review = one of review, secure-review, post-wave-audit
        t = Transcript().skill("secure-review")
        res = run_json("--lane", "review", t.write(self.d, "x.jsonl"))
        self.assertEqual(res["tasks"][0]["adherence"], 100.0)
        self.assertEqual(res["tasks"][0]["missing"], [])

    def test_audit_lane_takes_a_security_specialist(self):
        t = Transcript().skill("vulnerability-management")
        res = run_json("--lane", "audit", t.write(self.d, "y.jsonl"))
        self.assertEqual(res["tasks"][0]["verdict"], "green")

    def test_brief_with_the_three_fixed_lines_is_counted(self):
        # plan-and-execute/references/subagent-brief.md: entry skill, root cause with evidence, Skills used
        t = Transcript()
        t.lines.append({"type": "user", "timestamp": "2026-12-21T11:59:00.000Z", "message": {"role": "user", "content":
            "1. First action, before any read of the code or any edit: invoke the entry skill: deliver-task.\n"
            "2. For a bug or a defect: the root cause only with evidence from the real environment.\n"
            "3. The final report ends with \"Skills used: <names>\".\nTask: fix it."}})
        t.skill("deliver-task")
        res = run_json("--lane", "slow", t.write(self.d, "z.jsonl"))
        self.assertEqual(res["tasks"][0]["brief_lines"], 3)
        bare = Transcript()
        bare.lines.append({"type": "user", "timestamp": "2026-12-21T11:59:00.000Z",
                           "message": {"role": "user", "content": "Fix the bug in the parser."}})
        bare.skill("deliver-task")
        res = run_json("--lane", "slow", bare.write(self.d, "z2.jsonl"))
        self.assertEqual(res["tasks"][0]["brief_lines"], 0)

    def test_markdown_table_has_one_row_per_task(self):
        p = full_slow(Transcript()).write(self.d, "r.jsonl")
        code, out, err = run("--lane", "slow", "--task", "Wave X", p)
        self.assertEqual(code, 0, err)
        self.assertIn("| Wave X | slow |", out)
        self.assertIn("| 100 |", out)


class NoSecrets(unittest.TestCase):
    def test_commands_and_tool_output_never_reach_the_output(self):
        d = tempfile.mkdtemp(prefix="adh-")
        t = Transcript().skill("deliver-task").bash(SECRET_CMD, SECRET_OUT)
        t.bash("python3 -m pytest " + SECRET_CMD, SECRET_OUT + "\n1 failed", True)
        t.say("Skills used: deliver-task, " + "ghp_test_FAKE0000000000000000000000000000")
        p = t.write(d, "s.jsonl")
        for fmt in ("md", "json"):
            code, out, err = run("--lane", "slow", p, "--format", fmt)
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
        self.check_usage("--lane", "slow", "/nonexistent/x.jsonl")

    def test_unknown_lane(self):
        d = tempfile.mkdtemp(prefix="adh-")
        self.check_usage("--lane", "turbo", Transcript().skill("x").write(d, "t.jsonl"))

    def test_no_transcript(self):
        self.check_usage("--lane", "slow")

    def test_empty_transcript(self):
        d = tempfile.mkdtemp(prefix="adh-")
        p = os.path.join(d, "empty.jsonl")
        open(p, "w").close()
        self.check_usage("--lane", "slow", p)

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
