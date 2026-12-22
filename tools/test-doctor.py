#!/usr/bin/env python3
"""Tests of tools/doctor.py and tools/builtin-override.py: each check has a fake profile that fails and one
that passes. Everything is synthetic: a throwaway HOME, a throwaway skills repository with a local bare
`origin`, a fake `claude` program for --call and a PATH made of fake tools. No network, no model call.

Expected values come from the request of the owner (22/12): the `ship` skill never loaded because Claude
Code has a built-in /ship, and "skillOverrides": {"ship-local": "off"} turns the built-in off; the line of
install/builtin-commands.txt and the message of the program are the sources.

Usage: tools/test-doctor.py   (no arguments; verify.sh runs it)
Exit 0 when every case passed, 1 when a case failed.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DOCTOR = os.path.join(HERE, "doctor.py")
OVERRIDE = os.path.join(HERE, "builtin-override.py")
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false"]
SKILLS = ("alpha", "ship")
BUILTINS = "# checked 2026-12-22 against claude 2.1.355, from the program\nship ship-local CLAUDE_CODE_DISABLE_SHIP\n"


def sh(*cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    assert r.returncode == 0, (cmd, r.stderr)
    return r.stdout.strip()


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        self.claude = os.path.join(self.home, ".claude")
        os.makedirs(self.claude)
        self.repo = self.make_repo()
        self.bin = os.path.join(self.tmp, "bin")  # the whole PATH of a run: git and whatever a case adds
        os.makedirs(self.bin)
        os.symlink(shutil.which("git"), os.path.join(self.bin, "git"))

    def write(self, path, text="", mode=None):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        if mode:
            os.chmod(path, mode)
        return path

    def make_repo(self):
        repo = os.path.join(self.tmp, "repo")
        for s in SKILLS:
            self.write(f"{repo}/core/work/{s}/SKILL.md",
                       f"---\nname: {s}\ndescription: >-\n  Does {s} things well.\n---\n\n# {s}\n\nThe text that only {s} carries in its body.\n")
        self.write(f"{repo}/install/builtin-commands.txt", BUILTINS)
        bare = os.path.join(self.tmp, "origin.git")
        sh("git", "init", "-q", "--bare", "-b", "main", bare)
        sh("git", "init", "-q", "-b", "main", repo)
        sh("git", "remote", "add", "origin", bare, cwd=repo)
        sh("git", "add", "-A", cwd=repo)
        sh(*GIT, "commit", "-q", "-m", "init", cwd=repo)
        sh("git", "push", "-q", "origin", "main", cwd=repo)
        return repo

    def link_all(self, folder, names=SKILLS):
        os.makedirs(folder, exist_ok=True)
        for s in names:
            os.symlink(f"{self.repo}/core/work/{s}", os.path.join(folder, s))

    def settings(self, data, folder=None):
        self.write(os.path.join(folder or self.claude, "settings.json"), json.dumps(data))

    def doctor(self, *args, path=None, project=None):
        env = {**os.environ, "PATH": path if path is not None else self.bin}
        env.pop("CLAUDE_CONFIG_DIR", None)
        env.pop("CLAUDE_CODE_DISABLE_SHIP", None)
        a = [sys.executable, "-I", DOCTOR, "--home", self.home, "--repo", self.repo, "--json", *args]
        if project:
            a += ["--project", project]
        r = subprocess.run(a, capture_output=True, text=True, env=env)
        self.assertIn(r.returncode, (0, 1), r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data["exit"], r.returncode)
        return data, {c["id"]: c for c in data["checks"]}

    def status(self, checks, cid):
        self.assertIn(cid, checks, sorted(checks))
        return checks[cid]["status"]


class Links(Base):
    def test_all_linked_passes(self):
        self.link_all(f"{self.claude}/skills")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "links.claude-code"), "OK")
        self.assertIn("2/2", c["links.claude-code"]["summary"])

    def test_missing_and_broken_link_fail_with_fix(self):
        d = f"{self.claude}/skills"
        self.link_all(d, ("alpha",))
        os.symlink(f"{self.tmp}/gone", f"{d}/ship")
        data, c = self.doctor()
        row = c["links.claude-code"]
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("1 broken link (ship)", row["summary"])
        self.assertIn("install.sh --tool claude-code", row["fix"])
        self.assertEqual(data["exit"], 1)
        os.unlink(f"{d}/alpha")
        _, c = self.doctor()
        self.assertIn("1 missing (alpha)", c["links.claude-code"]["summary"])

    def test_folder_without_skill_file_fails(self):
        d = f"{self.claude}/skills"
        self.link_all(d, ("alpha",))
        os.makedirs(f"{d}/ship")
        _, c = self.doctor()
        self.assertIn("no SKILL.md (ship)", c["links.claude-code"]["summary"])

    def test_codex_skipped_when_absent_fails_when_partial(self):
        self.link_all(f"{self.claude}/skills")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "links.codex"), "OK")
        self.assertIn("skipped", c["links.codex"]["summary"])
        self.link_all(f"{self.home}/.agents/skills", ("alpha",))
        _, c = self.doctor()
        self.assertEqual(self.status(c, "links.codex"), "FAIL")
        self.assertIn("--roles codex", c["links.codex"]["fix"])
        self.link_all(f"{self.home}/.agents/skills", ("ship",))
        _, c = self.doctor()
        self.assertEqual(self.status(c, "links.codex"), "OK")


class Codex(Base):
    def listing(self, names):
        body = "".join(f"\\n- {n}: (file: r0/{n}/SKILL.md)" for n in names)
        return self.fake_codex(f"printf '%s' '[{{\"text\": \"r0 = x{body}\"}}]'")

    def fake_codex(self, body):
        self.write(f"{self.bin}/codex", f"#!/bin/sh\n{body}\n", 0o755)
        return self.bin

    def test_asks_the_program_first(self):
        self.listing(SKILLS)
        _, c = self.doctor()
        self.assertEqual(self.status(c, "links.codex"), "OK")
        self.assertIn("codex debug prompt-input", c["links.codex"]["summary"])
        self.listing(("alpha",))
        _, c = self.doctor()
        self.assertEqual(self.status(c, "links.codex"), "FAIL")
        self.assertIn("1 absent (ship)", c["links.codex"]["summary"])
        self.assertIn("--roles codex", c["links.codex"]["fix"])

    def test_dot_codex_folder_passes_when_the_program_is_absent(self):
        self.link_all(f"{self.home}/.codex/skills", ("alpha",))
        _, c = self.doctor()
        self.assertEqual(self.status(c, "links.codex"), "FAIL")
        self.link_all(f"{self.home}/.codex/skills", ("ship",))
        _, c = self.doctor()
        self.assertEqual(self.status(c, "links.codex"), "OK")
        self.assertIn(".codex/skills", c["links.codex"]["summary"])

    def test_the_two_folders_are_not_added_up(self):
        self.link_all(f"{self.home}/.codex/skills", ("alpha",))
        self.link_all(f"{self.home}/.agents/skills", ("ship",))
        _, c = self.doctor()
        self.assertEqual(self.status(c, "links.codex"), "FAIL")


class Builtin(Base):
    def test_ship_without_the_setting_fails(self):
        _, c = self.doctor()
        row = c["builtin.ship"]
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("Nothing started", row["summary"])
        self.assertIn('"ship-local": "off"', row["fix"])

    def test_off_in_settings_passes(self):
        self.settings({"skillOverrides": {"ship-local": "off"}})
        _, c = self.doctor()
        self.assertEqual(self.status(c, "builtin.ship"), "OK")

    def test_other_value_fails_and_env_switch_passes(self):
        self.settings({"skillOverrides": {"ship-local": "name-only"}})
        _, c = self.doctor()
        self.assertEqual(self.status(c, "builtin.ship"), "FAIL")
        self.assertIn('is "name-only"', c["builtin.ship"]["summary"])
        self.settings({"env": {"CLAUDE_CODE_DISABLE_SHIP": "1"}})
        _, c = self.doctor()
        self.assertEqual(self.status(c, "builtin.ship"), "OK")

    def test_no_clash_when_no_skill_has_the_name(self):
        shutil.rmtree(f"{self.repo}/core/work/ship")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "builtin"), "OK")

    def test_newer_program_than_the_list_warns(self):
        fake = self.fake_bin("claude", "echo '9.9.9 (Claude Code)'")
        _, c = self.doctor(path=fake)
        self.assertEqual(self.status(c, "builtin.list"), "WARN")
        self.assertIn("9.9.9", c["builtin.list"]["summary"])

    def test_same_version_as_the_list_does_not_warn(self):
        fake = self.fake_bin("claude", "echo '2.1.355 (Claude Code)'")
        _, c = self.doctor(path=fake)
        self.assertNotIn("builtin.list", c)

    def test_broken_settings_is_reported_not_hidden(self):
        self.write(f"{self.claude}/settings.json", "{not json")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "settings"), "WARN")
        self.assertEqual(self.status(c, "builtin.ship"), "FAIL")

    def fake_bin(self, name, body):
        d = self.bin
        self.write(f"{d}/{name}", f"#!/bin/sh\n{body}\n", 0o755)
        return d


class Listing(Base):
    def transcript(self, described):
        lines = ["- " + s + (": Does things. Use when asked." if s in described else "") for s in SKILLS]
        row = {"type": "attachment", "attachment": {"type": "skill_listing", "content": "\n".join(lines),
                                                    "names": list(SKILLS), "isInitial": True}}
        self.write(f"{self.claude}/projects/p/s.jsonl", json.dumps(row) + "\n")

    def test_whole_passes_name_only_fails(self):
        self.transcript(SKILLS)
        _, c = self.doctor()
        self.assertEqual(self.status(c, "listing"), "OK")
        self.transcript(("alpha",))
        _, c = self.doctor()
        row = c["listing"]
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("name only 1", row["summary"])
        self.assertIn("skill-listing.py", row["fix"])

    def test_no_transcript_is_not_measured(self):
        _, c = self.doctor()
        self.assertEqual(self.status(c, "listing"), "WARN")


class Project(Base):
    def test_cited_and_off_fails_not_cited_passes(self):
        proj = os.path.join(self.tmp, "proj")
        self.write(f"{proj}/CLAUDE.md", "# Rules\nUse `brainstorm` first.\nline three\n")
        self.settings({"skillOverrides": {"brainstorm": "off", "other": "off"}})
        data, c = self.doctor(project=proj)
        row = c["project.brainstorm"]
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("CLAUDE.md:2", row["summary"])
        self.assertEqual(data["exit"], 1)
        self.write(f"{proj}/CLAUDE.md", "# Rules\nThe brainstorm of the team is plain text, not a skill.\n")
        _, c = self.doctor(project=proj)
        self.assertEqual(self.status(c, "project"), "OK")

    def test_project_settings_count(self):
        proj = os.path.join(self.tmp, "proj")
        self.write(f"{proj}/AGENTS.md", "Run $SKILLS_DIR/quiet/scripts/x.py\n")
        self.write(f"{proj}/.claude/settings.json", json.dumps({"skillOverrides": {"quiet": "user-invocable-only"}}))
        _, c = self.doctor(project=proj)
        self.assertEqual(self.status(c, "project.quiet"), "FAIL")


class Tools(Base):
    def test_absent_warns_with_the_lost_gate_present_shows_version(self):
        data, c = self.doctor()
        row = c["tools.lizard"]
        self.assertEqual(row["status"], "WARN")
        self.assertIn("complexity ratchet", row["summary"])
        self.assertEqual(c["tools.vale"]["status"], "WARN")
        self.assertIn("prose measure", c["tools.vale"]["summary"])
        d = self.bin
        self.write(f"{d}/lizard", "#!/bin/sh\necho 'lizard 1.17.10'\n", 0o755)
        _, c = self.doctor(path=d)
        self.assertEqual(c["tools.lizard"]["status"], "OK")
        self.assertIn("1.17.10", c["tools.lizard"]["summary"])

    def test_absent_tool_does_not_fail_unless_strict(self):
        self.link_all(f"{self.claude}/skills")
        self.settings({"skillOverrides": {"ship-local": "off"}})
        self.make_all_hooks()
        data, _ = self.doctor()
        self.assertEqual(data["exit"], 0, [c for c in data["checks"] if c["status"] == "FAIL"])
        data, c = self.doctor("--strict-tools")
        self.assertEqual(data["exit"], 1)
        self.assertEqual(c["tools.lizard"]["status"], "FAIL")

    def make_all_hooks(self):
        names = ("guard", "prompt_log", "skill_reminder", "entry_gate", "exit_gate", "merge_gate")
        for h in names:
            self.write(f"{self.claude}/hooks/{h}.py", "")
        hooks = {"PreToolUse": [{"hooks": [{"type": "command", "command": f"python3 {h}.py"} for h in names]}]}
        self.settings({"skillOverrides": {"ship-local": "off"}, "hooks": hooks})


class Hooks(Base):
    def test_wired_and_linked_passes(self):
        self.write(f"{self.claude}/hooks/guard.py", "")
        self.settings({"hooks": {"PreToolUse": [{"hooks": [{"command": "python3 $HOME/.claude/hooks/guard.py"}]}]}})
        _, c = self.doctor()
        self.assertEqual(self.status(c, "hooks.guard"), "OK")
        self.assertEqual(self.status(c, "hooks.merge_gate"), "WARN")

    def test_inconsistent_fails(self):
        self.write(f"{self.claude}/hooks/guard.py", "")
        self.settings({"hooks": {}})
        _, c = self.doctor()
        self.assertEqual(self.status(c, "hooks.guard"), "FAIL")
        self.assertIn("settings.json does not call it", c["hooks.guard"]["summary"])
        self.write(f"{self.claude}/hooks/prompt_log.py", "")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "hooks.prompt_log"), "WARN")
        os.unlink(f"{self.claude}/hooks/guard.py")
        self.settings({"hooks": {"PreToolUse": [{"hooks": [{"command": "python3 hooks/guard.py"}]}]}})
        _, c = self.doctor()
        self.assertEqual(self.status(c, "hooks.guard"), "FAIL")
        self.assertIn("is missing", c["hooks.guard"]["summary"])


class RepoCopy(Base):
    def test_at_head_passes(self):
        _, c = self.doctor()
        self.assertEqual(self.status(c, "repo.main"), "OK")

    def test_behind_main_fails_with_fix(self):
        other = os.path.join(self.tmp, "other")
        sh("git", "clone", "-q", f"{self.tmp}/origin.git", other)
        self.write(f"{other}/x.txt", "new")
        sh("git", "add", "-A", cwd=other)
        sh(*GIT, "commit", "-q", "-m", "more", cwd=other)
        sh("git", "push", "-q", "origin", "main", cwd=other)
        data, c = self.doctor()
        self.assertEqual(self.status(c, "repo.main"), "FAIL")
        self.assertIn("pull --ff-only", c["repo.main"]["fix"])
        self.assertEqual(data["exit"], 1)

    def test_other_branch_and_dirty_warn(self):
        sh("git", "switch", "-q", "-c", "work", cwd=self.repo)
        self.write(f"{self.repo}/dirty.txt", "x")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "repo.branch"), "WARN")
        self.assertEqual(self.status(c, "repo.clean"), "WARN")


class Call(Base):
    def fake(self, body):
        d = self.bin
        self.write(f"{d}/claude", f"#!/bin/sh\n{body}\n", 0o755)
        return os.path.join(d, "claude")

    def test_our_text_passes(self):
        b = self.fake('echo \'{"type":"user","text":"Base directory\\n# ship\\n\\nThe text that only ship carries in its body."}\'')
        _, c = self.doctor("--call", "ship", "--claude-bin", b)
        self.assertEqual(self.status(c, "call.ship"), "OK")

    def test_refusal_fails(self):
        b = self.fake("echo 'Nothing started. A custom /ship isn'\"'\"'t loaded, because Claude Code has a built-in command of that name'")
        _, c = self.doctor("--call", "ship", "--claude-bin", b)
        row = c["call.ship"]
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("did not load our text", row["summary"])

    def test_foreign_text_fails(self):
        b = self.fake("echo '{\"text\":\"# ship\\nSomething else entirely\"}'")
        _, c = self.doctor("--call", "ship", "--claude-bin", b)
        self.assertIn("not the one of", c["call.ship"]["summary"])

    def test_never_called_by_default(self):
        b = self.fake(f"touch {self.tmp}/called")
        _, c = self.doctor(path=os.path.dirname(b))
        self.assertFalse(os.path.exists(f"{self.tmp}/called"))
        self.assertFalse(any(k.startswith("call.") for k in c))


class Override(Base):
    def run_override(self, path, *extra):
        r = subprocess.run([sys.executable, "-I", OVERRIDE, "--settings", path, "--repo", self.repo, *extra],
                           capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr

    def test_without_confirm_prints_the_line_and_writes_nothing(self):
        p = f"{self.claude}/settings.json"
        rc, out, _ = self.run_override(p)
        self.assertEqual(rc, 0)
        self.assertIn('"skillOverrides": {"ship-local": "off"}', out)
        self.assertFalse(os.path.exists(p))

    def test_confirm_keeps_every_other_rule_and_character(self):
        p = f"{self.claude}/settings.json"
        old = '{\n  "model": "x",\n  "skillOverrides": {\n    "keep": "off",\n    "other": "name-only"\n  },\n  "env": {"A": "1"}\n}\n'
        self.write(p, old)
        rc, out, _ = self.run_override(p, "--confirm")
        self.assertEqual(rc, 0, out)
        data = json.loads(read(p))
        self.assertEqual(data["skillOverrides"], {"keep": "off", "other": "name-only", "ship-local": "off"})
        self.assertEqual((data["model"], data["env"]), ("x", {"A": "1"}))
        self.assertIn("wrote", out)
        self.assertTrue(any(x.startswith("settings.json.bak-") for x in os.listdir(self.claude)))
        first = read(p)
        rc, out, _ = self.run_override(p, "--confirm")
        self.assertEqual((rc, read(p)), (0, first))
        self.assertEqual(len([x for x in os.listdir(self.claude) if ".bak-" in x]), 1)

    def test_existing_key_is_never_changed(self):
        p = f"{self.claude}/settings.json"
        self.write(p, '{"skillOverrides": {"ship-local": "on"}}\n')
        before = read(p)
        rc, out, _ = self.run_override(p, "--confirm")
        self.assertEqual((rc, read(p)), (0, before))
        self.assertIn('already "on"', out)

    def test_broken_settings_is_refused_with_the_line(self):
        p = f"{self.claude}/settings.json"
        self.write(p, "{broken")
        rc, _, err = self.run_override(p, "--confirm")
        self.assertEqual(rc, 2)
        self.assertIn('"ship-local": "off"', err)
        self.assertEqual(read(p), "{broken")


class Installer(unittest.TestCase):
    def test_install_writes_the_line_with_confirm_and_twice_gives_the_same_file(self):
        with tempfile.TemporaryDirectory() as w:
            def install(*extra):
                return subprocess.run(["bash", os.path.join(REPO, "install", "install.sh"), "--root", w, "--tool", "claude-code", *extra],
                                      capture_output=True, text=True)
            s = f"{w}/.claude/settings.json"
            r = install()
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('"skillOverrides": {"ship-local": "off"}', r.stdout)
            self.assertFalse(os.path.exists(s))
            os.makedirs(f"{w}/.claude", exist_ok=True)
            with open(s, "w") as f:
                f.write('{\n  "skillOverrides": {"mine": "off"}\n}\n')
            r = install("--confirm")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("wrote", r.stdout)
            one = read(s)
            self.assertEqual(json.loads(one)["skillOverrides"], {"mine": "off", "ship-local": "off"})
            r = install("--confirm")
            self.assertEqual((r.returncode, read(s)), (0, one))
            self.assertIn('already "off"', r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
