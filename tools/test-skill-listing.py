#!/usr/bin/env python3
"""Tests of tools/skill-listing.py: what a session lists (check), the tiers (plan), the settings (apply).

Every transcript, tier file and settings file here is synthetic, and `claude` is a fake program on the
PATH: no model call, no network. Expected numbers are counted by hand next to the assertion.

Usage: tools/test-skill-listing.py   (no arguments; verify.sh runs it)
Exit 0 when every case passed, 1 when a case failed, 2 on a usage error.
"""
import contextlib
import importlib.util
import io
import json
import os
import random
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

try:
    import resource
except ImportError:  # not on Windows
    resource = None

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "skill-listing.py")
spec = importlib.util.spec_from_file_location("skill_listing", SCRIPT)
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)

HEAD = "The following skills are available for use with the Skill tool:"
SERVERS = "The skills below are served by MCP servers. Use them as any other skill."
SERVERS_END = "End of the skills that MCP servers serve."
SHORTENED = "This list is shortened to save room: a description that ends in \u2026 is cut there."
ALPHA = "- alpha: Fixes bugs. Use when asked."
BETA = "- beta: Plans work. Use when asked."
BUDGET = "SLASH_COMMAND_TOOL_CHAR_BUDGET"


def attachment(lines, initial=True, names=None, **extra):
    """One `skill_listing` attachment, as the agent tool writes it in a transcript."""
    names = names if names is not None else [re.match(r"- (\S+?)(?: \(.*?\))?(?:: |$)", x).group(1)
                                             for x in lines if x.startswith("- ")]
    return {"type": "attachment", "isSidechain": False,
            "attachment": {"type": "skill_listing", "content": "\n".join(lines), "names": names,
                           "skillCount": len(names), "isInitial": initial}, **extra}


def blob(text, role="system"):
    """One request record whose message holds the listing as text, between other reminders."""
    return {"type": "api-request-blob", "hash": "0" * 64,
            "message": {"role": role, "content": [{"type": "text", "text": text}]}}


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="listing-")
        self.addCleanup(shutil.rmtree, self.d)
        self.root = os.path.join(self.d, "repo")
        for family, name in (("workflow", "alpha"), ("quality", "beta")):
            folder = os.path.join(self.root, "core", family, name)
            os.makedirs(folder)
            with open(os.path.join(folder, "SKILL.md"), "w") as f:
                f.write(f"---\nname: {name}\ndescription: d\n---\n")

    def path(self, name, text):
        p = os.path.join(self.d, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def transcript(self, *records, name="s.jsonl"):
        return self.path(name, "".join(json.dumps(r) + "\n" for r in records))

    def run_tool(self, *args, env=None, cwd=None, file_limit=None):
        limit = file_limit and (lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (file_limit, file_limit)))
        r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True,
                           env=env, cwd=cwd or self.d, timeout=60, preexec_fn=limit)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout, r.stderr

    def check(self, *args, **kw):
        return self.run_tool("check", "--root", self.root, *args, **kw)

    def check_json(self, *args):
        code, out, err = self.check("--format", "json", *args)
        return code, json.loads(out)["sessions"]


