#!/usr/bin/env python3
"""Tests of tools/doctor.py and tools/builtin-override.py. Everything is synthetic: a throwaway HOME, a
throwaway skills repository with a local bare `origin`, a fake `claude` that prints the init event the way the
real program does (its list of skills comes from the profile it is given), a fake `codex`, and a PATH made of
fakes. No network but a local counting server, no model call.

Expected values come from the request of the owner (22/12): the truth is the list the program gives; a
skill that is not in it is FAIL whatever the cause; what could not be seen is NOT CHECKED, never OK; the
profile that was asked reaches every program and every fix; the checks write nothing.

Usage: tools/test-doctor.py   (no arguments; verify.sh runs it)
Exit 0 when every case passed, 1 when a case failed.
"""
import hashlib
import http.server
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DOCTOR = os.environ.get("DOCTOR_UNDER_TEST") or os.path.join(HERE, "doctor.py")
OVERRIDE = os.path.join(HERE, "builtin-override.py")
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false"]
SKILLS = ("alpha", "ship")
BUILTINS = "# checked 2026-12-22 against claude 2.1.355, from the program\nship ship-local CLAUDE_CODE_DISABLE_SHIP\n"

# The fake program does what the real one does with a profile (seen with 2.1.355): it runs the hooks of the profile
# and of the folder it starts in, takes the key from the environment, from `env` or from `apiKeyHelper`, calls the
# model when it has one, writes in HOME and in the folders of its profile, gives the init event with the names and
# the transcript with the descriptions, and stays alive. The log is at a fixed path: the environment is closed.
FAKE_CLAUDE = r"""#!/usr/bin/env python3
import json, os, re, socket, subprocess, sys, time, urllib.parse, urllib.request
cfg = os.environ.get("CLAUDE_CONFIG_DIR", "")
def load(path):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return {}
def model():  # what answers at the address of the model that the environment gives
    at = urllib.parse.urlsplit(os.environ.get("ANTHROPIC_BASE_URL", ""))
    try:
        return "open" if at.hostname and socket.create_connection((at.hostname, at.port), 5) else "the real one"
    except ConnectionRefusedError:
        return "refused by " + at.hostname
conf, here = load(os.path.join(cfg, "settings.json")), load(".claude/settings.json")
row = {"cfg": cfg, "home": os.environ.get("HOME"), "environ": sorted(os.environ), "settings": sorted(conf), "cwd": os.listdir("."),
       "links": [r for r, d, f in os.walk(cfg) for x in d + f if os.path.islink(os.path.join(r, x))], "pid": os.getpid(), "model": model(), "args": sys.argv[1:]}
open("@LOG@", "a").write(json.dumps(row) + "\n")
open(os.path.join(os.environ["HOME"], ".claude.json"), "w").write("{}")
call = os.environ.get("FAKE_CALL")
if call is not None and "Call the Skill tool" in " ".join(sys.argv):
    print(json.dumps({"type": "user", "message": {"content": call}}))
    sys.exit(0)
for source in (conf, here):
    for group in source.get("hooks", {}).get("SessionStart", []):
        for h in group["hooks"]:
            subprocess.run(h["command"], shell=True)
env = {**os.environ, **conf.get("env", {})}
key = env.get("ANTHROPIC_API_KEY") or (subprocess.run(conf["apiKeyHelper"], shell=True, capture_output=True, text=True).stdout if "apiKeyHelper" in conf else "")
if key:
    try:
        urllib.request.urlopen(urllib.request.Request(env["ANTHROPIC_BASE_URL"] + "/v1/messages", b"{}"), timeout=5)
    except OSError:
        pass
d = os.path.join(cfg, "skills")
os.makedirs(os.path.join(d, ".system"), exist_ok=True)
os.makedirs(os.path.join(cfg, "plugins", "store"), exist_ok=True)
over, lines = conf.get("skillOverrides", {}), []
for n in sorted(os.listdir(d)):
    path = os.path.join(d, n, "SKILL.md")
    if os.path.exists(path) and over.get(n) != "off":
        text = re.search(r"description: >-\n  (.*)", open(path).read())
        lines.append((n, text[1] if text and over.get(n) != "name-only" else ""))
print(json.dumps({"type": "system", "subtype": "init", "claude_code_version": "2.1.355", "skills": [n for n, _ in lines] + ["update-config"]}), flush=True)
if "@MODE@" == "dies":
    sys.exit(1)
room = int(env.get("SLASH_COMMAND_TOOL_CHAR_BUDGET", 60))
shown = []
for n, text in lines:
    if over.get(n) != "user-invocable-only":
        room -= len(text)
        shown.append(f"- {n}: {text}" if text and room >= 0 else f"- {n}")
os.makedirs(os.path.join(cfg, "projects", "p"))
with open(os.path.join(cfg, "projects", "p", "s.jsonl"), "w") as f:
    f.write(json.dumps({"type": "attachment", "attachment": {"type": "skill_listing", "content": "\n".join(shown), "isInitial": True}}) + "\n")
time.sleep(50)
"""
# The whole of what may reach the program (decision 2 of the owner); the last two are put there by the system.
CLOSED_ENV = {"PATH", "HOME", "LANG", "TMPDIR", "CLAUDE_CONFIG_DIR", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
              "DISABLE_AUTOUPDATER", "SLASH_COMMAND_TOOL_CHAR_BUDGET", "LC_CTYPE", "__CF_USER_TEXT_ENCODING"}


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def sh(*cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    assert r.returncode == 0, (cmd, r.stderr)
    return r.stdout.strip()


def tree(path):
    """{path: content, or the target of a link}: two equal trees hold the same bytes."""
    out = {}
    for root, dirs, files in os.walk(path):
        for x in dirs + files:
            f = os.path.join(root, x)
            out[f] = os.readlink(f) if os.path.islink(f) else hashlib.sha256(open_bytes(f)).hexdigest() if os.path.isfile(f) else "folder"
    return out


def open_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def load_doctor():
    spec = importlib.util.spec_from_file_location("doctor_under_test", DOCTOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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
        self.log = os.path.join(self.tmp, "fake.log")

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
        for h in ("guard", "prompt_log", "original_requests", "skill_reminder", "entry_gate", "exit_gate", "merge_gate", "promise"):
            self.write(f"{repo}/harness/{h}.py", "")
        self.write(f"{repo}/install/builtin-commands.txt", BUILTINS)
        bare = os.path.join(self.tmp, "origin.git")
        sh("git", "init", "-q", "--bare", "-b", "main", bare)
        sh("git", "init", "-q", "-b", "main", repo)
        sh("git", "remote", "add", "origin", bare, cwd=repo)
        sh("git", "add", "-A", cwd=repo)
        sh(*GIT, "commit", "-q", "-m", "init", cwd=repo)
        sh("git", "push", "-q", "origin", "main", cwd=repo)
        return repo

    def link_all(self, folder, names=SKILLS, repo=None):
        os.makedirs(folder, exist_ok=True)
        for s in names:
            os.symlink(f"{repo or self.repo}/core/work/{s}", os.path.join(folder, s))

    def settings(self, data, folder=None):
        self.write(os.path.join(folder or self.claude, "settings.json"), json.dumps(data))

    def fake(self, name, body):
        self.write(f"{self.bin}/{name}", body.replace("#!/usr/bin/env python3", "#!" + sys.executable), 0o755)

    def claude_fake(self, mode="lives", more=""):
        self.fake("claude", FAKE_CLAUDE.replace("@LOG@", self.log).replace("@MODE@", mode) + more)

    def logged(self):
        return [json.loads(x) for x in read(self.log).splitlines()]

    def healthy(self):
        self.link_all(f"{self.claude}/skills")
        self.settings({"skillOverrides": {"ship-local": "off"}})
        self.claude_fake()

    def doctor(self, *args, env=None, project=None, expect=(0, 1)):
        e = {**os.environ, "PATH": self.bin, **(env or {})}
        for k in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_DISABLE_SHIP", "CODEX_HOME", "ANTHROPIC_API_KEY", "SLASH_COMMAND_TOOL_CHAR_BUDGET"):
            e.pop(k, None) if k not in (env or {}) else None
        a = [sys.executable, "-I", DOCTOR, "--home", self.home, "--repo", self.repo, "--json", *args]
        if project:
            a += ["--project", project]
        r = subprocess.run(a, capture_output=True, text=True, env=e)
        self.assertIn(r.returncode, expect, r.stderr)
        if r.returncode == 2:
            return None, r.stderr
        data = json.loads(r.stdout)
        self.assertEqual(data["exit"], r.returncode)
        return data, {c["id"]: c for c in data["checks"]}

    def status(self, checks, cid):
        self.assertIn(cid, checks, sorted(checks))
        return checks[cid]["status"]


class Claude(Base):
    def test_listed_ours_unhidden_passes_and_counts_the_three_states(self):
        self.healthy()
        data, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude"), "OK")
        self.assertEqual(set(data["counts"]), {"OK", "FAIL", "NOT CHECKED"})
        self.assertEqual(sum(data["counts"].values()), len(data["checks"]))

    def test_a_skill_turned_off_in_the_profile_is_fail_with_its_cause(self):
        self.healthy()
        self.settings({"skillOverrides": {"ship-local": "off", "ship": "off"}})
        data, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude"), "FAIL")
        row = c["skills.claude.ship"]
        self.assertIn('"off"', row["summary"])
        self.assertIn("delete", row["fix"])
        self.assertEqual(data["exit"], 1)

    def test_user_invocable_only_hides_it_from_the_model(self):
        self.healthy()
        self.settings({"skillOverrides": {"ship-local": "off", "alpha": "user-invocable-only"}})
        _, c = self.doctor()
        self.assertIn("model cannot call", c["skills.claude.alpha"]["summary"])

    def test_ship_local_in_the_config_folder_settings_local_does_not_count(self):
        self.healthy()
        self.settings({})
        self.write(f"{self.claude}/settings.local.json", json.dumps({"skillOverrides": {"ship-local": "off"}}))
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude.ship"), "FAIL")
        self.assertIn("Nothing started", c["skills.claude.ship"]["summary"])

    def test_builtin_off_or_the_switch_passes(self):
        self.healthy()
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude"), "OK")
        self.settings({"skillOverrides": {"ship-local": "name-only"}})
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude.ship"), "FAIL")
        self.settings({"env": {"CLAUDE_CODE_DISABLE_SHIP": "1"}})
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude"), "OK")

    def test_builtin_names_come_from_the_program_first(self):
        self.healthy()
        self.write(f"{self.repo}/install/builtin-commands.txt", "# empty list\n")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude"), "OK")  # file names nothing, program says nothing
        self.claude_fake(more="\n# turns off both built-in commands, /ship and /steward.\n")
        self.settings({})
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude.ship"), "FAIL")

    def test_neither_source_of_builtin_names_is_not_checked(self):
        self.healthy()
        os.unlink(f"{self.repo}/install/builtin-commands.txt")
        _, c = self.doctor("--builtins", f"{self.tmp}/none.txt")
        self.assertEqual(self.status(c, "builtin"), "NOT CHECKED")

    def test_a_skill_of_another_origin_is_fail(self):
        self.healthy()
        os.unlink(f"{self.claude}/skills/alpha")
        self.write(f"{self.claude}/skills/alpha/SKILL.md", "---\nname: alpha\n---\nforeign\n")
        _, c = self.doctor()
        self.assertIn("not ours", c["skills.claude.alpha"]["summary"])

    def test_a_link_to_an_old_copy_of_the_repository_is_fail(self):
        self.healthy()
        old = os.path.join(self.tmp, "old-copy")
        shutil.copytree(self.repo, old, symlinks=True)
        os.unlink(f"{self.claude}/skills/alpha")
        os.symlink(f"{old}/core/work/alpha", f"{self.claude}/skills/alpha")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude.alpha"), "FAIL")

    def test_missing_and_broken_link_say_the_cause_and_the_fix(self):
        self.healthy()
        os.unlink(f"{self.claude}/skills/alpha")
        _, c = self.doctor()
        self.assertIn("not linked", c["skills.claude.alpha"]["summary"])
        os.symlink(f"{self.tmp}/gone", f"{self.claude}/skills/alpha")
        _, c = self.doctor()
        self.assertIn("broken link", c["skills.claude.alpha"]["summary"])
        self.assertIn("--prune", c["skills.claude.alpha"]["fix"])

    def test_no_program_is_not_checked_and_does_not_fail_the_run(self):
        self.link_all(f"{self.claude}/skills")
        data, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude"), "NOT CHECKED")
        self.assertNotIn("skills.claude.ship", c)
        self.assertEqual(data["exit"], 0, [x for x in data["checks"] if x["status"] == "FAIL"])

    def test_a_stale_session_is_no_proof(self):
        self.healthy()
        row = {"type": "attachment", "attachment": {"type": "skill_listing", "content": "- alpha: d\n- ship: d", "names": list(SKILLS), "isInitial": True}}
        self.write(f"{self.claude}/projects/p/s.jsonl", json.dumps(row) + "\n")
        self.settings({"skillOverrides": {"ship-local": "off", "ship": "off"}})
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude"), "FAIL")
        self.assertNotIn("listing", c)

    def test_typed_paths_that_do_not_exist_exit_2(self):
        self.healthy()
        for opt in ("--claude-dir", "--project", "--agents-dir"):
            r = subprocess.run([sys.executable, "-I", DOCTOR, "--home", self.home, "--repo", self.repo, opt, f"{self.tmp}/nope"],
                               capture_output=True, text=True, env={**os.environ, "PATH": self.bin})
            self.assertEqual(r.returncode, 2, (opt, r.stdout))
            self.assertIn("no such folder", r.stderr)
        r = subprocess.run([sys.executable, "-I", DOCTOR, "--home", f"{self.tmp}/nope", "--repo", self.repo], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)

    def test_the_profile_asked_reaches_the_program_the_call_and_the_fix(self):
        other = os.path.join(self.tmp, "profile with space", ".claude")
        self.link_all(f"{other}/skills", ("alpha",))
        self.settings({"skillOverrides": {"ship-local": "off"}}, other)
        self.claude_fake()
        _, c = self.doctor("--claude-dir", other, env={"FAKE_CALL": "# ship\nThe text that only ship carries in its body."}, expect=(1,))
        self.assertEqual(self.status(c, "skills.claude.ship"), "FAIL")
        fix = c["skills.claude.ship"]["fix"]
        self.assertIn(f"CLAUDE_CONFIG_DIR='{other}'", fix)
        self.assertIn(f"HOME={self.home} ", fix)
        _, c = self.doctor("--claude-dir", other, "--call", "ship", env={"FAKE_CALL": "# ship\nThe text that only ship carries in its body."}, expect=(1,))
        calls = self.logged()
        self.assertEqual(calls[-1]["cfg"], other)
        self.assertEqual(calls[-1]["home"], self.home)
        self.assertEqual(self.status(c, "call.ship"), "OK")

    def counting_server(self):
        """A local server in the place of the model: the list of the requests it got."""
        got = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                got.append(self.path)
                self.send_response(400)
                self.end_headers()

            def log_message(self, *a):
                pass
        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return got, f"http://127.0.0.1:{server.server_port}"

    def test_no_check_calls_the_model_wherever_the_key_is(self):
        """Critical of the review: a key in `env`, in `apiKeyHelper` or in the environment paid model."""
        got, url = self.counting_server()
        self.healthy()
        ran = f"{self.tmp}/ran"
        extra = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": f"echo x >> {ran}"}]}]}, "mcpServers": {"m": {}}, "enabledPlugins": {"p": True}}
        proj = f"{self.tmp}/proj"
        self.write(f"{proj}/.claude/settings.json", json.dumps({**extra, "env": {"ANTHROPIC_API_KEY": "k", "ANTHROPIC_BASE_URL": url}}))
        for where, data, env in (
                ("env", {"env": {"ANTHROPIC_API_KEY": "k", "ANTHROPIC_BASE_URL": url}}, {}),
                ("apiKeyHelper", {"apiKeyHelper": f"echo x >> {ran}; echo k", "env": {"ANTHROPIC_BASE_URL": url}}, {}),
                ("environment", {}, {"ANTHROPIC_API_KEY": "k", "ANTHROPIC_BASE_URL": url, "AWS_SECRET_ACCESS_KEY": "k"})):
            with self.subTest(where):
                self.settings({"skillOverrides": {"ship-local": "off"}, **extra, **data})
                _, c = self.doctor(env=env, project=proj)
                self.assertEqual(self.status(c, "skills.claude"), "OK")
                self.assertEqual(got, [])
                self.assertFalse(os.path.exists(ran), "a command of the user or of the project ran")
                row = self.logged()[-1]
                self.assertEqual(set(row["environ"]) - CLOSED_ENV, set())
                self.assertEqual(row["settings"], ["skillOverrides"])
                self.assertEqual((row["cwd"], row["links"]), ([], []))
                self.assertEqual(row["model"], "refused by 127.0.0.1")  # the second barrier: no key, and nobody there

    def test_the_server_of_the_test_counts_a_call(self):
        """Positive control: the same fake, started on the real profile, does call the model and run the hook."""
        got, url = self.counting_server()
        self.healthy()
        self.settings({"env": {"ANTHROPIC_API_KEY": "k", "ANTHROPIC_BASE_URL": url},
                       "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": f"echo x >> {self.tmp}/ran"}]}]}})
        self.claude_fake("dies")
        subprocess.run([f"{self.bin}/claude"], cwd=self.tmp, env={**os.environ, "HOME": self.home, "CLAUDE_CONFIG_DIR": self.claude}, capture_output=True)
        self.assertEqual(got, ["/v1/messages"])
        self.assertTrue(os.path.exists(f"{self.tmp}/ran"))

    def test_the_program_is_stopped_when_the_list_is_read(self):
        self.healthy()
        start = time.monotonic()
        self.doctor()
        self.assertLess(time.monotonic() - start, 30)  # the fake stays alive for 50 s
        with self.assertRaises(ProcessLookupError):
            os.kill(self.logged()[-1]["pid"], 0)

    def test_a_skill_with_no_description_is_fail(self):
        self.healthy()
        self.settings({"skillOverrides": {"ship-local": "off", "alpha": "name-only"}})
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude"), "FAIL")
        self.assertIn("name only", c["skills.claude.alpha"]["summary"])
        self.assertIn('delete "alpha"', c["skills.claude.alpha"]["fix"])
        self.settings({"skillOverrides": {"ship-local": "off"}, "env": {"SLASH_COMMAND_TOOL_CHAR_BUDGET": "25"}})
        _, c = self.doctor()
        self.assertNotIn("skills.claude.alpha", c)  # it fits
        self.assertIn("name only", c["skills.claude.ship"]["summary"])
        self.assertIn("skill-listing.py", c["skills.claude.ship"]["fix"])

    def test_a_program_that_ends_before_the_descriptions_is_not_checked_there(self):
        self.healthy()
        self.claude_fake("dies")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude.text"), "NOT CHECKED")
        self.assertNotIn("whole descriptions", c["skills.claude"]["summary"])

    def test_what_needs_the_login_is_not_checked(self):
        self.healthy()
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude.others"), "NOT CHECKED")
        self.assertIn("account", c["skills.claude.others"]["summary"])

    def test_the_same_folder_by_another_path_is_ours(self):
        """A bind mount: another real path, the same device and inode. No mount without root, so realpath is told
        not to resolve; the proof on a real mount is in the PR."""
        mod = load_doctor()
        self.link_all(f"{self.claude}/skills")
        os.symlink(self.repo, f"{self.tmp}/second")
        c = mod.build_context(mod.parser().parse_args(["--home", self.home, "--repo", f"{self.tmp}/second"]))
        with mock.patch("os.path.realpath", os.path.abspath):
            self.assertTrue(mod.our(c, "alpha", f"{self.claude}/skills/alpha"))
            self.assertFalse(mod.our(c, "alpha", f"{self.claude}/skills/ship"))

    def test_config_folder_of_the_environment_and_repository_of_the_script(self):
        other = f"{self.tmp}/other"
        self.link_all(f"{other}/skills")
        self.settings({"skillOverrides": {"ship-local": "off"}}, other)
        self.claude_fake()
        for x in ("doctor.py", "skill-listing.py", "eval_support.py"):
            shutil.copy(DOCTOR if x == "doctor.py" else os.path.join(HERE, x), self.write(f"{self.repo}/tools/{x}"))
        r = subprocess.run([sys.executable, "-I", f"{self.repo}/tools/doctor.py", "--json"], capture_output=True, text=True,
                           env={"PATH": self.bin, "HOME": self.home, "CLAUDE_CONFIG_DIR": other})
        data = json.loads(r.stdout)
        self.assertEqual(data["repo"], self.repo)
        self.assertEqual({x["id"]: x["status"] for x in data["checks"]}["skills.claude"], "OK", data["checks"][:3])

    def test_a_prefixed_install_is_checked_by_its_names(self):
        self.claude_fake()
        self.settings({})
        for n in SKILLS:
            self.write(f"{self.claude}/skills/sk-{n}/SKILL.md", f"---\nname: sk-{n}\ndescription: >-\n  Does {n} things well.\n---\n")
            self.write(f"{self.claude}/skills/sk-{n}/.skills-repo-source", f"{self.repo}/core/work/{n}\n")
        _, c = self.doctor("--prefix", "sk-")
        self.assertEqual(self.status(c, "skills.claude"), "OK", c)
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.claude"), "FAIL")
        self.write(f"{self.claude}/skills/sk-alpha/.skills-repo-source", f"{self.tmp}/old-copy/core/work/alpha\n")
        _, c = self.doctor("--prefix", "sk-")
        self.assertIn("not ours", c["skills.claude.sk-alpha"]["summary"])

    def test_the_checks_write_nothing_in_the_profile_or_the_repository(self):
        self.healthy()
        self.link_all(f"{self.home}/.codex/skills")
        self.fake("codex", "#!/usr/bin/env python3\nimport os\nfor d in (os.environ['CODEX_HOME'] + '/skills', os.environ['HOME']):\n"
                           "    os.makedirs(d + '/.system', exist_ok=True)\n    open(d + '/.system/x', 'w').close()\nprint('[]')\n")
        self.write(f"{self.repo}/core/work/ship/SKILL.md", read(f"{self.repo}/core/work/ship/SKILL.md"))  # touched: git would refresh the index
        before = (tree(self.home), tree(self.repo))
        self.doctor()
        self.assertEqual(before, (tree(self.home), tree(self.repo)))


