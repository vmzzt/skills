"""Tests of harness/entry_gate.py: the registry of skills per agent, the gate of the first edit and the ready card.

Sources: the owner's conductor (21/12, redesign after review 1 of PR 111) and
https://code.claude.com/docs/en/hooks.md (PreToolUse input: session_id, agent_id inside a subagent,
tool_name, tool_input; deny by hookSpecificOutput.permissionDecision; UserPromptExpansion for a typed
/skill, which never reaches PreToolUse).

Run: python3 -I harness/tests/test_entry_gate.py
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, "entry_gate.py")
sys.path.insert(0, ROOT)
import agent_state  # noqa: E402
import entry_gate  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="entry-gate-"))
        self.repo = os.path.join(self.dir, "work", "app")
        self.other = os.path.join(self.dir, "work", "house")
        self.plain = os.path.join(self.dir, "notes")
        for repo in (self.repo, self.other):
            os.makedirs(os.path.join(repo, ".git"))
        os.makedirs(self.plain)
        self.config = os.path.join(self.dir, "gate.json")
        self.temp = os.path.join(self.dir, "temp")
        self.env = {"PATH": os.environ.get("PATH", ""), "SKILLS_STATE_DIR": os.path.join(self.dir, "state"),
                    "SKILLS_GATE_CONFIG": self.config, "CLAUDE_CONFIG_DIR": os.path.join(self.dir, "profile"),
                    "SKILLS_GATE_TEMP": self.temp}
        self.addCleanup(os.environ.update, dict(os.environ))
        os.environ.update(self.env)

    # --- events -------------------------------------------------------------------------------
    def event(self, tool, data, agent="a1", session="s1", cwd=None):
        ev = {"hook_event_name": "PreToolUse", "session_id": session, "tool_name": tool, "tool_input": data,
              "cwd": cwd or self.repo}
        return {**ev, "agent_id": agent, "agent_type": "general-purpose"} if agent else ev

    def denied(self, ev, now=None):
        """The reason of the denial, or "" when the call passes."""
        out = entry_gate.handle(ev, now) if now is not None else entry_gate.handle(ev)
        if not out:
            return ""
        spec = out["hookSpecificOutput"]
        self.assertEqual((spec["hookEventName"], spec["permissionDecision"]), ("PreToolUse", "deny"))
        return spec["permissionDecisionReason"]

    def edit(self, path=None, tool="Write", now=None, **who):
        key = "notebook_path" if tool == "NotebookEdit" else "file_path"
        return self.denied(self.event(tool, {key: path or os.path.join(self.repo, "src", "a.py")}, **who), now)

    def bash(self, command, cwd=None, **who):
        return self.denied(self.event("Bash", {"command": command}, cwd=cwd, **who))

    def skill(self, name, args="", **who):
        self.assertEqual(self.denied(self.event("Skill", {"skill": name, "args": args}, **who)), "")

    def kinds(self, agent="a1", session="s1"):
        return [r["kind"] for r in agent_state.read(session, agent)]

    def run_hook(self, raw, **env):
        return subprocess.run([sys.executable, "-I", HOOK], input=raw, capture_output=True, text=True,
                              env={**self.env, **env})


class Gate(Base):
    # --- the gate -----------------------------------------------------------------------------
    def test_first_edit_without_an_entry_skill_is_denied(self):
        for n, tool in enumerate(("Write", "Edit", "NotebookEdit")):
            why = self.edit(tool=tool, agent="t%d" % n)
            for name in ("deliver-task", "fast-lane", "ship-wave"):
                self.assertIn(name, why)
            self.assertLess(len(why), 400)
        self.assertIn("deliver-task", self.edit(agent=None))  # the main session too

    def test_each_entry_skill_opens_the_gate(self):
        for name in ("deliver-task", "fast-lane", "ship-wave", "some-plugin:deliver-task"):
            who = {"agent": name.replace(":", "-")}
            self.skill(name, **who)
            self.assertEqual(self.edit(**who), "", name)

    def test_the_registry_is_per_agent(self):
        self.skill("deliver-task", agent=None)
        self.assertEqual(self.edit(agent=None), "")
        self.assertNotEqual(self.edit(agent="a2"), "")
        self.assertNotEqual(self.edit(agent=None, session="s2"), "")

    def test_a_reviewer_or_a_study_gets_no_pass(self):
        for name in ("review", "secure-review", "post-wave-audit", "study"):
            self.skill(name, agent=name)
            self.assertNotEqual(self.edit(agent=name), "", name)

    def test_a_typed_slash_skill_is_recorded(self):
        entry_gate.handle({"hook_event_name": "UserPromptExpansion", "session_id": "s1", "cwd": self.repo,
                           "expansion_type": "slash_command", "command_name": "deliver-task", "command_args": "x"})
        self.assertEqual(self.edit(agent=None), "")

    def test_released_after_two_denied_rounds(self):
        self.assertNotEqual(self.edit(now=100), "")
        self.assertNotEqual(self.edit(now=100.4), "")   # a parallel call of the same round
        self.assertNotEqual(self.edit(now=100.8), "")
        self.assertNotEqual(self.edit(now=120), "")     # second round
        self.assertEqual(self.edit(now=140), "")
        self.assertEqual(self.kinds().count("gave_up"), 1)
        self.assertEqual(self.edit(now=160), "")
        self.assertEqual(self.kinds().count("gave_up"), 1)

    def test_a_clock_that_goes_back_still_releases(self):
        # review 2, finding 6: `now` below the last denial is a new round, not the same one for an hour
        self.assertNotEqual(self.edit(now=5000), "")
        self.assertNotEqual(self.edit(now=1400), "")
        self.assertEqual(self.edit(now=1500), "")

    # --- what is not a change in a repository ---------------------------------------------------
    def test_a_file_outside_a_repository_passes(self):
        self.assertEqual(self.edit(os.path.join(self.plain, "x.md")), "")
        self.assertEqual(self.edit(os.path.join(self.plain, "new", "deep", "x.md")), "")
        self.assertEqual(self.kinds(), [])

    def test_a_worktree_and_a_new_folder_are_in_the_repository(self):
        tree = os.path.join(self.dir, "tree")
        os.makedirs(tree)
        with open(os.path.join(tree, ".git"), "w") as f:
            f.write("gitdir: %s/.git/worktrees/tree\n" % self.repo)
        self.assertNotEqual(self.edit(os.path.join(tree, "new", "x.py")), "")

    def test_a_throwaway_clone_passes_and_a_worktree_in_temp_does_not(self):
        # replay of real transcripts: 4 reviewers commit in a clone under the temp folder to test a merge
        clone, tree = os.path.join(self.temp, "clone"), os.path.join(self.temp, "tree")
        os.makedirs(os.path.join(clone, ".git"))
        os.makedirs(tree)
        with open(os.path.join(tree, ".git"), "w") as f:
            f.write("gitdir: %s/.git/worktrees/tree\n" % self.repo)
        self.assertEqual(self.edit(os.path.join(clone, "x.py")), "")
        self.assertEqual(self.bash("cd %s && git commit -m x" % clone), "")
        self.assertEqual(self.kinds(), [])
        self.assertNotEqual(self.edit(os.path.join(tree, "x.py")), "")

    def test_the_default_temp_folders(self):
        del os.environ["SKILLS_GATE_TEMP"]
        os.environ["CLAUDE_CODE_TMPDIR"] = "/srv/agent-temp"
        self.assertTrue({"/tmp", "/srv/agent-temp"} <= set(entry_gate.temp_folders()))

    # --- git commit -----------------------------------------------------------------------------
    def test_git_commit_is_denied_where_it_runs(self):
        cases = ["git commit -m x", "git add -A && git commit -qm x", "git -c user.name=a commit -m x",
                 "git -C %s commit -m x" % self.repo, "cd %s && git commit -m x" % self.repo,
                 "bash -c 'git commit -m x'", "git commit -F - <<'EOF'\nbody\nEOF",
                 "D=%s; cd $D; git --no-pager commit" % self.repo,
                 # the other verbs that make a commit (review 2, finding 7)
                 "git merge topic", "git cherry-pick abc", "git revert abc", "git rebase main", "git am x.patch",
                 "git --work-tree . commit -m x", "git commit -n -m x", "git merge -n topic"]
        for n, cmd in enumerate(cases):
            cwd = self.plain if self.repo in cmd else self.repo
            self.assertNotEqual(self.bash(cmd, cwd=cwd, agent="c%d" % n), "", cmd)

    def test_text_about_a_commit_passes(self):
        # the three texts of the review, and more forms of the same class
        cases = ["echo 'do not push, no git commit here'", "git merge --no-commit topic",
                 "echo \"git patch-id at the verdict commit\"", "cat .git/hooks/pre-commit",
                 "git rev-parse 'HEAD^{commit}'", "git log --grep commit", "git show commit",
                 "cat > n.md <<'EOF'\ngit commit -m x\nEOF", "git commit --help", "git commit --dry-run",
                 "gh pr comment 1 --body 'then; git commit'", "git status # git commit",
                 # these end or prepare a merge without a commit, or only move the branch forward
                 "git merge --abort", "git rebase --abort", "git merge --ff-only origin/main", "git cherry-pick -n abc",
                 "git merge-base a b", "git pull",
                 # a real reviewer built a merge to test with it: no branch moves
                 "git commit-tree abc -p HEAD -m x"]
        for cmd in cases:
            self.assertEqual(self.bash(cmd), "", cmd)
        self.assertEqual(self.kinds(), [])

    def test_a_commit_elsewhere_or_in_an_unknown_folder_passes(self):
        self.assertNotEqual(self.bash("git -C app commit -m x", cwd=os.path.dirname(self.repo), agent="rel"), "")
        for cmd in ("cd %s && git commit -m x" % self.plain, "git -C notes commit -m x", "cd \"$(mktemp -d)\" && git init && git commit -m x",
                    "git -C /nonexistent/x commit -m x"):
            self.assertEqual(self.bash(cmd), "", cmd)

    # --- local configuration ----------------------------------------------------------------------
    def house_skill(self, name="house-delivery", root=None):
        folder = os.path.join(root or os.path.join(self.dir, "profile"), "skills", name)
        os.makedirs(folder)
        open(os.path.join(folder, "SKILL.md"), "w").close()

    def rules(self, *folders):
        with open(self.config, "w") as f:
            json.dump({"folders": folders}, f)

    def test_a_house_skill_that_is_not_installed_opens_nothing(self):
        self.rules({"path": self.other, "entry": ["house-delivery"]})
        self.skill("house-delivery")
        why = self.edit(os.path.join(self.other, "x.py"))
        self.assertIn("deliver-task", why)
        self.assertNotIn("house-delivery", why)
        self.house_skill(root=os.path.join(self.other, ".claude"))  # a skill of the project counts too
        self.assertEqual(self.edit(os.path.join(self.other, "x.py")), "")

    def test_an_ignored_folder_never_ends_the_check_of_the_line(self):
        self.rules({"path": self.other, "ignore": True})
        both = "cd %s && git commit -m x; cd %s && git commit -m x"
        self.assertNotEqual(self.bash(both % (self.other, self.repo)), "")

    def test_any_rule_that_ignores_wins(self):
        self.rules({"path": self.other, "ignore": True}, {"path": os.path.dirname(self.other), "entry": ["x"]})
        self.assertEqual(self.edit(os.path.join(self.other, "x.py")), "")

    def test_a_worktree_follows_the_rules_of_its_repository(self):
        # the canary install ignores the folders of two nodes; their worktrees live anywhere
        self.rules({"path": self.other, "ignore": True})
        tree = os.path.join(self.dir, "tree")
        os.makedirs(tree)
        with open(os.path.join(tree, ".git"), "w") as f:
            f.write("gitdir: %s/.git/worktrees/tree\n" % self.other)
        self.assertEqual(self.edit(os.path.join(tree, "x.py")), "")
        self.assertEqual(self.kinds(), [])

    def test_house_names_count_only_in_their_folder(self):
        self.house_skill()
        with open(self.config, "w") as f:
            json.dump({"folders": [{"path": self.other, "entry": ["house-delivery"]},
                                   {"path": self.repo + "/docs", "ignore": True}]}, f)
        self.skill("house-delivery")
        self.assertEqual(self.edit(os.path.join(self.other, "x.py")), "")
        self.assertNotEqual(self.edit(), "")
        self.assertIn("house-delivery", self.edit(os.path.join(self.other, "x.py"), agent="a9"))
        self.assertEqual(self.edit(os.path.join(self.repo, "docs", "x.md"), agent="a8"), "")
        self.assertNotEqual(self.edit(os.path.join(self.repo, "docs-src", "x.md"), agent="a8"), "")

    def test_the_example_configuration_is_valid_and_synthetic(self):
        with open(os.path.join(ROOT, "skill-gate.example.json")) as f:
            data = json.load(f)
        self.assertTrue(all(d["path"].startswith("/srv/example/") for d in data["folders"]))
        self.assertTrue(any(d.get("entry") for d in data["folders"]) and any(d.get("ignore") for d in data["folders"]))

    # --- what the exit gate needs -------------------------------------------------------------------
    def test_an_allowed_change_is_recorded_once(self):
        self.skill("deliver-task", args="slow lane, risk R2")
        self.edit(); self.edit(); self.bash("git commit -m x"); self.bash("git commit -m y")
        self.assertEqual(self.kinds(), ["skill", "edit", "commit"])
        self.assertEqual(agent_state.read("s1", "a1")[0]["risk"], "R2")

    def test_only_fixed_words_reach_the_registry(self):
        self.skill("deliver-task", args="client ACME, token abc123, risk R3")
        self.skill("free text with SECRET")
        self.edit()
        with open(agent_state.path("s1", "a1")) as f:
            text = f.read()
        for leak in ("ACME", "abc123", "SECRET", self.repo):
            self.assertNotIn(leak, text)
        self.assertEqual(os.stat(agent_state.path("s1", "a1")).st_mode & 0o777, 0o600)

    # --- never in the way ----------------------------------------------------------------------------
    def test_the_command_denies_and_can_be_switched_off(self):
        ev = json.dumps(self.event("Write", {"file_path": os.path.join(self.repo, "a.py")}))
        r = self.run_hook(ev)
        self.assertEqual((r.returncode, json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"]), (0, "deny"))
        self.assertEqual(self.run_hook(ev, SKILLS_GATE="off").stdout, "")

    def test_a_broken_event_or_state_lets_the_call_pass(self):
        good = self.event("Write", {"file_path": os.path.join(self.repo, "a.py")})
        blocker = os.path.join(self.dir, "file")
        open(blocker, "w").close()
        for raw, env in (("not json", {}), ("[]", {}), ("", {}), (json.dumps({**good, "tool_input": 3}), {}),
                         (json.dumps({**good, "session_id": None}), {}), (json.dumps(good), {"SKILLS_STATE_DIR": blocker})):
            r = self.run_hook(raw, **env)
            self.assertPassesWithAWarning(r)
            self.assertNotIn("Traceback", r.stderr)
        with open(self.config, "w") as f:
            f.write("{broken")
        r = self.run_hook(json.dumps(good))
        self.assertPassesWithAWarning(r)
        self.assertIn("gate.json", r.stderr)

    def assertPassesWithAWarning(self, r):
        # review 2, finding 2: stderr of an exit 0 is shown to nobody, systemMessage is
        self.assertEqual(r.returncode, 0)
        out = json.loads(r.stdout)
        self.assertEqual(list(out), ["systemMessage"])
        self.assertIn("entry_gate.py: not checked", out["systemMessage"])

    def test_a_corrupt_line_is_skipped(self):
        for n, junk in enumerate(('{"kind": "ski', "null", "[1]", '{"kind": "skill"}', '{"kind": "denied"}', "\x00\x00")):
            who = {"agent": "j%d" % n}
            agent_state.add("s1", who["agent"], "denied", at=1)
            with open(agent_state.path("s1", who["agent"]), "a") as f:
                f.write(junk + "\n")
            self.assertNotEqual(self.edit(now=1.5, **who), "", junk)   # still gated
            self.skill("deliver-task", **who)
            self.assertEqual(self.edit(now=1.5, **who), "", junk)      # and a valid record still opens it

    def test_state_older_than_a_week_is_deleted(self):
        self.skill("deliver-task", agent="old")
        self.skill("deliver-task", agent="recent")
        folder = os.path.dirname(agent_state.path("s1", "old"))
        other = os.path.join(folder, "notes.txt")
        open(other, "w").close()
        now = time.time()
        for file, days in ((agent_state.path("s1", "old"), 8), (agent_state.path("s1", "recent"), 6), (other, 30)):
            os.utime(file, (now - days * 86400,) * 2)
        self.skill("deliver-task", agent="new")
        self.assertEqual(sorted(os.listdir(folder)), ["notes.txt", "s1.new.jsonl", "s1.recent.jsonl"])

    def test_ids_never_leave_the_state_folder(self):
        p = agent_state.path("../../x", "a/../../b")
        self.assertEqual(os.path.dirname(p), os.path.join(self.env["SKILLS_STATE_DIR"], "agents"))


CARD = {"reader": ["who uses screen Z", "request"], "format": ["label of button X", "request"], "size": ["one text", "request"],
        "in": ["X becomes Y", "request"], "out": ["everything else", "house"], "done": ["screen Z shows Y", "request"]}
QUESTION = {**CARD, "request": "the report for the team", "format": {"looked": ["the request"], "changes_result": True,
                               "options": ["three lines of text", "a .docx", "a .pdf"]}}
READY = os.path.join(os.path.dirname(ROOT), "core", "workflow", "task-intake", "scripts", "ready.py")
# one real tool name for each pattern of the example configuration
DELIVERS = {"SendUserFile": "SendUserFile", "Artifact": "Artifact", "mcp__*__create_draft": "mcp__mail__create_draft",
            "mcp__*__update_draft": "mcp__mail__update_draft", "mcp__*send_message*": "mcp__chat__chat_send_message_draft",
            "mcp__*schedule_message*": "mcp__chat__chat_schedule_message", "mcp__*__reply": "mcp__mail__reply",
            "mcp__*__forward": "mcp__mail__forward", "mcp__*__publish_*": "mcp__pages__publish_files",
            "mcp__*complete_file_upload*": "mcp__chat__chat_complete_file_upload"}


class ReadyCard(Base):
    """In doubt you do not do it, you ask (request of the owner, 22/12): after the entry skill, the first edit, the first
    commit, the first dispatch, and what goes to a person, need a card that ready.py passes."""

    def setUp(self):
        super().setUp()
        with open(os.path.join(ROOT, "skill-gate.example.json")) as f:
            self.example = json.load(f)["ready"]
        self.turn(on=True)
        self.agents = 0

    def turn(self, folders=(), **ready):
        with open(self.config, "w") as f:
            json.dump({"folders": list(folders), "ready": {**self.example, **ready}}, f)

    def new_agent(self, *skills):
        """An agent id nobody used, after its entry skill."""
        self.agents += 1
        for name in skills or ("deliver-task",):
            self.skill(name, agent="n%d" % self.agents)
        return {"agent": "n%d" % self.agents}

    def tool(self, name, data=None, **who):
        now = who.pop("now", None)
        return self.denied(self.event(name, data or {}, **who), now)

    def card(self, card, **who):
        return self.bash("%s check '%s'" % (READY, json.dumps(card)), **who)

    # --- what needs a card --------------------------------------------------------------------------
    def test_it_is_off_until_the_key_turns_it_on(self):
        self.assertIs(self.example["on"], False)
        for config in ({"folders": []}, {"folders": [], "ready": self.example}, {"folders": [], "ready": {}}, None):
            with open(self.config, "w") as f:
                json.dump(config, f)
            if config is None:
                os.unlink(self.config)
            who = self.new_agent()
            self.assertEqual(self.edit(**who) + self.bash("git commit -m x", **who), "")
            self.assertEqual(self.tool("Agent", {"prompt": "x"}, **who) + self.tool("SendUserFile", **who), "")
            self.assertEqual(self.edit(os.path.join(self.plain, "r.docx"), **who), "")

    def test_after_the_entry_skill_the_first_edit_commit_and_dispatch_need_a_card(self):
        for do in (self.edit, lambda **w: self.bash("git commit -m x", **w), lambda **w: self.tool("Agent", {"prompt": "x"}, **w),
                   lambda **w: self.tool("Task", {"prompt": "x"}, **w), lambda **w: self.tool("Workflow", {}, **w)):
            who = self.new_agent()
            why = do(**who)
            for word in ("ready.py", "format", "one question"):
                self.assertIn(word, why)
            self.assertLess(len(why), 600)
            self.assertEqual(self.card(CARD, **who), "")
            self.assertEqual(do(**who), "")

    def test_the_entry_skill_comes_first(self):
        self.assertIn("deliver-task", self.edit(agent="x1"))
        self.card(CARD, agent="x1")
        self.assertIn("deliver-task", self.edit(agent="x1", now=time.time() + 60))

    def test_each_tool_that_reaches_a_person_needs_a_card(self):
        self.assertEqual(sorted(DELIVERS), sorted(self.example["deliver"]))
        for pattern, name in DELIVERS.items():
            who = {"agent": name}
            self.assertIn("ready.py", self.tool(name, {"message": "x"}, cwd=self.plain, **who), pattern)
            self.card(CARD, **who)
            self.assertEqual(self.tool(name, {"message": "x"}, cwd=self.plain, **who), "", pattern)

    def test_a_document_needs_a_card_in_any_folder(self):
        for n, ext in enumerate(self.example["documents"]):
            self.assertIn("ready.py", self.edit(os.path.join(self.plain, "report." + ext), agent="d%d" % n), ext)
        make = ["pandoc r.md -o r.docx", "pandoc r.md --output=r.pdf", "soffice --headless --convert-to docx r.odt",
                "google-chrome --headless --print-to-pdf=r.pdf r.html", "chromium --headless --print-to-pdf r.html", "weasyprint r.html r.pdf", "python3 make.py r.xlsx",
                "cd /srv && timeout 60 pandoc -o r.docx r.md"]
        for n, cmd in enumerate(make):
            self.assertIn("ready.py", self.bash(cmd, cwd=self.plain, agent="m%d" % n), cmd)

    def test_an_extension_with_a_dot_or_in_capitals_is_the_same(self):
        self.turn(on=True, documents=[".DOCX"])
        self.assertIn("ready.py", self.edit(os.path.join(self.plain, "R.docx"), agent="dot"))
        self.assertEqual(self.edit(os.path.join(self.plain, "R.pdf"), agent="dot"), "")

    def test_reading_is_never_held(self):
        for name in ("old.pdf", "old.docx"):
            open(os.path.join(self.plain, name), "w").close()
        who = {"cwd": self.plain, "agent": "r"}
        for cmd in ("ls *.pdf", "pdftotext old.pdf -", "pandoc old.docx -t plain", "python3 read.py old.pdf", "python3 join.py *.pdf",
                    "pandoc https://example.com/r.docx -t plain", "python3 read.py $FILE.pdf", "grep -o 'r.docx' x.md",
                    "curl -o paper.pdf https://example.com/paper.pdf", "git show HEAD:r.docx", "git log -- r.docx",
                    # how an agent looks at the pages of a document
                    "soffice --headless --convert-to pdf old.docx", "echo 'pandoc r.md -o r.docx'",
                    "cat > n.md <<'EOF'\npandoc r.md -o r.docx\nEOF"):
            self.assertEqual(self.bash(cmd, **who), "", cmd)
        self.assertNotEqual(self.tool("mcp__mail__send_message_to_list", {"x": "y"}, cwd=self.plain, agent="w"), "")
        for name in ("mcp__mail__list_drafts", "mcp__mail__get_draft", "mcp__chat__chat_read_channel", "Read", "Grep", "WebFetch",
                     "mcp__pages__list_publish_dates", "TaskStop", "SendMessage"):
            self.assertEqual(self.tool(name, {"x": "y"}, **who), "", name)
        self.turn(on=True, deliver=["mcp__*draft*", "mcp__*publish*"])   # a pattern wider than it should be
        for name in ("mcp__mail__list_drafts", "mcp__mail__get_draft", "mcp__pages__list_publish_dates"):
            self.assertEqual(self.tool(name, {"x": "y"}, **who), "", name)
        for agent_type in self.example["read_only_agents"]:
            self.assertEqual(self.tool("Agent", {"prompt": "x", "subagent_type": agent_type}, **who), "", agent_type)
        self.assertNotEqual(self.tool("Agent", {"prompt": "x", "subagent_type": "general-purpose"}, **who), "")

    def test_a_document_that_goes_out_is_in_the_format_of_the_card(self):
        # the case of the day: a .docx, then a .pdf, and the reader wanted three lines of text
        for name in ("r.docx", "r.pdf"):
            open(os.path.join(self.plain, name), "w").close()
        self.card({**CARD, "format": ["three lines of text in the chat", "history"]}, agent="t")
        send = {"files": [os.path.join(self.plain, "r.docx")]}
        self.assertIn(".docx", self.tool("SendUserFile", send, agent="t"))
        self.card({**CARD, "format": ["a .docx of one page", "request"]}, agent="t")
        self.assertEqual(self.tool("SendUserFile", send, agent="t"), "")
        self.assertIn(".pdf", self.tool("SendUserFile", {"files": ["r.pdf"]}, agent="t", cwd=self.plain))
        # a default nobody confirmed is not the format of the reader
        self.card({**CARD, "format": {"looked": ["the request"], "changes_result": False, "default": "a .docx"}}, agent="u")
        self.assertIn(".docx", self.tool("SendUserFile", send, agent="u"))
        # what the card refuses is not its format, and `no` is not a refusal in Portuguese
        for n, (shape, goes) in enumerate((("text in the chat, not a .docx", False), ("texto no chat, sem docx nem pdf", False),
                                           ("no .docx, a short text", False), ("um .docx no e-mail dele", True),
                                           ("not a .pdf, a .docx", True))):
            self.card({**CARD, "format": [shape, "answer"]}, agent="f%d" % n)
            self.assertEqual(self.tool("SendUserFile", send, agent="f%d" % n) == "", goes, shape)
        # a text that names a document is a text
        self.assertEqual(self.tool("mcp__mail__create_draft", {"body": "see r.docx"}, agent="f0", cwd=self.plain), "")

    # --- the question ----------------------------------------------------------------------------------
    def test_a_question_never_opens_the_gate_and_the_answer_does(self):
        who = self.new_agent()
        self.assertEqual(self.card(QUESTION, **who), "")
        for now in (1000, 1060, 1120, 1180):
            why = self.edit(now=now, **who)
            self.assertIn("format", why)
            self.assertIn('"answer"', why)
        self.assertIn("format", self.card({**CARD, "format": ["a .docx", "house"]}, **who))  # a source found after asking
        self.assertNotEqual(self.edit(**who), "")
        self.assertEqual(self.card({**CARD, "format": ["three lines of text", "answer"]}, **who), "")
        self.assertEqual(self.edit(**who), "")
        self.assertEqual(self.tool("Agent", {"prompt": "x"}, **who), "")

    def test_a_question_survives_the_next_entry_skill(self):
        # the card before the entry skill, or the skill called again: two refusals must not release an open question
        who = self.new_agent("review")
        self.card(QUESTION, **who)
        self.skill("deliver-task", **who)
        for now in (1000, 1060, 1120):
            self.assertIn("format", self.edit(now=now, **who))
        self.assertEqual(self.card(CARD, **who), "")   # the card of the new task needs no answer to the old question
        self.assertEqual(self.edit(**who), "")

    def test_an_open_decision_waits_for_its_own_answer(self):
        who, ask = self.new_agent(), {"looked": ["R-invites-4"], "changes_result": True, "options": ["15 invites", "20 invites"]}
        self.card({**CARD, "request": "limit the invites", "decisions": {"limit of the Pro plan": ask}}, **who)
        self.assertIn("decision", self.card(CARD, **who))
        self.assertEqual(self.card({**CARD, "decisions": {"limit of the Pro plan": ["15 invites", "answer"]}}, **who), "")
        self.assertEqual(self.edit(**who), "")

    # --- how long a card counts -----------------------------------------------------------------------------
    def test_released_after_two_refusals_and_written_down(self):
        who = self.new_agent()
        self.assertNotEqual(self.edit(now=100, **who), "")
        self.assertNotEqual(self.edit(now=100.5, **who), "")   # a parallel call of the same round
        self.assertNotEqual(self.tool("Agent", {"prompt": "x"}, now=120, **who), "")
        self.assertEqual(self.edit(now=140, **who), "")
        self.assertEqual(self.kinds(**who).count("let_go"), 1)
        self.assertNotIn("gave_up", self.kinds(**who))  # exit_gate.py reads that one as "no entry skill"

    def test_a_new_task_needs_a_new_card(self):
        who = self.new_agent()
        self.card(CARD, **who)
        self.assertEqual(self.edit(**who), "")
        self.skill("review", **who)
        self.assertEqual(self.edit(**who), "")
        self.skill("fast-lane", **who)
        self.assertNotEqual(self.edit(**who), "")

    def test_a_subagent_is_covered_by_the_card_of_the_session_until_it_has_a_question(self):
        who = self.new_agent()
        self.card(CARD, agent=None)
        self.assertEqual(self.edit(**who), "")
        self.card(QUESTION, **who)
        self.assertIn("format", self.edit(**who))
        self.assertNotEqual(self.edit(session="s2", **self.new_agent()), "")
        self.skill("deliver-task", agent="b", session="s3")
        self.card(CARD, agent="a", session="s3")   # the card of another subagent covers nobody
        self.assertIn("ready.py", self.edit(agent="b", session="s3"))

    def test_the_files_of_the_intake_come_before_the_card(self):
        who = self.new_agent()
        for name in (".agent/matrix/TRK-1.md", "TRK-1-card.json", "card.json", "docs/TRK-1-brief.md"):
            self.assertEqual(self.edit(os.path.join(self.repo, name), **who) + self.edit(name, **who), "", name)
        for name in ("src/discard.json", "src/debrief.md", "docs/agent/x.md"):
            self.assertNotEqual(self.edit(os.path.join(self.repo, name), **who), "", name)
        self.assertIn("deliver-task", self.edit(os.path.join(self.repo, "card.json"), agent="no-entry"))

    # --- where the card is ---------------------------------------------------------------------------------------
    def test_the_card_is_read_wherever_the_line_puts_it(self):
        text, bad = json.dumps(CARD), json.dumps(QUESTION)
        with open(os.path.join(self.plain, "card.json"), "w") as f:
            f.write(text)
        for cmd in ("%s check card.json" % READY, "cd %s && python3 %s check card.json" % (self.plain, READY),
                    '"$SKILLS_DIR/task-intake/scripts/ready.py" check %s/card.json' % self.plain,
                    "cat > new.json <<'EOF'\n%s\nEOF\n%s check new.json" % (text, READY),
                    "%s check - <<'EOF'\n%s\nEOF" % (READY, text), "%s check '%s' | head -3" % (READY, text)):
            who = self.new_agent()
            self.assertEqual(self.bash(cmd, cwd=self.plain, **who), "", cmd)
            self.assertEqual(self.edit(**who), "", cmd)
        who = self.new_agent()   # the check and the commit on one line
        self.assertEqual(self.bash("%s check '%s' && git commit -m x" % (READY, text), **who), "")
        self.assertIn("format", self.bash("%s check '%s' && git commit -m x" % (READY, bad), **self.new_agent()))
        for cmd in ("%s check none.json" % READY, "%s check '{'" % READY, "%s --help" % READY, "cat %s" % READY,
                    "echo '%s check card.json'" % READY, "%s check '{\"format\": 1}'" % READY, "%s check '%s'" % (READY, bad)):
            who = self.new_agent()
            self.assertEqual(self.bash(cmd, cwd=self.plain, **who), "", cmd)
            self.assertNotEqual(self.edit(**who), "", cmd)

    # --- never in the way ------------------------------------------------------------------------------------------
    def test_an_ignored_folder_and_the_switch(self):
        self.turn(on=True, folders=[{"path": self.other, "ignore": True}])
        who = {"agent": "i", "cwd": self.other}
        self.assertEqual(self.edit(os.path.join(self.other, "r.docx"), **who), "")
        self.assertEqual(self.tool("Agent", {"prompt": "x"}, **who) + self.tool("SendUserFile", **who), "")
        self.assertEqual(self.bash("pandoc r.md -o r.docx", **who), "")
        self.assertEqual(self.card(QUESTION, **who) + self.card(CARD, **who), "")   # nor the check of a card
        self.assertNotEqual(self.tool("Agent", {"prompt": "x"}, agent="i"), "")
        ev = json.dumps(self.event("Agent", {"prompt": "x"}, agent="z"))
        self.assertEqual(json.loads(self.run_hook(ev).stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.run_hook(ev, SKILLS_GATE="off").stdout, "")

    def test_a_house_entry_skill_starts_a_task_too(self):
        self.turn(on=True, folders=[{"path": self.repo, "entry": ["house-delivery"]}])
        os.makedirs(os.path.join(self.dir, "profile", "skills", "house-delivery"))
        open(os.path.join(self.dir, "profile", "skills", "house-delivery", "SKILL.md"), "w").close()
        who = self.new_agent("house-delivery")
        self.card(CARD, **who)
        self.assertEqual(self.edit(**who), "")
        self.skill("house-delivery", **who)
        self.assertIn("ready.py", self.edit(**who))

    def test_only_fixed_words_reach_the_registry(self):
        who = self.new_agent()
        secret = {"looked": ["ACME files"], "changes_result": True, "options": ["the ACME price", "none"]}
        self.card({**QUESTION, "decisions": {"price for ACME": secret}, "request": "report for ACME"}, **who)
        self.card({**CARD, "format": ["a .docx for ACME", "answer"], "decisions": {"price for ACME": ["9 for ACME", "answer"]}}, **who)
        self.assertEqual(self.kinds(**who), ["skill", "asked", "ready"])
        with open(agent_state.path("s1", who["agent"])) as f:
            self.assertNotIn("ACME", f.read())

    def test_a_broken_configuration_lets_the_call_pass_and_says_so(self):
        good = json.dumps(self.event("Agent", {"prompt": "x"}))
        for ready in ({**self.example, "on": "yes"}, {**self.example, "on": True, "deliver": "Artifact"}, [], {**self.example, "on": True, "documents": [3]}, {"on": True}):
            with open(self.config, "w") as f:
                json.dump({"folders": [], "ready": ready}, f)
            r = self.run_hook(good)
            self.assertEqual((r.returncode, list(json.loads(r.stdout))), (0, ["systemMessage"]), ready)
            self.assertIn("gate.json", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