class Check(Base):
    def test_every_core_description_whole_exits_0(self):
        code, out, _ = self.check(self.transcript(attachment([ALPHA, BETA, "- gamma", "- delta"])))
        for line in ("names in the listing: 4", "names with description: 2", "names with a cut description: 0",
                     "core with description: 2 of 2", "core with a cut description: 0", "core with name only: 0",
                     "core absent: 0",
                     # 36 + 35 + 7 + 7 characters and 3 line breaks
                     "size: 88 characters"):
            self.assertIn(line + "\n", out)
        self.assertEqual(code, 0)

    def test_a_core_skill_by_name_only_exits_1(self):
        code, out, _ = self.check(self.transcript(attachment([ALPHA, "- beta"])))
        self.assertIn("core with description: 1 of 2\n", out)
        self.assertIn("core with name only: 1 (beta)\n", out)
        self.assertEqual(code, 1)

    def test_a_core_skill_absent_exits_1(self):
        code, out, _ = self.check(self.transcript(attachment([ALPHA, "- gamma: Something else."])))
        self.assertIn("core absent: 1 (beta)\n", out)
        self.assertEqual(code, 1)

    def test_a_cut_description_exits_1(self):
        # the shortened form of the list: every skill keeps two words and the ellipsis
        code, out, _ = self.check(self.transcript(
            attachment([ALPHA, "- beta: Plans work\u2026", "- gamma: Turns the\u2026", "", SHORTENED])))
        self.assertIn("names with a cut description: 2\n", out)
        self.assertIn("core with description: 1 of 2\n", out)
        self.assertIn("core with a cut description: 1 (beta)\n", out)
        self.assertEqual(code, 1)
        inside = self.transcript(attachment([ALPHA, "- beta: Plans\u2026 and builds."]))
        self.assertEqual(self.check(inside)[0], 0, "an ellipsis inside the text is not a cut")

    def test_text_format_equals_attachment_format(self):
        lines = [ALPHA, "- beta", "- other:thing (second name): Does things.", "- multi: First line.",
                 "Second line of the same description.", "", SERVERS, '- srv:one: "Quoted text"', "- srv:two",
                 SERVERS_END]
        after = "\n\n" + SHORTENED + "\n\n# Other instructions\n\n- beta: a bullet that is no skill\n- not-a-skill: x\n"
        text = "Agent types:\n- alpha: not a skill here\n\n" + HEAD + "\n\n" + "\n".join(lines) + after
        a, b = self.transcript(attachment(lines + ["", SHORTENED])), self.transcript(blob(text), name="t.jsonl")
        for args in ([], ["--format", "json"]):
            (code_a, out_a, _), (code_b, out_b, _) = self.check(a, *args), self.check(b, *args)
            self.assertEqual((code_a, out_a), (code_b, out_b.replace("t.jsonl", "s.jsonl")))
            self.assertEqual(code_a, 1)
        _, (row,) = self.check_json(b)
        self.assertEqual((row["names"], row["with_description"]), (6, 4))  # alpha, other:thing, multi, srv:one
        self.assertEqual(row["core_name_only"], ["beta"])
        both = self.transcript(attachment([ALPHA, BETA]), blob(HEAD + "\n\n" + ALPHA + "\n- beta"), name="both.jsonl")
        self.assertEqual(self.check(both)[0], 0, "the attachment wins over the text that repeats it")
        wrapped = self.transcript(blob("<system-reminder>\n" + HEAD + "\n\n" + ALPHA + "\n" + BETA
                                       + "\n</system-reminder>", role="user"), name="w.jsonl")
        self.assertEqual(self.check(wrapped)[0], 0)

    def test_a_quoted_listing_does_not_count(self):
        quoted = HEAD + "\n\n" + ALPHA + "\n" + BETA + "\n"
        inner = json.dumps(attachment([ALPHA, BETA]))
        p = self.transcript(
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "t", "content": quoted + inner}]}},
            {"type": "user", "message": {"role": "user", "content": "please read this: " + quoted}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": quoted}]}})
        code, out, _ = self.check(p)
        self.assertIn("no listing", out)
        self.assertEqual(code, 1)

    def test_partial_listing_adds_and_full_listing_replaces(self):
        first, more = attachment([ALPHA, BETA]), attachment(["- gamma: Extra."], initial=False)
        later = attachment([ALPHA, "- beta", "- delta"])
        p = self.path("s.jsonl", json.dumps(first) + "\n{broken skill_listing\n" + json.dumps(more) + "\n")
        code, (row,) = self.check_json(p)
        self.assertEqual((code, row["names"], row["with_description"]), (0, 3, 3))
        # 36 + 35 + 15 characters and 2 line breaks
        self.assertEqual(row["characters"], 88)
        code, (row,) = self.check_json(self.transcript(first, more, later))
        self.assertEqual((code, row["names"], row["core_name_only"]), (1, 3, ["beta"]))

    def test_a_later_partial_listing_wins_on_the_same_skill(self):
        code, (row,) = self.check_json(self.transcript(attachment([ALPHA, "- beta"]), attachment([BETA], initial=False)))
        self.assertEqual((code, row["names"], row["core_name_only"]), (0, 2, []))

    def test_a_bullet_inside_a_description_is_not_a_skill(self):
        # the transcript says which names are skills; the bullet has the shape of an entry
        code, (row,) = self.check_json(self.transcript(
            attachment([ALPHA, "- gamma: Steps:", "- beta: only a word here", "- delta"], names=["alpha", "gamma", "delta"])))
        self.assertEqual((code, row["names"], row["with_description"], row["core_absent"]), (1, 3, 2, ["beta"]))

    def test_one_bad_transcript_of_three_exits_1(self):
        good = [self.transcript(attachment([ALPHA, BETA]), name=n) for n in ("a.jsonl", "b.jsonl")]
        bad = self.transcript(attachment([ALPHA, "- beta"], isSidechain=True), name="c.jsonl")
        code, out, _ = self.check(*good, bad)
        self.assertEqual(code, 1)
        self.assertIn("| a.jsonl | main | 2 | 2 | 0 | 2 | 0 | 0 | 0 |", out)
        self.assertIn("| c.jsonl | subagent | 2 | 1 | 0 | 1 | 0 | 1 | 0 |", out)
        self.assertIn("sessions with every core description: 2 of 3\n", out)
        self.assertIn("  beta: 1 of 3\n", out)
        self.assertNotIn("  alpha:", out)
        self.assertEqual(self.check(*good)[0], 0)

    def test_no_private_name_or_text_is_printed(self):
        p = self.transcript(
            attachment([ALPHA, "- beta", "- acme-payroll: Runs the payroll of Acme."]),
            {"type": "user", "message": {"role": "user", "content": "token test-ghp-not-real"}},
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "content": "password=test-hunter2"}]}})
        for args in ([p], ["--format", "json", p], [p, p]):
            _, out, err = self.check(*args)
            for private in ("acme", "Acme", "test-ghp", "hunter2"):
                self.assertNotIn(private, out + err)

    def test_random_listings_round_trip(self):
        rng = random.Random(20261221)
        part = "abcXYZ019._-"
        words = ["use", "when:", "a - b", "(x)", "- c", "\u00e7\u00e3o", "`q`", "x: y", "\"z\"", "&lt;p&gt;"]
        for _ in range(300):
            want = {}
            for _ in range(rng.randint(1, 12)):
                name = ":".join("".join(rng.choice(part) for _ in range(rng.randint(1, 9)))
                                for _ in range(rng.randint(1, 3)))
                label = name + rng.choice(["", "", " (other-name)"])
                text = " ".join(rng.choice(words) for _ in range(rng.randint(0, 6)))
                if text and rng.random() < 0.3:
                    text += "\nsecond line"
                want[name] = (label, text)
            body = "\n".join(f"- {label}" + (f": {text}" if text else "") for label, text in want.values())
            got = sl.parse(body)
            self.assertEqual([(n, e.label, e.description) for n, e in got.items()],
                             [(n, label, text) for n, (label, text) in want.items()], body)

    def test_usage_errors_exit_2(self):
        good = self.transcript(attachment([ALPHA, BETA]))
        notes = self.path("notes.txt", "nothing to see\n")
        empty = os.path.join(self.d, "empty")
        os.makedirs(empty)
        for args, words in ((["check"], "transcript"), (["check", os.path.join(self.d, "none.jsonl")], "cannot read"),
                            (["check", self.d], "cannot read"), (["check", notes], "not a transcript"),
                            (["check", "--root", empty, good], "no core skill"),
                            (["check", "--run", good], "--run"), (["check", "--settings", good, good], "--run"),
                            ([], ""), (["frobnicate"], "")):
            code, out, err = self.run_tool(*args)
            self.assertEqual(code, 2, (args, out, err))
            self.assertIn(words, err)

    def test_help_is_the_same_text_for_every_command(self):
        full = self.run_tool("--help")
        self.assertEqual(full[0], 0)
        self.assertIn("Exit 0 when", full[1])
        for command in ("check", "plan", "apply"):
            self.assertEqual(self.run_tool(command, "--help"), full)

    def test_a_saved_listing_is_read_like_its_transcript(self):
        p, saved = self.transcript(attachment([ALPHA, "- beta", "", SHORTENED])), os.path.join(self.d, "list.txt")
        code, _, _ = self.check("--save", saved, p)
        self.assertEqual(code, 1)
        with open(saved, encoding="utf-8") as f:
            self.assertEqual(f.read(), ALPHA + "\n- beta\n")
        self.assertEqual(stat.S_IMODE(os.stat(saved).st_mode), 0o600)
        self.assertEqual(self.check_json(saved)[1][0]["core_name_only"], ["beta"])
        self.assertEqual(self.check("--save", saved, p, p)[0], 2)  # one listing per file

    def test_prefix_names_the_installed_copy(self):
        p = self.transcript(attachment(["- sk-alpha: Fixes bugs.", "- sk-beta: Plans work."]))
        self.assertEqual(self.check(p)[0], 1)
        self.assertEqual(self.check("--prefix", "sk-", p)[0], 0)