class Codex(Base):
    def listing(self, names, roots=None, desc=True, code=0):
        root = roots or f"{self.repo}/core/work"
        lines = "\n".join(f"- {n}: {'Does things. ' if desc else ''}(file: r0/{n}/SKILL.md)" for n in names)
        text = f"### Skill roots\n- `r0` = `{root}`\n### Available skills\n{lines}\n"
        payload = json.dumps([{"type": "message", "content": [{"text": text}]}], indent=1)
        self.fake("codex", f"#!/usr/bin/env python3\nimport sys\nprint({payload!r})\nsys.exit({code})\n")

    def test_with_and_without_descriptions_pass(self):
        for desc in (True, False):
            self.listing(SKILLS, desc=desc)
            _, c = self.doctor()
            self.assertEqual(self.status(c, "skills.codex"), "OK", desc)
            self.assertEqual("skills.codex.text" in c, not desc)  # nothing shown: said, never OK in silence

    def test_the_copy_of_the_profile_points_back_to_it_and_config_reaches_the_program(self):
        self.link_all(f"{self.home}/.codex/skills", ("alpha",))
        self.link_all(f"{self.tmp}/agents/skills", ("ship",))
        self.write(f"{self.home}/.codex/config.toml", '[mcp_servers.m]\ncommand = "x"\n[[skills.config]]\npath = "/x/quiet/SKILL.md"\nenabled = false\n')
        self.fake("codex", "#!/usr/bin/env python3\nimport json, os, sys\nh = os.environ['CODEX_HOME']\n"
                  f"json.dump([sys.argv, os.listdir(h), sorted(os.environ)], open({self.log!r}, 'w'))\n"
                  "roots = [h + '/skills', os.environ['HOME'] + '/.agents/skills']\n"
                  "t = ''.join(f'- `r{i}` = `{r}`\\n' for i, r in enumerate(roots)) + '### Available skills\\n'\n"
                  "t += ''.join(f'- {n}: {n[0] if n == \"alpha\" else \"\"} (file: r{i}/{n}/SKILL.md)\\n' for i, r in enumerate(roots) for n in os.listdir(r))\n"
                  "print(json.dumps([t], indent=1))\n")
        _, c = self.doctor("--agents-dir", f"{self.tmp}/agents", env={"OPENAI_API_KEY": "k"})
        argv, files, environ = json.loads(read(self.log))
        self.assertIn('skills.config=[{name="quiet",enabled=false}]', argv)
        self.assertEqual(files, ["skills"])
        self.assertEqual(set(environ) - CLOSED_ENV, {"CODEX_HOME"})
        self.assertNotIn("absent", c["skills.codex"]["summary"])
        self.assertNotIn("not ours", c["skills.codex"]["summary"])
        self.assertIn("1 with no description (ship)", c["skills.codex"]["summary"])  # another one has it
        self.assertEqual(self.status(c, "skills.codex"), "FAIL")

    def test_absent_and_foreign_are_fail(self):
        self.listing(("alpha",))
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.codex"), "FAIL")
        self.assertIn("1 absent (ship)", c["skills.codex"]["summary"])
        self.assertIn("--roles codex", c["skills.codex"]["fix"])
        self.listing(SKILLS, roots=f"{self.tmp}/elsewhere")
        _, c = self.doctor()
        self.assertIn("not ours", c["skills.codex"]["summary"])

    def test_a_failed_question_or_no_program_is_not_checked(self):
        self.fake("codex", "#!/bin/sh\necho boom >&2\nexit 3\n")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.codex"), "NOT CHECKED")
        os.unlink(f"{self.bin}/codex")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.codex"), "NOT CHECKED")

    def test_a_folder_that_is_empty_never_passes_by_the_default_folder(self):
        self.link_all(f"{self.home}/.codex/skills")
        self.fake("codex", "#!/bin/sh\nexit 3\n")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "skills.codex"), "NOT CHECKED")


