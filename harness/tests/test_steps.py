"""Tests of harness/steps.py: the three steps of the chain that real sessions skip, asked at the moment they matter.

Rules under test, measured on two days of real work: the main session skipped the finish line in 18 of the 19 slow-lane
tasks it published; 57 of 91 messages to people went out over 4 hours after a writing skill, or with none;
7 of 51 pull requests got a fourth review round, which skill `review` does not have. False alarms are defects too, so
each rule has its cases that must pass.

Every name here is made up. Run: python3 -I harness/tests/test_steps.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, "entry_gate.py")
sys.path.insert(0, ROOT)
import agent_state  # noqa: E402
import entry_gate  # noqa: E402

HOUR = 3600
NOW = 1_780_000_000
HEADS = [c * 40 for c in "abcdef"]
SLACK = "mcp__chat__send_message_draft"


class Base(unittest.TestCase):
    ON = {"publish": True, "text": True, "rounds": True}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="steps-")
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.realpath(tmp.name)
        self.repo = self.clone("app", "acme/app")
        self.plain = os.path.join(self.dir, "notes")
        os.makedirs(self.plain)
        self.config = os.path.join(self.dir, "gate.json")
        self.configure(steps=self.ON)
        self.env = {"PATH": os.environ.get("PATH", ""), "SKILLS_STATE_DIR": os.path.join(self.dir, "state"),
                    "SKILLS_GATE_CONFIG": self.config, "CLAUDE_CONFIG_DIR": os.path.join(self.dir, "profile"),
                    "SKILLS_GATE_TEMP": os.path.join(self.dir, "temp")}
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        os.environ.update(self.env)
        self.now = NOW

    def clone(self, name, slug):
        repo = os.path.join(self.dir, "work", name)
        os.makedirs(os.path.join(repo, ".git"))
        with open(os.path.join(repo, ".git", "config"), "w") as fh:
            fh.write(f'[core]\n\tbare = false\n[remote "origin"]\n\turl = https://github.com/{slug}.git\n')
        return repo

    def configure(self, **config):
        with open(self.config, "w") as fh:
            json.dump(config, fh)

    def call(self, tool, data, agent=None, session="s1", cwd=None, later=10):
        """The reason of the denial, or "" when the call passes. Each call comes `later` seconds after the one before."""
        self.now += later
        ev = {"hook_event_name": "PreToolUse", "session_id": session, "tool_name": tool, "tool_input": data,
              "cwd": cwd or self.repo, "transcript_path": os.path.join(self.dir, "none.jsonl")}
        out = entry_gate.handle({**ev, "agent_id": agent} if agent else ev, self.now)
        return out["hookSpecificOutput"]["permissionDecisionReason"] if out else ""

    def bash(self, command, **who):
        return self.call("Bash", {"command": command}, **who)

    def skill(self, *names, args="", **who):
        for name in names:
            self.assertEqual(self.call("Skill", {"skill": name, "args": args}, **who), "")

    def edit(self, **who):
        self.assertEqual(self.call("Edit", {"file_path": os.path.join(self.repo, "a.py")}, **who), "")


class Publish(Base):
    """E1: the main session hears once, before it publishes, which skills of its lane it did not call."""
    R0 = ("task-intake", "finish-line", "implement", "ship")  # author chain of deliver-task at R0: tools/skill-adherence.py

    def work(self, entry="deliver-task", args=""):
        self.skill(entry, args=args)
        self.edit()

    def test_a_push_without_the_chain_is_held_with_the_list(self):
        for n, command in enumerate(("git push origin HEAD:refs/heads/x", "git -c a.b= push -u origin x 2>&1 | tail -3",
                                     "gh pr create --fill", 'cd "$PWD" && git push')):
            with self.subTest(command):
                self.skill("deliver-task", session=f"p{n}")
                self.edit(session=f"p{n}")
                why = self.bash(command, session=f"p{n}")
                for name in self.R0:
                    self.assertIn(name, why)
                self.assertNotIn("review", why.split(".")[0])  # the seat of another agent: exit_gate.py

    def test_the_risk_of_the_entry_skill_gives_the_chain(self):
        self.work(args="risk R2")
        why = self.bash("git push")
        for name in ("tdd", "impact-map", "spec-bdd", "test-strategy"):
            self.assertIn(name, why)

    def test_it_is_asked_once_for_a_task_and_again_for_the_next(self):
        self.work()
        self.assertTrue(self.bash("git push"))
        self.assertEqual(self.bash("git push"), "")
        self.work()
        self.assertTrue(self.bash("git push", later=5 * HOUR))

    def test_a_clock_that_goes_back_does_not_ask_for_ever(self):
        self.work()
        self.assertTrue(self.bash("git push", later=-HOUR))
        self.assertEqual(self.bash("git push"), "")

    def test_the_parallel_calls_of_one_answer_are_one_question(self):
        self.work()
        self.assertTrue(self.bash("git push"))
        self.assertTrue(self.bash("gh pr create --fill", later=0.5))
        self.assertEqual(self.bash("git push"), "")

    def test_the_call_that_is_repeated_at_once_goes(self):
        self.work()
        self.assertTrue(self.bash("git push"))
        self.assertEqual(self.bash("git push", later=2), "")

    def test_a_whole_chain_publishes_in_silence(self):
        self.work()
        self.skill(*self.R0)
        self.assertEqual(self.bash("git push"), "")

    def test_the_fast_lane_owes_only_ship(self):
        self.work("fast-lane")
        self.assertIn("ship", self.bash("git push"))
        self.skill("fast-lane", "ship", session="s2")
        self.edit(session="s2")
        self.assertEqual(self.bash("git push", session="s2"), "")

    def test_a_skill_of_the_last_4_hours_counts_for_the_next_task(self):
        self.skill(*self.R0)
        self.work()
        self.assertEqual(self.bash("git push", later=HOUR), "")
        self.skill("deliver-task", later=4 * HOUR)
        self.edit()
        self.assertIn("ship", self.bash("git push"))

    def test_a_skill_a_subagent_of_the_task_called_counts(self):
        self.work()
        self.skill(*self.R0, agent="a1")
        self.assertEqual(self.bash("git push"), "")

    def test_a_change_of_a_subagent_is_a_change_of_the_task(self):
        self.skill("deliver-task")
        self.skill("fast-lane", agent="a1")
        self.edit(agent="a1")
        self.assertTrue(self.bash("git push"))

    def test_the_ready_card_is_the_intake(self):
        self.work()
        agent_state.add("s1", "main", "ready", formats=[])
        why = self.bash("git push")
        self.assertIn("ship", why)
        self.assertNotIn("task-intake", why)

    def test_the_card_that_ready_py_passes_is_the_intake_with_the_ready_gate_off(self):
        known = {f: ["the button", "request"] for f in ("reader", "format", "size", "in", "out", "done")}
        card = {"request": "change the button of the page", **known}
        doubt = {**card, "size": {"looked": ["the card"], "changes_result": True, "options": ["one", "two"], "why": "two sources"}}
        script = os.path.join(os.path.dirname(ROOT), "core", "workflow", "task-intake", "scripts", "ready.py")
        for n, (sent, missing) in enumerate(((card, False), (doubt, True), ({"request": "x"}, True))):
            who = {"session": f"c{n}"}
            self.skill("deliver-task", **who)
            self.assertEqual(self.bash(f"python3 {script} check '{json.dumps(sent)}'", **who), "")
            self.edit(**who)
            why = self.bash("git push", **who)
            self.assertIn("ship", why)
            self.assertEqual("task-intake" in why, missing, sent)

    def test_what_is_no_publication_of_a_change_passes(self):
        self.work()
        for command in ("git push --dry-run origin x", "git push -n", "git push origin --delete x", "git push origin :x", "git push --help",
                        "git remote get-url --push origin", "git config --get-regexp 'remote.*push'", "echo 'git push'",
                        "cat <<'E' > /dev/null\ngit push\nE", "git log --grep push", "gh pr edit 3 --title create", "gh pr create --help"):
            with self.subTest(command):
                self.assertEqual(self.bash(command), "")

    def test_a_push_with_no_change_in_the_task_passes(self):
        self.skill("deliver-task")
        self.assertEqual(self.bash("git push"), "")
        self.edit()
        self.skill("deliver-task")  # a new task that only publishes
        self.assertEqual(self.bash("git push"), "")

    def test_a_subagent_is_not_asked_here(self):
        self.skill("deliver-task", agent="a1")
        self.edit(agent="a1")
        self.assertEqual(self.bash("git push", agent="a1"), "")
        self.work()  # nor when the main session has a task of its own
        self.assertEqual(self.bash("git push", agent="a1"), "")

    def test_a_review_round_owes_no_new_chain(self):
        self.work(args="review round on PR 3")
        self.assertEqual(self.bash("git push"), "")

    def test_a_house_entry_skill_is_not_compared_with_the_core_chain(self):
        os.makedirs(os.path.join(self.dir, "profile", "skills", "house-delivery"))
        open(os.path.join(self.dir, "profile", "skills", "house-delivery", "SKILL.md"), "w").close()
        self.configure(steps=self.ON, folders=[{"path": self.repo, "entry": ["house-delivery"]}])
        self.skill("deliver-task")
        self.edit()
        self.skill("house-delivery")
        self.edit()
        self.assertEqual(self.bash("git push"), "")

    def test_an_ignored_folder_is_left_alone(self):
        self.work()
        self.configure(steps=self.ON, folders=[{"path": self.repo, "ignore": True}])
        self.assertEqual(self.bash("git push"), "")


class Text(Base):
    """E2: a message to a person waits for a writing skill of the last 4 hours."""

    def send(self, tool=SLACK, **who):
        return self.call(tool, {"channel": "C1", "message": "hi"}, cwd=self.plain, **who)

    def test_a_message_without_a_writing_skill_is_held(self):
        for n, tool in enumerate((SLACK, "mcp__x__send_message", "mcp__mail__create_draft", "mcp__mail__reply", "mcp__mail__send_email")):
            why = self.send(tool, session=f"t{n}")
            self.assertIn("work-communication", why, tool)

    def test_either_writing_skill_opens_it_for_4_hours(self):
        for name in ("work-communication", "clear-writing", "plugin:work-communication"):
            self.skill(name, session=name)
            self.assertEqual(self.send(session=name), "")
            self.assertEqual(self.send(session=name, later=3 * HOUR), "")
            self.assertTrue(self.send(session=name, later=2 * HOUR))

    def test_two_refusals_and_it_goes_until_the_4_hours_end(self):
        self.assertTrue(self.send())
        self.assertTrue(self.send())
        for _ in range(5):
            self.assertEqual(self.send(later=600), "")
        self.assertTrue(self.send(later=4 * HOUR))

    def test_a_subagent_is_covered_by_the_main_session(self):
        self.skill("work-communication")
        self.assertEqual(self.send(agent="a1"), "")
        self.assertTrue(self.send(agent="a1", session="other"))

    def test_a_house_writing_skill_of_the_configuration_counts(self):
        self.configure(steps={**self.ON, "text_skills": ["house-voice"]})
        self.assertIn("house-voice", self.send())
        self.skill("house-voice")
        self.assertEqual(self.send(), "")

    def test_a_tool_that_reads_or_writes_to_no_person_passes(self):
        for tool in ("mcp__chat__read_channel", "mcp__chat__search_send_message", "mcp__mail__list_drafts", "mcp__mail__get_draft",
                     "mcp__pages__publish_files", "mcp__time__create_time_entry", "SendUserFile", "Read"):
            self.assertEqual(self.send(tool), "", tool)

    def test_a_session_in_an_ignored_folder_is_left_alone(self):
        self.configure(steps=self.ON, folders=[{"path": self.plain, "ignore": True}])
        self.assertEqual(self.send(), "")


class Draft(Base):
    """A message to a person is measured against the limits of the house: size, format and forbidden words."""
    CHAT = {"tools": ["mcp__chat__*"], "max_chars": 40, "max_lines": 2, "no_format": ["list", "dash"], "forbidden": ["synergy", "deep dive"]}

    def setUp(self):
        super().setUp()
        self.limit(self.CHAT)

    def limit(self, *limits, **steps):
        self.configure(steps={"draft": True, "draft_limits": list(limits), **steps})

    def send(self, message, tool=SLACK, **who):
        return self.call(tool, {"channel": "C1", "message": message} if isinstance(message, str) else message, cwd=self.plain, **who)

    def test_each_limit_is_measured_and_named(self):
        for text, words in (("a" * 41, ("41", "40")), ("a\nb\nc", ("3 lines", "2")), ("- one", ("list",)), ("1. one", ("list",)), ("so \u2014 it", ("dash",)),
                            ("Synergy now", ("synergy",)), ("a DEEP  dive", ("deep dive",))):
            with self.subTest(text):
                why = self.send(text, session=text)  # a session of its own: after 4 refusals a session is let go
                for word in words:
                    self.assertIn(word, why)
        why = self.send("- synergy " + "a" * 40, session="all")
        self.assertTrue(all(w in why for w in ("50", "list", "synergy")), why)

    def test_a_draft_inside_the_limits_passes(self):
        for text in ("a" * 40, "a\nb", "a-b, 2-3 days", "synergyx and deepdive", "1.5 hours", "**bold** is not in the limits"):
            self.assertEqual(self.send(text, session=text), "", text)

    def test_every_format_that_can_be_named(self):
        for name, text in (("dash", "a \u2013 b"), ("heading", "# Title"), ("table", "| a | b |"), ("list", "* one"), ("bold", "so **bold**"), ("bold", "so *bold* now"),
                           ("code", "```\nx\n```"), ("emoji", "done \U0001f389")):
            self.limit({"tools": ["*"], "no_format": [name]})
            self.assertIn(name, self.send(text, session=name + text), text)
            self.assertEqual(self.send("plain words, 3 * 4 * 5 = 60", session=name + text), "")

    def test_the_first_line_of_limits_that_names_the_tool_counts(self):
        self.limit({"tools": ["mcp__mail__*"], "max_chars": 100}, self.CHAT, {"tools": ["*"], "max_chars": 5})
        self.assertEqual(self.send("a" * 90, tool="mcp__mail__create_draft"), "")
        self.assertIn("40", self.send("a" * 90))
        self.assertIn("limit is 5", self.send("a" * 90, tool="mcp__other__send_message", session="s2"))

    def test_a_tool_with_no_limits_and_one_that_reads_are_not_measured(self):
        self.assertEqual(self.send("a" * 90, tool="mcp__mail__create_draft"), "")
        self.assertEqual(self.send("a" * 90, tool="mcp__chat__search_send_message"), "")
        self.limit()
        self.assertEqual(self.send("a" * 90), "")
        self.limit(self.CHAT, draft=False, rounds=True)  # limits with the switch off
        self.assertEqual(self.send("a" * 90), "")

    def test_the_same_text_again_goes_and_a_new_one_is_measured(self):
        self.assertTrue(self.send("a" * 41))
        self.assertEqual(self.send("a" * 41), "")
        self.assertTrue(self.send("b" * 41))
        self.assertEqual(self.send("b" * 41, later=2), "")  # an agent repeats a call in 2 seconds: seen in the real CLI

    def test_four_refusals_in_10_minutes_and_it_goes(self):
        for n in range(4):
            self.assertTrue(self.send("a" * (41 + n)))
        self.assertEqual(self.send("a" * 90), "")
        self.assertTrue(self.send("a" * 91, later=700))

    def test_the_text_is_found_in_the_fields_of_a_message(self):
        self.limit({"tools": ["*"], "max_chars": 10})
        for field in ("message", "text", "body", "content", "comment", "htmlBody"):
            self.assertTrue(self.send({"to": "x", field: "a" * 11}, session=field), field)
        for n, data in enumerate(({"channel_id": "C" * 30, "message": "short"}, {"blocks": [1, 2], "n": 3}, {"to": "a@example.test, b@example.test"},
                                  {"attachment": "x" * 90, "thread": "y" * 40}, {"message": None})):
            self.assertEqual(self.send(data, session=f"f{n}"), "", data)

    def test_the_plain_text_of_a_mail_is_measured_and_not_its_html(self):
        self.limit({"tools": ["*"], "max_chars": 20, "no_format": ["list", "bold", "heading", "table"], "forbidden": ["synergy"]})
        html = "<html><body><p>Short &amp; plain</p></body></html>"
        self.assertEqual(self.send({"body": "Short & plain", "htmlBody": html}), "")
        self.assertEqual(self.send({"htmlBody": html}), "")
        for n, empty in enumerate(("", "  \n")):
            self.assertIn("synergy", self.send({"body": empty, "htmlBody": "<p>synergy</p>"}, session=f"e{n}"))
        self.assertIn("synergy", self.send({"htmlBody": "&#" + "9" * 6000 + "; synergy"}, session="huge"))
        for name, inside in (("list", "<ul><li>one</li></ul>"), ("bold", "a <b>b</b> c"), ("bold", "a <strong>b</strong> c"), ("heading", "<h2>One</h2>"),
                             ("table", "<table><tr><td>a</td></tr></table>"), ("characters", "<p>" + "a" * 21 + "</p>")):
            self.assertIn(name, self.send({"htmlBody": inside}, session=inside), inside)

    def test_html_in_a_field_of_plain_text_is_read_without_its_tags(self):
        self.limit({"tools": ["*"], "max_chars": 20, "max_lines": 3, "no_format": ["list", "heading"]})
        style = '<style>p { color: red; margin: 0 0 12px }</style>'
        self.assertEqual(self.send({"body": style + '<p style="color:red">one</p><p>two</p><p>three</p>'}), "")
        self.assertEqual(self.send({"body": "<header>hi</header><p>you</p>"}, session="header"), "")
        self.limit({"tools": ["*"], "no_format": ["list", "heading"]})
        self.assertEqual(self.send({"body": "<p>run</p><pre># x\n- y</pre>"}, session="pre"), "")
        self.assertIn("list", self.send({"body": "<ul><li>one</li></ul>"}, session="list"))
        self.assertEqual(self.send({"message": "a < b and c > d"}, session="signs"), "")
        self.limit({"tools": ["*"], "max_chars": 60, "no_format": ["list", "heading", "table", "bold"], "forbidden": ["synergy"]})
        for text in ("O `<li>` some no celular.", "A tag `<h1>` sumiu.", "The `<table>` and `</table>` tags", "```\n<ul><li>x</li></ul>\n```", "A <li> sumiu da tela",
                     "Ana <a@b.example.test>", "use <b> here"):
            self.assertEqual(self.send(text, session=text), "", text)
        shifted = "\u0130" * 30 + "<style>x</style><p>synergy</p>"  # a letter that grows in lower case
        self.assertIn("synergy", self.send({"body": shifted}, session="shifted"))

    def test_a_text_made_to_be_slow_is_quick(self):
        import time
        self.limit({"tools": ["*"], "max_chars": 5, "no_format": ["dash", "heading", "table", "list", "bold", "code", "emoji"], "forbidden": ["synergy"]})
        for n, sign in enumerate(("<", "<li", "<style>", "<p>", "~~~", "`", "```", "*a", "**", "| ", "# ", "- ", "&lt;", " \t")):
            for field in ("message", "htmlBody"):
                start = time.monotonic()
                self.send({field: sign * (300_000 // len(sign))}, session=f"q{n}{field}")
                self.assertLess(time.monotonic() - start, 1.5, sign)

    def test_every_text_of_the_call_is_measured(self):
        self.limit({"tools": ["*"], "max_chars": 60, "no_format": ["list"], "forbidden": ["synergy"]})
        self.assertIn("list", self.send({"message": "- one", "content": "a" * 50}, session="a"))
        self.assertIn("synergy", self.send({"message": "_synergy_", "content": "a" * 50}, session="b"))
        self.assertIn("61", self.send({"message": "ok", "content": "a" * 61}, session="c"))

    def test_what_is_inside_code_and_a_sign_that_is_no_format_pass(self):
        self.limit({"tools": ["*"], "no_format": ["heading", "list", "table", "bold", "dash", "emoji"]})
        for text in ("Run:\n```\n# install\n- a\n| a | b |\n**x** \u2014\n```\nand tell me", "Apaguei os *.log e os *.tmp.", "2 * 3 * 4", "use `**kwargs` and `*args`", "a - b",
                     "-1 grau", "1.5 h", "f(*a, *b)", "the `# x` line", "**kwargs only", "~~~\n# x\n- y\n~~~", "\u20ac 5 \u2192 6"):
            self.assertEqual(self.send(text, session=text), "", text)
        for name, text in (("bold", "so **a**."), ("bold", "(**a b**)"), ("bold", "*Aviso*: hoje"), ("emoji", "ok \u2b50"), ("emoji", "\U0001f1e7\U0001f1f7 ok"), ("heading", "```\nx\n```\n# Title")):
            self.assertIn(name, self.send(text, session=text), text)

    def test_the_writing_skill_is_asked_first_when_both_are_on(self):
        self.limit(self.CHAT, text=True)
        self.assertIn("work-communication", self.send("a" * 41))
        self.skill("work-communication")
        self.assertIn("40", self.send("a" * 41))

    def test_the_state_keeps_no_text(self):
        self.send("SECRET-WORDS " * 9)
        folder = os.path.join(self.dir, "state", "agents")
        for name in os.listdir(folder):
            with open(os.path.join(folder, name)) as fh:
                self.assertNotIn("SECRET", fh.read())

    def test_broken_limits_let_the_message_go_and_say_so(self):
        for limits in ("x", [1], [{"max_chars": 5}], [{"tools": ["*"], "max_chars": "5"}], [{"tools": ["*"], "no_format": ["colour"]}], [{"tools": ["*"], "forbidden": "x"}],
                       [{"tools": ["*"], "max_chars": True}], [{"tools": ["*"], "max_char": 5}], [{"tools": ["*"], "max_chars": -1}],
                       [{"tools": ["*"], "forbidden": [""]}], [{"tools": ["*"], "forbidden": [" "]}]):
            self.configure(steps={"draft": True, "draft_limits": limits})
            ev = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": SLACK, "tool_input": {"message": "a" * 90}, "cwd": self.plain}
            r = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(ev), capture_output=True, text=True, env=self.env)
            self.assertIn("not checked", r.stdout, limits)
            self.assertNotIn("deny", r.stdout)


class Rounds(Base):
    """E3: a review of a new head, on a pull request with 3 reviewed heads, waits for its written reason."""

    def verdict(self, head, pr=7, agent="r1", command=None, **who):
        body = f"MUDANÇAS NECESSÁRIAS\nHead: {head}\n"
        command = command or f"cat > r.md <<'E'\n{body}E\ngh pr review {pr} --repo acme/app --comment --body-file r.md"
        self.assertEqual(self.bash(command, agent=agent, session="reviews", **who), "")

    def reviewed(self, *heads, **k):
        for head in heads:
            self.verdict(head, **k)

    def ask(self, text, tool="SendMessage", **who):
        data = {"to": "r1", "message": text} if tool == "SendMessage" else {"description": "x", "prompt": text}
        return self.call(tool, data, **who)

    def test_the_fourth_head_is_held_and_a_reason_opens_it(self):
        self.reviewed(*HEADS[:3])
        text = f"Quarta rodada do PR 7, só no delta: git diff {HEADS[2]}..{HEADS[3]}. Publique a review."
        for tool in ("SendMessage", "Agent"):
            self.assertIn("Round reason:", self.ask(text, tool, session=tool))
        self.assertEqual(self.ask(text + "\nRound reason: regression, the fix of round 3 broke the empty list"), "")

    def test_a_reason_with_no_words_does_not_open_it(self):
        self.reviewed(*HEADS[:3])
        self.assertTrue(self.ask(f"Review PR 7, head {HEADS[3]}\nRound reason:"))
        self.assertTrue(self.ask(f"Review PR 7, head {HEADS[3]}\nRound reason: ok"))

    def test_two_refusals_and_it_goes(self):
        self.reviewed(*HEADS[:3])
        text = f"Review PR 7, head {HEADS[3]}"
        self.assertTrue(self.ask(text))
        self.assertTrue(self.ask(text))
        self.assertEqual(self.ask(text), "")

    def test_the_first_three_heads_need_no_reason(self):
        # review, second round and the confirmation of who asked for the fix: core/workflow/review/SKILL.md Step 3
        for n in range(3):
            self.assertEqual(self.ask(f"Review PR 7, head {HEADS[n]}"), "", n)
            self.verdict(HEADS[n])

    def test_the_seats_of_one_head_are_one_round(self):
        for agent in ("r1", "r2", "r3"):
            self.verdict(HEADS[0], agent=agent)
        self.assertEqual(self.ask(f"Review PR 7, head {HEADS[1]}"), "")

    def test_the_ways_a_verdict_is_posted(self):
        file = os.path.join(self.repo, "body.md")
        with open(file, "w") as fh:
            fh.write(f"APROVADO\nHead: {HEADS[0]}\n")
        self.verdict(HEADS[0], command="gh pr review 7 --comment -F body.md")  # the repository of the folder
        self.verdict(HEADS[1], command=f"gh api repos/acme/app/pulls/7/reviews -f event=COMMENT -f body='APROVADO\nHead: {HEADS[1]}'")
        self.verdict(HEADS[2], command=f"N=7; gh pr review $N -R acme/app --approve --body 'Head: `{HEADS[2]}`'")
        self.assertTrue(self.ask(f"Review PR 7, head {HEADS[3]}"))

    def test_what_posts_no_verdict_does_not_count(self):
        self.reviewed(*HEADS[:2])
        for command in (f"gh api repos/acme/app/pulls/7/reviews # Head: {HEADS[4]}", f"gh pr view 7 # Head: {HEADS[4]}", f"gh pr review 7 # Head: {HEADS[4]}",
                        f"echo 'gh pr review 7 --comment --body Head: {HEADS[4]}'", "gh pr review 7 --comment --body done"):
            with self.subTest(command):
                self.verdict("", command=command)
                self.assertEqual(self.ask(f"Review PR 7, head {HEADS[3]}"), "")

    def test_each_round_past_the_limit_is_asked(self):
        self.reviewed(*HEADS[:3])
        for _ in range(2):
            self.assertTrue(self.ask(f"Review PR 7, head {HEADS[3]}"))
        self.assertEqual(self.ask(f"Review PR 7, head {HEADS[3]}"), "")
        self.verdict(HEADS[3])
        self.assertIn("4 reviewed heads", self.ask(f"Review PR 7, head {HEADS[4]}"))

    def test_a_message_that_asks_for_no_new_round_passes(self):
        self.reviewed(*HEADS[:3])
        self.reviewed(*HEADS[:3], pr=8)
        for text in (f"Second seat of PR 7: review head {HEADS[2]}",  # a head already reviewed
                     f"PR 7 was merged in {HEADS[4]}, PR 8 is next: review head {HEADS[3]}",  # two pull requests
                     f"PR 7: the fix is in, head {HEADS[3]}",  # no review asked
                     f"O veredito do PR 7 saiu. O head novo é {HEADS[3]}. Atualize o card.",
                     "Review PR 7 again when you can",  # no head
                     f"Review the head {HEADS[3]}",  # no pull request
                     f"Review PR 9, head {HEADS[3]}"):  # another one
            with self.subTest(text):
                self.assertEqual(self.ask(text), "")

    def test_only_the_head_that_is_asked_for_counts_as_a_head(self):
        # skill review Step 1 hands the merge-base to the reviewer: it is in the message, and it is no head
        self.reviewed(*HEADS[:3])
        base = "9" * 40
        for text in (f"Second seat of PR 7, review. base {base} head {HEADS[2]}", f"Review PR 7: git diff {base}..{HEADS[2]}",
                     f"PR 7 passed review and was merged as {base}. Update the card.", f"Fix the review comments of PR 7. Rebase on {base}.",
                     f"Last verdict of PR 7: head `{HEADS[2]}`. Your last head was {HEADS[0]}, base {base}."):
            with self.subTest(text):
                self.assertEqual(self.ask(text), "")
        for n, text in enumerate((f"Review PR 7, base {base} head {HEADS[3]}", f"Review PR 7: git diff {HEADS[2]}..{HEADS[3]}", f"Rodada do PR 7. Head esperado: {HEADS[3]}",
                                  f"Review PR 7. The new head is `{HEADS[3]}`", f"Revisão do PR 7: head {HEADS[3]}", f"Seja o revisor do PR 7, head {HEADS[3]}")):
            with self.subTest(text):
                self.assertTrue(self.ask(text, session=f"n{n}"))

    def test_a_body_file_the_same_line_writes_is_read_from_the_line(self):
        # the hook runs before the command: on disk there is still the text of another review
        with open(os.path.join(self.repo, "r.md"), "w") as fh:
            fh.write(f"APROVADO\nHead: {HEADS[5]}\n")
        for agent in ("r1", "r2", "r3"):
            self.verdict(HEADS[0], agent=agent)
        self.verdict(HEADS[1], command=f"printf 'APROVADO\\nHead: {HEADS[1]}\\n' > r.md; gh pr review 7 --comment -F r.md")
        self.assertEqual(self.ask(f"Review PR 7, head {HEADS[2]}"), "")
        self.assertEqual(self.ask(f"Review PR 7, head {HEADS[3]}"), "")
        self.verdict(HEADS[2])
        self.assertIn("3 reviewed heads", self.ask(f"Review PR 7, head {HEADS[3]}"))
        self.assertEqual(self.ask(f"Second seat of PR 7: review head {HEADS[1]}"), "")

    def test_two_verdicts_of_one_line_keep_each_its_own_head(self):
        self.verdict(HEADS[0])
        two = "".join(f"cat > r{n}.md <<'E'\nHead: {HEADS[n]}\nE\n" for n in (1, 2))
        self.verdict("", command=two + "gh pr review 7 --comment -F r1.md; gh pr review 7 --comment -F r2.md")
        self.assertTrue(self.ask(f"Review PR 7, head {HEADS[3]}"))

    def test_the_repository_named_in_the_message_wins_over_the_folder(self):
        self.reviewed(*HEADS[:3])
        self.assertEqual(self.ask(f"Review PR 7 head {HEADS[3]} with gh pr review 7 --repo acme/lib"), "")
        self.assertIn("Pull request 7", self.ask(f"Review PR 7 head {HEADS[3]} with gh pr review 7 --repo acme/app", cwd=self.clone("lib", "acme/lib")))

    def test_a_verdict_posted_by_the_address_of_the_pull_request_counts(self):
        for head in HEADS[:3]:
            self.verdict(head, command=f"gh pr review https://github.com/acme/app/pull/7 --comment --body 'Head: {head}'", cwd=self.plain)
        self.assertTrue(self.ask(f"Review PR 7, head {HEADS[3]}"))

    def test_two_repositories_in_one_message_are_no_answer(self):
        self.reviewed(*HEADS[:3])
        for _ in range(8):  # a set has no order: the choice must not depend on it
            text = f"Review https://github.com/acme/app/pull/7 as in https://github.com/{os.urandom(4).hex()}/x/pull/7 head {HEADS[3]}"
            self.assertEqual(self.ask(text), "")

    def test_a_verdict_from_an_ignored_folder_is_not_recorded(self):
        self.configure(steps=self.ON, folders=[{"path": self.repo, "ignore": True}])
        self.reviewed(*HEADS[:3])
        self.assertFalse([f for f in os.listdir(os.path.join(self.dir, "state", "agents")) if f.startswith("rounds")]
                         if os.path.isdir(os.path.join(self.dir, "state")) else [])

    def test_a_long_text_or_a_strange_config_does_not_hold_the_agent(self):
        self.reviewed(*HEADS[:3])
        os.remove(os.path.join(self.repo, ".git", "config"))
        os.mkfifo(os.path.join(self.repo, ".git", "config"))
        odd = self.clone("odd", "acme/odd")
        with open(os.path.join(odd, ".git", "config"), "w") as fh:
            fh.write('[remote "origin"]\n' + "\n" * 60_000)
        os.mkfifo(os.path.join(self.plain, "config"))  # outside a repository there is no config to read
        text = f"Review PR 7, head {HEADS[3]}" + "\n" * 60_000 + " " * 60_000 + "head " * 20_000
        for n, cwd in enumerate((self.repo, odd, self.plain)):
            ev = {"hook_event_name": "PreToolUse", "session_id": "reviews", "tool_name": "SendMessage", "tool_input": {"message": text}, "cwd": cwd}
            r = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(ev), capture_output=True, text=True, env=self.env, cwd=cwd, timeout=3)
            self.assertNotIn("not checked", r.stdout, n)

    def test_the_same_number_in_another_repository_is_another_one(self):
        self.reviewed(*HEADS[:3])
        lib = self.clone("lib", "acme/lib")
        self.assertEqual(self.ask(f"Review PR 7, head {HEADS[3]}", cwd=lib), "")
        self.assertTrue(self.ask(f"Review https://github.com/acme/app/pull/7 head {HEADS[3]}", cwd=lib))
        self.assertEqual(self.ask(f"Review PR 7, head {HEADS[3]}", cwd=self.plain), "")

    def test_a_conductor_outside_a_repository_is_understood_by_what_its_agents_reviewed(self):
        self.reviewed(*HEADS[:3])
        text = f"Review PR 7, head {HEADS[3]}"
        self.assertTrue(self.ask(text, cwd=self.plain, session="reviews"))
        self.assertEqual(self.ask(text, cwd=self.plain, session="stranger"), "")
        for head in HEADS[:3]:
            self.verdict(head, command=f"gh pr review 7 -R acme/lib --comment --body 'Head: {head}'")
        self.assertEqual(self.ask(f"Review PR 7, head {HEADS[5]}", cwd=self.plain, session="reviews"), "")  # which of the two?

    def test_a_verdict_from_a_throwaway_clone_counts(self):
        # a reviewer works in a clone in a temp folder, often made from the clone of this machine: its origin is a path
        for n, url in enumerate((self.repo, "file://" + self.repo, "git@github.com:acme/app.git")):
            clone = os.path.join(self.dir, "temp", f"c{n}")
            os.makedirs(os.path.join(clone, ".git"))
            with open(os.path.join(clone, ".git", "config"), "w") as fh:
                fh.write(f'[remote "up"]\n\turl = https://github.com/other/x\n[remote "origin"]\n\tfetch = x\n\turl = {url}\n[branch "main"]\n')
            self.verdict(HEADS[n], command=f"gh pr review 7 --comment --body 'Head: {HEADS[n]}'", cwd=clone)
        self.assertTrue(self.ask(f"Review PR 7, head {HEADS[3]}"))

    def test_a_worktree_has_the_origin_of_its_repository(self):
        tree = os.path.join(self.dir, "tree")
        os.makedirs(os.path.join(self.repo, ".git", "worktrees", "t"))
        os.makedirs(tree)
        with open(os.path.join(tree, ".git"), "w") as fh:
            fh.write(f"gitdir: {self.repo}/.git/worktrees/t\n")
        self.reviewed(*HEADS[:3])
        self.assertTrue(self.ask(f"Review PR 7, head {HEADS[3]}", cwd=tree))

    def test_the_state_keeps_no_name(self):
        self.reviewed(*HEADS[:3])
        folder = os.path.join(self.dir, "state", "agents")
        for name in os.listdir(folder):
            with open(os.path.join(folder, name)) as fh:
                self.assertNotIn("acme", name + fh.read())


class Switches(Base):
    def test_each_step_has_its_own_switch_and_all_are_off_by_default(self):
        with open(os.path.join(ROOT, "skill-gate.example.json")) as fh:
            self.assertEqual({k: v for k, v in json.load(fh)["steps"].items() if isinstance(v, bool)},
                             {"publish": False, "text": False, "rounds": False, "promise": False, "draft": False})
        for n, on in enumerate((None, "publish", "text", "rounds")):
            os.environ["SKILLS_STATE_DIR"] = os.path.join(self.dir, f"state{n}")
            self.configure(steps=self.ON)
            for head in HEADS[:3]:
                self.bash(f"gh pr review 7 --comment --body 'Head: {head}'", agent="r1")
            self.configure(**({"steps": {on: True}} if on else {}))
            self.skill("deliver-task")
            self.edit()
            held = {"publish": self.bash("git push"), "text": self.call(SLACK, {"message": "x"}),
                    "rounds": self.call("SendMessage", {"message": f"Review PR 7, head {HEADS[3]}"})}
            self.assertEqual([k for k, v in held.items() if v], [on] if on else [])

    def test_a_broken_configuration_or_event_lets_the_call_go_and_says_so(self):
        for config in ('{"steps": {"text": "yes"}}', '{"steps": {"text": true, "text_tools": "x"}}', '{"steps": []}', "{"):
            with open(self.config, "w") as fh:
                fh.write(config)
            ev = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": SLACK, "tool_input": {}, "cwd": self.plain}
            r = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(ev), capture_output=True, text=True, env=self.env)
            self.assertEqual(r.returncode, 0)
            self.assertIn("not checked", r.stdout, config)
            self.assertNotIn("deny", r.stdout)

    def test_the_hook_denies_in_the_format_of_the_cli(self):
        ev = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": SLACK, "tool_input": {"message": "x"}, "cwd": self.plain}
        r = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(ev), capture_output=True, text=True, env=self.env)
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