FAKE_CLAUDE = """#!{python}
import json, os, shutil, sys, time
arg = dict(zip(sys.argv, sys.argv[1:]))
with open(os.environ["FAKE_LOG"], "w") as f:
    json.dump({{"argv": sys.argv[1:], "budget": os.environ.get("{budget}"), "stdin": sys.stdin.read()}}, f)
time.sleep(float(os.environ.get("FAKE_SLEEP", "0")))
folder = os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "projects", "p")
for source, target in (("FAKE_MAIN", arg["--session-id"] + ".jsonl"),
                       ("FAKE_SUBAGENT", arg["--session-id"] + "/subagents/agent-1.jsonl")):
    if os.environ.get(source):
        os.makedirs(os.path.dirname(os.path.join(folder, target)), exist_ok=True)
        shutil.copy(os.environ[source], os.path.join(folder, target))
sys.exit(int(os.environ.get("FAKE_EXIT", "0")))
"""


class FreshRun(Base):
    """`check --run` with a fake `claude` that writes the transcript it is told to."""

    def setUp(self):
        super().setUp()
        self.bin, self.log = os.path.join(self.d, "bin"), os.path.join(self.d, "log.json")
        os.makedirs(self.bin)
        fake = os.path.join(self.bin, "claude")
        with open(fake, "w") as f:
            f.write(FAKE_CLAUDE.format(python=sys.executable, budget=BUDGET))
        os.chmod(fake, 0o755)
        self.good = self.transcript(attachment([ALPHA, BETA]), name="good")
        self.bad = self.transcript(attachment([ALPHA, "- beta"]), name="bad")
        self.config = os.path.join(self.d, "config")
        os.makedirs(os.path.join(self.config, "projects", "p"))
        shutil.copy(self.bad, os.path.join(self.config, "projects", "p", "another-session.jsonl"))

    def fresh(self, *args, **env):
        base = {k: v for k, v in os.environ.items() if k not in (BUDGET, "CLAUDECODE")}
        code, out, err = self.check("--run", *args, env={
            **base, "PATH": self.bin, "CLAUDE_CONFIG_DIR": self.config, "FAKE_LOG": self.log, **env})
        seen = None
        if os.path.exists(self.log):
            with open(self.log) as f:
                seen = json.load(f)
            os.remove(self.log)
        return code, out, err, seen

    def test_run_reads_the_transcript_of_its_own_session(self):
        settings = self.path("planned.json", "{}")
        code, out, _, seen = self.fresh("--settings", "planned.json", "--model", "m-small", FAKE_MAIN=self.good)
        self.assertEqual(code, 0, out)
        arg = dict(zip(seen["argv"], seen["argv"][1:]))
        self.assertEqual((seen["argv"][0], arg["--settings"], arg["--model"]), ("-p", settings, "m-small"))
        self.assertIn(f"transcript: {arg['--session-id']}.jsonl (main)\n", out)
        self.assertEqual(self.fresh(FAKE_MAIN=self.bad)[0], 1)

    def test_run_subagent_measures_the_subagent(self):
        code, out, _, seen = self.fresh("--subagent", FAKE_MAIN=self.good, FAKE_SUBAGENT=self.bad)
        self.assertEqual(code, 1)
        self.assertIn("transcript: agent-1.jsonl (subagent)\n", out)
        self.assertIn("Agent tool", seen["stdin"])
        self.assertEqual(self.fresh("--subagent", FAKE_MAIN=self.bad, FAKE_SUBAGENT=self.good)[0], 0)
        code, _, err, _ = self.fresh("--subagent", FAKE_MAIN=self.good)
        self.assertEqual(code, 2)
        self.assertIn("no subagent", err)

    def test_run_drops_a_budget_inherited_from_an_agent_session(self):
        inside = {"CLAUDECODE": "1", BUDGET: "50000"}
        _, _, err, seen = self.fresh(FAKE_MAIN=self.good, **inside)
        self.assertIsNone(seen["budget"])
        self.assertIn(BUDGET, err)
        # exported by the person in a terminal, it is part of what every session of that person gets
        _, _, err, seen = self.fresh(FAKE_MAIN=self.good, **{BUDGET: "50000"})
        self.assertEqual((seen["budget"], err), ("50000", ""))

    def test_run_full_raises_the_budget_for_that_run_only(self):
        saved = os.path.join(self.d, "full.txt")
        code, _, _, seen = self.fresh("--full", "--save", saved, FAKE_MAIN=self.good)
        self.assertEqual(code, 0)
        settings = json.loads(dict(zip(seen["argv"], seen["argv"][1:]))["--settings"])
        self.assertGreaterEqual(int(settings["env"][BUDGET]), 1000000)
        self.assertEqual(list(settings), ["env"])
        with open(saved) as f:
            self.assertEqual(f.read(), ALPHA + "\n" + BETA + "\n")
        code, _, err, seen = self.fresh("--full", "--settings", self.path("s.json", "{}"), FAKE_MAIN=self.good)
        self.assertEqual((code, seen), (2, None))

    def test_run_names_the_overrides_with_no_effect(self):
        # a skill of a marketplace plugin ignores the override, and `plan` counted only its name
        shown = self.transcript(attachment([ALPHA, BETA, "- shop:pay: Pays.", "- notes", "- late: Text.", "- gone2"]),
                                name="shown")
        settings = self.path("planned.json", json.dumps({"skillOverrides": {
            "shop:pay": "name-only", "notes": "name-only", "late": "off", "gone": "off", "gone2": "off", "alpha": "on"}}))
        code, out, _, _ = self.fresh("--settings", settings, FAKE_MAIN=shown)
        self.assertEqual(code, 0)
        self.assertIn("overrides with no effect: 3 (gone2, late, shop:pay)\n", out)
        self.assertNotIn("overrides", self.fresh("--settings", self.path("s.json", "{}"), FAKE_MAIN=shown)[1])

    def test_run_failures_exit_2(self):
        for words, args, env in (("not installed", [], {"PATH": self.d}), ("exit 3", [], {"FAKE_EXIT": "3"}),
                                 ("no transcript", [], {}), ("1 s", ["--timeout", "1"], {"FAKE_SLEEP": "20"}),
                                 ("cannot read", ["--settings", "none.json"], {}),
                                 ("not valid JSON", ["--settings", self.good + "x"], {})):
            if words == "not valid JSON":
                self.path("goodx", "{,}")
            code, _, err, seen = self.fresh(*args, **{"FAKE_MAIN": "" if words == "no transcript" else self.good, **env})
            self.assertEqual(code, 2, words)
            self.assertIn(words, err)
            if args[:1] == ["--settings"]:
                self.assertIsNone(seen, "a bad settings file stops before the call")