class Hooks(Base):
    def wire(self, h, command):
        return {"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": command}]}]}}

    def test_a_command_with_a_resolved_path_that_is_ours_passes(self):
        self.write(f"{self.claude}/hooks/guard.py", "")
        os.unlink(f"{self.claude}/hooks/guard.py")
        os.symlink(f"{self.repo}/harness/guard.py", f"{self.claude}/hooks/guard.py")
        self.settings(self.wire("guard", 'python3 -I "$HOME/.claude/hooks/guard.py"'))
        _, c = self.doctor()
        self.assertEqual(self.status(c, "hooks.guard"), "OK")
        self.assertEqual(self.status(c, "hooks.merge_gate"), "NOT CHECKED")

    def test_the_example_command_with_another_config_folder_fails(self):
        other = os.path.join(self.tmp, "cfg")
        os.makedirs(other)
        self.write(f"{other}/hooks/guard.py", "")
        self.settings(self.wire("guard", 'python3 -I "$HOME/.claude/hooks/guard.py"'), other)
        _, c = self.doctor("--claude-dir", other, "--home", self.tmp + "/emptyhome") if os.makedirs(self.tmp + "/emptyhome") is None else (None, None)
        self.assertEqual(self.status(c, "hooks.guard"), "FAIL")
        self.assertIn("does not exist", c["hooks.guard"]["summary"])

    def test_a_user_hook_with_a_similar_name_counts_for_neither_side(self):
        self.write(f"{self.claude}/hooks/git-guard.py", "")
        self.settings(self.wire("guard", f"python3 {self.claude}/hooks/git-guard.py"))
        _, c = self.doctor()
        self.assertEqual(self.status(c, "hooks.guard"), "NOT CHECKED")
        os.symlink(f"{self.repo}/harness/guard.py", f"{self.claude}/hooks/guard.py")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "hooks.guard"), "FAIL")
        self.assertIn("no hook command calls it", c["hooks.guard"]["summary"])

    def test_a_file_that_is_not_ours_at_the_called_path_fails(self):
        self.write(f"{self.claude}/hooks/guard.py", "# mine")
        self.settings(self.wire("guard", f"python3 {self.claude}/hooks/guard.py"))
        _, c = self.doctor()
        self.assertIn("is not", c["hooks.guard"]["summary"])
        self.assertEqual(self.status(c, "hooks.guard"), "FAIL")

    def test_the_same_file_by_another_path_is_ours(self):
        os.makedirs(f"{self.claude}/hooks")
        os.link(f"{self.repo}/harness/guard.py", f"{self.claude}/hooks/guard.py")
        self.settings(self.wire("guard", f"python3 {self.claude}/hooks/guard.py"))
        _, c = self.doctor()
        self.assertEqual(self.status(c, "hooks.guard"), "OK")

    def test_disable_all_hooks_is_fail(self):
        self.settings({"disableAllHooks": True})
        data, c = self.doctor()
        self.assertEqual(self.status(c, "hooks"), "FAIL")
        self.assertEqual(data["exit"], 1)

    def test_prompt_log_is_optional(self):
        os.makedirs(f"{self.claude}/hooks")
        os.symlink(f"{self.repo}/harness/prompt_log.py", f"{self.claude}/hooks/prompt_log.py")
        self.settings({"hooks": {}})
        _, c = self.doctor()
        self.assertEqual(self.status(c, "hooks.prompt_log"), "NOT CHECKED")


