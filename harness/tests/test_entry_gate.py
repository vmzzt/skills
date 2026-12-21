"""Tests of harness/entry_gate.py: the registry of skills per agent and the gate of the first edit.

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


class Gate(unittest.TestCase):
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
    def run_hook(self, raw, **env):
        return subprocess.run([sys.executable, "-I", HOOK], input=raw, capture_output=True, text=True,
                              env={**self.env, **env})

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


if __name__ == "__main__":
    unittest.main(verbosity=1)