GAMMA = "- gamma: Keeps notes."
FULL = [ALPHA, BETA, GAMMA, "- delta (second name): Long text.", "- eps:Thing: Does what beta does.", "- zeta: Typed."]
TIERS = """# tiers of a test environment
skills:
  gamma: {"tier": "on", "reason": "used every week"}

  # called by name
  delta: {"tier": "name-only", "reason": "the name says it"}
  eps:Thing: {"tier": "off", "reason": "beta does this job", "replaced_by": "beta"}  # read on 2026-12-21
  "zeta": {"tier": "user-invocable-only", "reason": "a person types it"}
notes:
  eps:Thing: whatever the owner writes here is not read
"""


class Tiered(Base):
    def setUp(self):
        super().setUp()
        self.tiers = self.path("tiers.yaml", TIERS)
        self.full = self.transcript(attachment(FULL))


class Plan(Tiered):
    def plan(self, *args, tiers=None, listing=None):
        return self.run_tool("plan", "--root", self.root, "--tiers", tiers or self.tiers,
                             "--listing", listing or self.full, *args)

    def with_line(self, line):
        """The tier file with one more line in the block, and the number of that line."""
        lines = TIERS.split("\n")
        lines.insert(2, line)
        return self.path("more.yaml", "\n".join(lines))

    def test_plan_prints_overrides_and_budget(self):
        code, out, err = self.plan()
        self.assertEqual(code, 0, err)
        # 36 + 35 + 21 characters of `on` lines, 21 of "- delta (second name)", 3 line breaks: 116.
        # 116 x 1.15 = 133.4
        self.assertEqual(json.loads(out), {
            "env": {BUDGET: "134"},
            "skillOverrides": {"delta": "name-only", "eps:Thing": "off", "zeta": "user-invocable-only"}})
        self.assertIn("4 names in 116 characters", err)
        self.assertEqual(json.loads(self.plan("--margin", "0")[1])["env"][BUDGET], "116")
        for margin in ("-5", "101"):
            self.assertEqual(self.plan("--margin", margin)[0], 2)

    def test_the_tier_file_is_yaml(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML not installed; the gate of the repository installs it in CI")
        data = yaml.safe_load(TIERS)["skills"]
        self.assertEqual({k: v["tier"] for k, v in data.items()}, sl.read_tiers(self.tiers))

    def test_plan_refuses_a_core_skill_out_of_on(self):
        code, out, err = self.plan(tiers=self.with_line('  beta: {"tier": "off", "reason": "no"}'))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("beta", err)
        self.assertEqual(self.plan(tiers=self.with_line('  beta: {"tier": "on", "reason": "core"}'))[0], 0)

    def test_plan_refuses_a_listing_without_the_on_descriptions(self):
        for gamma, words in (("- gamma", "gamma"), ("- gamma: Keeps\u2026", "gamma"), ("- beta2", "beta2")):
            code, out, err = self.plan(listing=self.transcript(attachment([ALPHA, BETA, gamma]), name="p.jsonl"))
            self.assertEqual((code, out), (2, ""), gamma)
            self.assertIn(words, err)
            self.assertIn("--full", err)
        # a core skill the listing does not have cannot be sized either
        code, _, err = self.plan(listing=self.transcript(attachment([ALPHA, GAMMA]), name="q.jsonl"))
        self.assertEqual(code, 2)
        self.assertIn("beta", err)
        # 1536 characters is the cap of the agent tool for one description, whatever the budget
        for length, code in ((1535, 0), (1534, 2)):
            capped = self.transcript(attachment(FULL + ["- long: " + "x" * length + "\u2026"]), name="r.jsonl")
            self.assertEqual(self.plan(listing=capped)[0], code)

    def test_plan_reports_untiered_and_unlisted(self):
        ghost = self.with_line('  ghost: {"tier": "off", "reason": "removed last month"}')
        code, out, err = self.plan(tiers=ghost, listing=self.transcript(
            attachment(FULL + ["- new-one: Just installed."]), name="p.jsonl"))
        self.assertEqual(code, 0)
        self.assertIn("without a tier line, counted as on: 1 (new-one)\n", err)
        self.assertIn("in the tier file and not listed: 1 (ghost)\n", err)
        self.assertEqual(json.loads(out)["skillOverrides"]["ghost"], "off")
        # 116 + 26 characters and one line break: 143 x 1.15 = 164.45
        self.assertEqual(json.loads(out)["env"][BUDGET], "165")

    def test_plan_joins_listings_of_two_kinds_of_session(self):
        # an interactive session lists skills of MCP servers that a headless one does not
        more = self.transcript(attachment([ALPHA, "- beta", GAMMA, "", SERVERS, '- srv:one: "Text."', SERVERS_END]),
                               name="i.jsonl")
        code, out, err = self.plan("--listing", more)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(self.plan("--margin", "0", "--listing", more)[1])["env"][BUDGET],
                         str(116 + 1 + len('- srv:one: "Text."')))

    def test_bad_tier_lines_exit_2_with_the_line_number(self):
        for line, words in (('  x: {"tier": "of", "reason": "r"}', "name-only"), ('  x: {"tier": "off"}', "reason"),
                            ('  x: {"tier": "off", "reason": " "}', "reason"), ("  x: off", "expected"),
                            ("  - x", "expected"), ('  x: {"tier": "off", "reason": "r"} y', "expected"),
                            ('  x: {"tier": "off", "reason": "r"', "expected"),
                            ('  x: {"tier": "on", "tier": "off", "reason": "r"}', "expected"),
                            ('  x: ["off"]', "expected")):
            code, out, err = self.plan(tiers=self.with_line(line))
            self.assertEqual((code, out), (2, ""), line)
            self.assertIn("more.yaml:3:", err)
            self.assertIn(words, err)
        code, _, err = self.plan(tiers=self.path("more.yaml", TIERS.replace("  # called by name\n",
                                 '  gamma: {"tier": "off", "reason": "twice"}\n')))
        self.assertEqual(code, 2)
        self.assertIn("more.yaml:5:", err)
        for text in ("", "skills:\n", 'gamma: {"tier": "on", "reason": "no block"}\n'):
            self.assertEqual(self.plan(tiers=self.path("more.yaml", text))[0], 2)
        self.assertEqual(self.plan(tiers=os.path.join(self.d, "none.yaml"))[0], 2)
        with open(os.path.join(self.d, "latin.yaml"), "wb") as f:
            f.write(TIERS.replace("every week", "toda ter\u00e7a").encode("latin-1"))
        code, _, err = self.plan(tiers=os.path.join(self.d, "latin.yaml"))
        self.assertEqual(code, 2)
        self.assertIn("latin.yaml: not UTF-8 text", err)