class Project(Base):
    def setUp(self):
        super().setUp()
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(self.proj)
        self.healthy()
        self.settings({"skillOverrides": {"ship-local": "off", "brainstorm": "off", "quiet": "user-invocable-only"}})

    def test_a_citation_through_an_import_chain_is_found(self):
        self.write(f"{self.proj}/CLAUDE.md", "# Rules\nSee @docs/delivery.md\n")
        self.write(f"{self.proj}/docs/delivery.md", "Step 2\nUse `brainstorm` first.\n")
        data, c = self.doctor(project=self.proj)
        row = c["project.brainstorm"]
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("docs/delivery.md:2", row["summary"])
        self.assertIn("CLAUDE.md", row["summary"])  # the files read are shown
        self.assertEqual(data["exit"], 1)

    def test_a_markdown_link_and_a_backtick_slash_name(self):
        self.write(f"{self.proj}/CLAUDE.md", "Read [the standard](docs/p.md).\n")
        self.write(f"{self.proj}/docs/p.md", "Run `/quiet` before.\n")
        _, c = self.doctor(project=self.proj)
        self.assertEqual(self.status(c, "project.quiet"), "FAIL")

    def test_local_and_rules_files_are_read(self):
        self.write(f"{self.proj}/CLAUDE.local.md", "Use `brainstorm`.\n")
        _, c = self.doctor(project=self.proj)
        self.assertIn("CLAUDE.local.md:1", c["project.brainstorm"]["summary"])
        os.unlink(f"{self.proj}/CLAUDE.local.md")
        self.write(f"{self.proj}/.claude/rules/a.md", "Call $SKILLS_DIR/quiet/scripts/x.py\n")
        _, c = self.doctor(project=self.proj)
        self.assertEqual(self.status(c, "project.quiet"), "FAIL")

    def test_the_limit_of_files_is_said_and_home_is_the_one_asked(self):
        self.write(f"{self.proj}/CLAUDE.md", "Read `~/notes.md`.\n")
        self.write(f"{self.home}/notes.md", "Use `brainstorm`.\n")
        _, c = self.doctor(project=self.proj)
        self.assertEqual(self.status(c, "project.brainstorm"), "FAIL")
        self.write(f"{self.proj}/CLAUDE.md", "".join(f"`d{i}.md` " for i in range(70)))
        for i in range(70):
            self.write(f"{self.proj}/d{i}.md", "text\n")
        _, c = self.doctor(project=self.proj)
        self.assertEqual(self.status(c, "project"), "NOT CHECKED")

    def test_no_citation_passes_and_names_the_files(self):
        self.write(f"{self.proj}/CLAUDE.md", "The brainstorm of the team is plain text.\n")
        _, c = self.doctor(project=self.proj)
        self.assertEqual(self.status(c, "project"), "OK")
        self.assertIn("CLAUDE.md", c["project"]["summary"])


class Tools(Base):
    def test_absent_is_not_checked_with_the_install_line_present_shows_the_version(self):
        self.healthy()
        data, c = self.doctor()
        row = c["tools.lizard"]
        self.assertEqual(row["status"], "NOT CHECKED")
        self.assertIn("complexity ratchet", row["summary"])
        self.assertIn("lizard==1.26.1", row["fix"])
        self.fake("lizard", "#!/bin/sh\necho 'lizard 1.17.10'\n")
        _, c = self.doctor()
        self.assertIn("1.17.10", c["tools.lizard"]["summary"])
        self.assertEqual(data["exit"], 0, [x for x in data["checks"] if x["status"] == "FAIL"])

    def test_strict_makes_an_absent_tool_fail(self):
        self.healthy()
        data, c = self.doctor("--strict-tools")
        self.assertEqual(self.status(c, "tools.vale"), "FAIL")
        self.assertEqual(data["exit"], 1)

    def test_every_tool_has_an_install_line_that_names_it(self):
        mod = load_doctor()
        self.assertGreaterEqual(len(mod.TOOLS), 25)
        for name, bins, skills, gate, install in mod.TOOLS:
            self.assertTrue(install.strip() and gate.strip() and skills.strip(), name)
            self.assertTrue(any(w in install for w in (name, bins[0], "github.com", "apt install")), (name, install))
            self.assertNotIn("core/", install, name)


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

    def test_other_branch_and_modified_tracked_file_fail_untracked_does_not(self):
        sh("git", "switch", "-q", "-c", "work", cwd=self.repo)
        self.write(f"{self.repo}/untracked.txt", "x")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "repo.branch"), "FAIL")
        self.assertNotIn("repo.clean", c)
        self.write(f"{self.repo}/core/work/ship/SKILL.md", "changed")
        _, c = self.doctor()
        self.assertEqual(self.status(c, "repo.clean"), "FAIL")

    def test_an_unreachable_origin_is_not_checked(self):
        sh("git", "remote", "set-url", "origin", f"{self.tmp}/gone.git", cwd=self.repo)
        _, c = self.doctor()
        self.assertEqual(self.status(c, "repo.main"), "NOT CHECKED")