# the owner's file: own order, four spaces, an inline list, accents, a key the tool must not know about
SETTINGS = """{
    "model": "m-large",
    "permissions": {"allow": ["Bash(ls:*)", "Read"], "deny": []},
    "skillOverrides": {
        "other": "off",
        "alpha": "name-only",
        "gamma": "off",
        "delta": "off"
    },
    "env": {
        "TOKEN_OF_A_SERVICE": "test-secret-token",
        "LANG": "pt_BR"
    },
    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "notify --key test-secret-token"}]}]},
    "zeta": "fim da sess\u00e3o"
}
"""


class Apply(Tiered):
    def setUp(self):
        super().setUp()
        self.folder = os.path.join(self.d, "home")
        os.makedirs(self.folder)
        self.settings = self.write(SETTINGS)

    def write(self, text, name="settings.json", mode=0o600):
        p = os.path.join(self.folder, name)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.chmod(p, mode)
        return p

    def read(self, path=None):
        with open(path or self.settings, encoding="utf-8", newline="") as f:
            return f.read()

    def apply(self, *args, settings=None, **kw):
        return self.run_tool("apply", "--root", self.root, "--tiers", self.tiers, "--listing", self.full,
                             "--settings", settings or self.settings, *args, **kw)

    def copies(self):
        return sorted(n for n in os.listdir(self.folder) if ".bak-" in n)

    def test_apply_without_confirm_changes_nothing(self):
        code, out, err = self.apply()
        self.assertEqual(code, 2)
        self.assertIn("--confirm", err)
        self.assertIn(f"env.{BUDGET}: unset -> 134\n", out)
        self.assertEqual((self.read(), os.listdir(self.folder)), (SETTINGS, ["settings.json"]))

    def test_apply_changes_only_two_keys(self):
        code, out, err = self.apply("--confirm")
        self.assertEqual(code, 0, err)
        # written by hand: the block of the overrides changes, one line enters `env`, the rest is the same text
        want = SETTINGS.replace("""        "other": "off",
        "alpha": "name-only",
        "gamma": "off",
        "delta": "off"
""", """        "other": "off",
        "delta": "name-only",
        "eps:Thing": "off",
        "zeta": "user-invocable-only"
""").replace("""        "LANG": "pt_BR"
""", f"""        "LANG": "pt_BR",
        "{BUDGET}": "134"
""")
        self.assertEqual(self.read(), want)
        self.assertEqual(stat.S_IMODE(os.stat(self.settings).st_mode), 0o600)

    def test_apply_leaves_a_copy(self):
        self.write(SETTINGS, mode=0o640)
        self.assertEqual(self.apply("--confirm")[0], 0)
        (copy,) = self.copies()
        self.assertRegex(copy, r"^settings\.json\.bak-\d{8}-\d{6}$")
        copy = os.path.join(self.folder, copy)
        self.assertEqual((self.read(copy), stat.S_IMODE(os.stat(copy).st_mode)), (SETTINGS, 0o640))

    def test_apply_keeps_foreign_overrides_and_frees_the_core(self):
        _, out, _ = self.apply("--confirm")
        got = json.loads(self.read())["skillOverrides"]
        self.assertEqual(got["other"], "off")
        self.assertNotIn("alpha", got)   # core
        self.assertNotIn("gamma", got)   # `on` in the tier file
        self.assertIn("skillOverrides: 2 added, 1 changed, 2 removed, 1 kept that the tier file does not name\n", out)

    def test_apply_keeps_an_accent_in_a_kept_override(self):
        self.write(SETTINGS.replace('"other"', '"revis\u00e3o"'))
        self.assertEqual(self.apply("--confirm")[0], 0)
        self.assertIn('"revis\u00e3o": "off"', self.read())

    def test_apply_never_prints_other_values(self):
        broken = self.write(SETTINGS.replace('"zeta": ', '"zeta" '), name="broken.json")
        for args, path in (([], None), (["--confirm"], None), (["--confirm"], broken)):
            _, out, err = self.apply(*args, settings=path)
            for private in ("test-secret-token", "TOKEN_OF_A_SERVICE", "notify", "m-large", "permissions", "other:", "sess"):
                self.assertNotIn(private, out + err)

    def test_apply_refuses_a_link_without_the_flag(self):
        link = os.path.join(self.d, "settings-link.json")
        os.symlink(self.settings, link)
        for args in ([], ["--confirm"]):
            code, out, err = self.apply(*args, settings=link)
            self.assertEqual((code, out), (2, ""))
            self.assertIn(f"{link} is a link to {os.path.realpath(self.settings)}", err)
            self.assertIn("--follow-link", err)
            self.assertEqual((self.read(), self.copies(), os.path.islink(link)), (SETTINGS, [], True))
        for tail in ("/", "/."):  # the same link, spelled so that `islink` says no
            self.assertEqual(self.apply("--confirm", settings=link + tail)[0], 2, tail)
            self.assertEqual((self.read(), self.copies()), (SETTINGS, []), tail)

    def test_follow_link_shows_the_target_and_keeps_the_link(self):
        link = os.path.join(self.d, "settings-link.json")
        os.symlink(self.settings, link)
        target = f"settings: {os.path.realpath(self.settings)} (the target of the link {link})\n"
        code, out, _ = self.apply("--follow-link", settings=link)
        self.assertEqual((code, self.read()), (2, SETTINGS))
        self.assertIn(target, out)
        code, out, _ = self.apply("--follow-link", "--confirm", settings=link)
        self.assertEqual(code, 0)
        self.assertIn(target, out)
        self.assertTrue(os.path.islink(link))
        self.assertEqual(json.loads(self.read())["env"][BUDGET], "134")
        (copy,) = self.copies()  # next to the target, and the output says where
        self.assertIn(f"copy: {os.path.join(os.path.realpath(self.folder), copy)}\n", out)

    def test_apply_refuses_a_read_only_file(self):
        os.chmod(self.settings, 0o444)
        code, _, err = self.apply("--confirm")
        self.assertEqual(code, 2)
        self.assertIn("read-only", err)
        self.assertEqual((self.read(), os.listdir(self.folder)), (SETTINGS, ["settings.json"]))
        self.assertEqual(stat.S_IMODE(os.stat(self.settings).st_mode), 0o444)

    @unittest.skipUnless(hasattr(os, "geteuid"), "no user ids on this system")
    def test_apply_refuses_a_file_of_another_user(self):
        real = os.geteuid
        self.addCleanup(setattr, os, "geteuid", real)
        os.geteuid = lambda: real() + 1
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            code = sl.main(["apply", "--root", self.root, "--tiers", self.tiers, "--listing", self.full,
                            "--settings", self.settings, "--confirm"])
        self.assertEqual((code, self.read(), os.listdir(self.folder)), (2, SETTINGS, ["settings.json"]))
        self.assertIn("belongs to another user", err.getvalue())

    def test_apply_keeps_the_group(self):
        other = [g for g in getattr(os, "getgroups", list)() if g != os.getegid()]
        if not other:
            self.skipTest("this user is in one group only")
        os.chown(self.settings, -1, other[0])
        self.assertEqual(self.apply("--confirm")[0], 0)
        for name in ("settings.json", *self.copies()):
            self.assertEqual(os.stat(os.path.join(self.folder, name)).st_gid, other[0], name)

    @unittest.skipUnless(resource, "no file size limit on this system")
    def test_a_write_cut_halfway_leaves_no_file(self):
        # the system stops the write inside the new file, then inside the copy of a longer old file
        padded = SETTINGS.replace('"other": "off",', '"other": "off",' + " " * 40000)
        for text, limit in ((SETTINGS, 100), (padded, 20000)):
            self.write(text)
            code, _, err = self.apply("--confirm", file_limit=limit)
            self.assertEqual((code, os.listdir(self.folder)), (2, ["settings.json"]), limit)
            self.assertEqual(self.read(), text)
            self.assertRegex(err, r"cannot read or write \S*/home/\S+: ")

    def copy_names(self):
        """The name of the copy for this second and for the next ones."""
        now = time.time()
        return [f"settings.json.bak-{time.strftime('%Y%m%d-%H%M%S', time.localtime(now + s))}" for s in range(-1, 9)]

    def test_the_copy_never_replaces_an_existing_file(self):
        names = self.copy_names()
        for name in names:
            self.write("older copy", name=name)
        self.assertEqual(self.apply("--confirm")[0], 2)
        self.assertEqual({self.read(os.path.join(self.folder, n)) for n in names}, {"older copy"})
        self.assertEqual((self.read(), sorted(os.listdir(self.folder))), (SETTINGS, ["settings.json", *names]))

    def test_the_copy_never_follows_a_link(self):
        mine = self.path("mine.txt", "mine")
        for name in self.copy_names():
            os.symlink(mine, os.path.join(self.folder, name))
        self.assertEqual(self.apply("--confirm")[0], 2)
        self.assertEqual((self.read(mine), self.read()), ("mine", SETTINGS))

    def test_apply_names_each_skill_it_changes(self):
        for args in ([], ["--confirm"]):
            _, out, _ = self.apply(*args)
            for line in ("off -> name-only: 1 (delta)", "off -> unset: 1 (gamma)", "name-only -> unset: 1 (alpha)",
                         "unset -> off: 1 (eps:Thing)", "unset -> user-invocable-only: 1 (zeta)"):
                self.assertIn(f"  {line}\n", out)

    def test_apply_warns_on_a_skill_an_agent_preloads(self):
        team = os.path.join(self.folder, "agents", "team")
        os.makedirs(team)
        for name, text in (("one.md", "---\nname: one\nskills: eps:Thing, alpha\n---\nzeta is only a word here\n"),
                           ("two.md", "---\nskills:\n  - zeta\n  - \"eps:Thing\"\ntools: Read, gamma\n---\n"),
                           ("three.md", "---\nname: three\n---\nskills: zeta\n")):
            with open(os.path.join(team, name), "w") as f:
                f.write(text)
        os.symlink("nowhere", os.path.join(team, "gone.md"))  # a link to nothing defines no agent
        _, out, _ = self.apply()
        self.assertIn("warning: hidden, and preloaded by an agent definition: "
                      "2 (eps:Thing in one.md, two.md; zeta in two.md)\n", out)
        shutil.rmtree(os.path.dirname(team))
        self.assertNotIn("warning", self.apply()[1])

    def test_apply_stops_when_more_than_the_two_keys_would_change(self):
        real = sl.edited
        self.addCleanup(setattr, sl, "edited", real)
        sl.edited = lambda *args: real(*args).replace("m-large", "m-other")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            code = sl.main(["apply", "--root", self.root, "--tiers", self.tiers, "--listing", self.full,
                            "--settings", self.settings, "--confirm"])
        self.assertEqual((code, self.read(), self.copies()), (2, SETTINGS, []))
        self.assertIn("nothing was written", err.getvalue())

    def test_apply_twice_is_a_no_op(self):
        self.apply("--confirm")
        first, copies = self.read(), self.copies()
        for args in (["--confirm"], []):
            code, out, _ = self.apply(*args)
            self.assertEqual(code, 0)
            self.assertIn("nothing to change", out)
        self.assertEqual((self.read(), self.copies()), (first, copies))

    def test_bad_settings_files_are_left_alone(self):
        for text in (SETTINGS[:-3], SETTINGS.replace('"zeta": ', '"model": '), "[]", '{"env": []}', "",
                     '{"skillOverrides": "off"}', "// note\n{}"):
            p = self.write(text, name="bad.json")
            code, out, err = self.apply("--confirm", settings=p)
            self.assertEqual((code, out), (2, ""), text[:20])
            self.assertIn("bad.json", err)
            self.assertEqual((self.read(p), self.copies()), (text, []))
        none = os.path.join(self.folder, "none.json")
        self.assertEqual(self.apply("--confirm", settings=none)[0], 2)
        self.assertFalse(os.path.exists(none))

    def test_apply_stops_when_the_folder_refuses_the_copy(self):
        if os.geteuid() == 0:
            self.skipTest("root writes in any folder")
        os.chmod(self.folder, 0o500)
        self.addCleanup(os.chmod, self.folder, 0o700)
        code, _, err = self.apply("--confirm")
        self.assertEqual(code, 2)
        self.assertIn("cannot read or write", err)
        self.assertEqual((self.read(), os.listdir(self.folder)), (SETTINGS, ["settings.json"]))

    def test_apply_never_overwrites_a_concurrent_change(self):
        copy = sl.leave_copy

        def another_program_writes(*args):
            path = copy(*args)
            self.write("{}")
            return path
        sl.leave_copy = another_program_writes
        self.addCleanup(setattr, sl, "leave_copy", copy)
        with self.assertRaises(sl.support.InputError):
            sl.write_settings(self.settings, SETTINGS, "{ }")
        self.assertEqual((self.read(), os.listdir(self.folder)), ("{}", ["settings.json"]))

    def test_a_write_that_fails_leaves_nothing_behind(self):
        def refuse(*args):
            raise OSError(28, "No space left on device", args[-1])
        for step in ("leave_copy", "replace"):
            place = sl if step == "leave_copy" else sl.os
            real = getattr(place, step)
            setattr(place, step, refuse)
            try:
                with self.assertRaises(OSError):
                    sl.write_settings(self.settings, SETTINGS, "{ }")
            finally:
                setattr(place, step, real)
            self.assertEqual((self.read(), os.listdir(self.folder)), (SETTINGS, ["settings.json"]), step)

    def test_random_settings_keep_every_other_byte(self):
        rng = random.Random(20261221)
        marks = {"skillOverrides": {"MARK-1": "off"}, "env": {"A": "1", BUDGET: "MARK-2", "Z": "}{,"}}

        def value(depth=0):
            kind = rng.randrange(7 if depth < 3 else 5)
            if kind == 5:
                return [value(depth + 1) for _ in range(rng.randrange(4))]
            if kind == 6:
                return {f"k{i}": value(depth + 1) for i in range(rng.randrange(4))}
            return [None, True, rng.randrange(-9, 9) / 4, 'q"\\{},:[] \u00e3\U0001f600\n', "x"][kind]
        for _ in range(200):
            keys = [f"key{i}" for i in range(rng.randrange(6))] + ["skillOverrides", "env"]
            rng.shuffle(keys)
            data = {k: marks.get(k, None) or value() for k in keys}
            indent = rng.choice([None, 2, 4, "\t"])
            old = json.dumps(data, indent=indent, ensure_ascii=rng.random() < 0.5) + rng.choice(["", "\n"])
            if rng.random() < 0.2:
                old = old.replace("\n", "\r\n")
            new = sl.edited(old, {"a": "off", "b:c": "name-only"}, "777")
            parts = re.split(r'\{\s*"MARK-1": "off"\s*\}|"MARK-2"', old)
            self.assertEqual(len(parts), 3)
            self.assertTrue(new.startswith(parts[0]) and new.endswith(parts[2]) and parts[1] in new, old)
            self.assertEqual(json.loads(new), {**data, "skillOverrides": {"a": "off", "b:c": "name-only"},
                                               "env": {"A": "1", BUDGET: "777", "Z": "}{,"}})
            self.assertEqual(list(json.loads(new)), keys)
            # without the two keys: they enter after the last member and nothing before it moves
            bare = {k: v for k, v in data.items() if k not in marks}
            old = json.dumps(bare, indent=indent)
            new = sl.edited(old, {"a": "off"}, "777")
            self.assertEqual(json.loads(new), {**bare, "skillOverrides": {"a": "off"}, "env": {BUDGET: "777"}})
            self.assertTrue(new.startswith(old[:-1].rstrip()), old)


if __name__ == "__main__":
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        sys.exit(0)
    if sys.argv[1:]:
        print("usage: test-skill-listing.py   (no arguments; see --help)", file=sys.stderr)
        sys.exit(2)
    res = unittest.main(argv=sys.argv[:1], exit=False, verbosity=1).result
    sys.exit(0 if res.wasSuccessful() else 1)