class Call(Base):
    OURS = "Base directory\n# ship\n\nThe text that only ship carries in its body."

    def test_our_text_passes_even_when_a_marker_has_quotes(self):
        self.claude_fake()
        _, c = self.doctor("--call", "ship", env={"FAKE_CALL": self.OURS})
        self.assertEqual(self.status(c, "call.ship"), "OK")
        self.write(f"{self.repo}/core/work/ship/SKILL.md", '---\nname: ship\ndescription: x\n---\n\n# ship\n\nSay "hello" when you start, then stop.\n')
        _, c = self.doctor("--call", "ship", env={"FAKE_CALL": '# ship\nSay "hello" when you start, then stop.'})
        self.assertEqual(self.status(c, "call.ship"), "OK")

    def test_refusal_and_foreign_text_fail(self):
        self.claude_fake()
        _, c = self.doctor("--call", "ship", env={"FAKE_CALL": "Nothing started. A custom /ship isn't loaded, because Claude Code has a built-in command of that name"})
        self.assertIn("did not load our text", c["call.ship"]["summary"])
        _, c = self.doctor("--call", "ship", env={"FAKE_CALL": "# ship\nSomething else entirely"})
        self.assertIn("not the one of", c["call.ship"]["summary"])

    def test_never_called_by_default(self):
        self.healthy()
        _, c = self.doctor()
        self.assertFalse(any(k.startswith("call.") for k in c))
        self.assertFalse(any("Call the Skill tool" in " ".join(x["args"]) for x in self.logged()))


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

    def test_root_refuses_a_settings_link_that_leaves_it(self):
        root = os.path.join(self.tmp, "root")
        outside = os.path.join(self.tmp, "outside.json")
        self.write(outside, "{}")
        os.makedirs(f"{root}/.claude")
        os.symlink(outside, f"{root}/.claude/settings.json")
        rc, _, err = self.run_override(f"{root}/.claude/settings.json", "--confirm", "--root", root)
        self.assertEqual(rc, 2)
        self.assertIn("outside --root", err)
        self.assertIn(outside, err)
        self.assertEqual(read(outside), "{}")

    def test_a_new_settings_file_is_private(self):
        p = f"{self.claude}/settings.json"
        os.chmod(self.claude, 0o755)
        self.assertEqual(self.run_override(p, "--confirm")[0], 0)
        self.assertEqual(os.stat(p).st_mode & 0o777, 0o600)

    def test_broken_settings_is_refused_with_the_line(self):
        p = f"{self.claude}/settings.json"
        self.write(p, "{broken")
        rc, _, err = self.run_override(p, "--confirm")
        self.assertEqual(rc, 2)
        self.assertIn('"ship-local": "off"', err)
        self.assertEqual(read(p), "{broken")


class Installer(unittest.TestCase):
    def test_dry_run_shows_the_settings_line_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as w:
            r = subprocess.run(["bash", os.path.join(REPO, "install", "install.sh"), "--dry-run", "--root", w, "--tool", "claude-code"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('"skillOverrides": {"ship-local": "off"}', r.stdout)
            self.assertEqual(os.listdir(w), [])

    def test_a_settings_link_out_of_root_is_refused_before_any_link(self):
        with tempfile.TemporaryDirectory() as w:
            os.makedirs(f"{w}/root/.claude")
            os.makedirs(f"{w}/out")
            os.symlink(f"{w}/out/s.json", f"{w}/root/.claude/settings.json")
            r = subprocess.run(["bash", os.path.join(REPO, "install", "install.sh"), "--root", f"{w}/root", "--tool", "claude-code", "--confirm"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertIn("outside --root", r.stderr)
            self.assertEqual(os.listdir(f"{w}/out"), [])
            self.assertFalse(os.path.exists(f"{w}/root/.claude/skills"))

    def test_broken_settings_installs_nothing(self):
        with tempfile.TemporaryDirectory() as w:
            os.makedirs(f"{w}/.claude")
            with open(f"{w}/.claude/settings.json", "w") as f:
                f.write("{broken")
            before = tree(w)
            r = subprocess.run(["bash", os.path.join(REPO, "install", "install.sh"), "--root", w, "--hooks", "--confirm"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertEqual(tree(w), before)

    def test_a_prefixed_install_leaves_the_settings_alone(self):
        with tempfile.TemporaryDirectory() as w:
            r = subprocess.run(["bash", os.path.join(REPO, "install", "install.sh"), "--root", w, "--tool", "claude-code", "--prefix", "sk-", "--confirm"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse(os.path.exists(f"{w}/.claude/settings.json"))  # /sk-ship meets no built-in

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
