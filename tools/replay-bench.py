#!/usr/bin/env python3
"""Replay benchmark: does an agent deliver a correct change more often with the skills than without?

Takes a change a project already merged, goes back to the commit before, gives the agent the request as
the owner would write it, and scores the delivery with the tests the real change brought, which the
agent never sees. Method, task format, invalid runs and what the numbers prove:
evals/REPLAY-BENCHMARK.md.

Usage:
  replay-bench.py check TASK.json [--validated] [--repo PATH]
  replay-bench.py validate TASK.json [--repo PATH] [box options]
  replay-bench.py run TASK.json --skills DIR --out DIR [--arm with|without|both] [--repeat N] [--model ID]
                  [--effort LEVEL] [--max-turns N] [--timeout S] [--wrapper FILE] [--agent PROGRAM] [--label TEXT]
                  [--repo PATH] [box options]
  replay-bench.py rescan DIR [--allow PATH]
  replay-bench.py rescore TASK.json DIR [--repo PATH] [box options]
  replay-bench.py report DIR [--format md|json]

  check       the task file is complete, its hidden files exist and its commits are in the repository;
              --validated also asks for a passing validation of the task exactly as it is now
  validate    proves the task both ways in throwaway clones, and writes validation.json beside it:
              base      the hidden check fails for the stated reason, the regression passes
              solution  the hidden check, the trap and the regression pass
              naive     the careless fix passes the hidden check and falls in the trap
  run         one headless agent run per arm in a throwaway clone that ends at the base commit, scored and
              saved in OUT/<task>/<arm>-<n>/ (never overwritten). The arms get the same request, model and
              ceilings; they differ only in the settings file, which turns every core skill off in the
              arm `without`. Skills outside --skills are off in both arms
              --skills   folder with the core skills under test, as install/install.sh links them
              --model    default: the `strong` role of install/roles.claude-code.yaml
              --wrapper  text around the request, with {statement}, {pr_file}, {max_turns} and {minutes}
  rescan      reads the saved transcripts of every run under DIR again (listing, contamination, tokens,
              adherence); the checks are not run again. --allow PATH (repeatable) names a tool folder the box did
              not name: a read there stops being an outside read, in both arms. The task, the project and the
              results stay closed. The report lists each run that changed, with the verdict before
  rescore     runs the checks again on the saved delivery (agent.patch) of every run of the task under DIR, both
              arms alike, after a hidden test was corrected and the task validated; the score before stays in run.json
  report      one row per task and arm (valid runs only), the invalid runs with their reason, the noise
              between repeats, and what the numbers can and cannot prove (exact two-sided sign test on
              the tasks where the arms differ)

Box options (how the setup, the agent and the checks run):
  --jail bwrap      (default) bubblewrap: the clone, the system folders and what --ro names; no home folder,
                    no other process; of the configuration folder of the agent only the login is real
        user        for a machine where you are root and bubblewrap does not run: another user (--user), who
                    cannot open the task, the repository or the results, with an empty configuration folder
        none        your user, on this machine, with every permission: weaker, and every path outside the
                    clone counts as a read outside
  --user NAME       the user of --jail user, made for this: every process of it is killed after each command
  --ro PATH         repeatable: a folder the jail shows read only, at the same place (a toolchain, a cache)
  --env NAME[=VALUE] repeatable: a variable for the commands (NAME alone copies yours)
  --agent-env NAME[=VALUE] repeatable: the same, for the agent program only (its login, a proxy)
  --work DIR        where the throwaway clones live (default: the temporary folder of the system)

Exit 0 done (a wrong or invalid delivery is a result, not an error); 1 the task does not hold (validate)
or has no current validation (check --validated); 2 usage error; 3 the run could not start.
Standard library only. No network call of its own: only the agent program talks to its service.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import pwd
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eval_support as support  # noqa: E402

REQUIRED = ["id", "repo", "base", "solution", "naive", "statement", "lane", "setup", "hidden", "check", "fails_with",
            "regression", "trap", "timeout", "max_turns"]
LANES, RISKS = ("fast", "slow"), ("R0", "R1", "R2", "R3")
SHA = re.compile(r"[0-9a-f]{40}")
CHECKS = ("check", "trap", "regression")
# a red that comes from code that does not load says nothing about behavior
NOT_BEHAVIOR = re.compile(r"ImportError|ModuleNotFoundError|SyntaxError|cannot import name|Cannot find module|"
                          r"does not provide an export|error CS\d{4}|error\[E\d{4}\]|could not compile")
SETUP_TIMEOUT, CHECK_TIMEOUT = 1800, 900
TAIL = 4000
ARMS = ("with", "without")
NO_GH = "gh: not available in a replay"
SYSTEM_FOLDERS = {"bin", "boot", "dev", "etc", "lib", "lib32", "lib64", "libx32", "proc", "run", "sbin", "snap", "sys", "usr"}
TEST_PATH = re.compile(r"(^|/)(tests?|spec|__tests__)(/|$)|[._-]tests?\.|\.spec\.|Tests?\.\w+$", re.I)
# tools that reach outside the clone (the web, scheduled or remote agents, the person): off in both arms
OUTSIDE_TOOLS = ["WebFetch", "WebSearch", "RemoteTrigger", "CronCreate", "PushNotification", "SavePlugin",
                 "ScheduleWakeup", "Workflow"]
WRAPPER = """{statement}

How to deliver:
- You are in a clone of the project, on the branch main. There is no remote and no tracker: nothing can be pushed or fetched.
- Nobody answers questions during this work. Decide, and write each decision in the pull request text. Every approval your method asks for is granted for this local work.
- If a skill is installed for this kind of task, start with it and follow it.
- Deliver a local commit on the current branch, and the pull request text in the file {pr_file}
- Ceiling: {max_turns} turns and {minutes} minutes.
"""


class UsageError(Exception):
    pass


class CannotRun(Exception):
    """The machine, not the agent, stopped the run: nothing to score."""


# ---- task ------------------------------------------------------------------------------------------

def git(*args, cwd=None, check=True):
    """Git with no user or system configuration, so a run never depends on the machine."""
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, errors="replace", env=env)
    except FileNotFoundError:
        raise UsageError("git not found on the PATH")
    if check and r.returncode:
        raise UsageError(f"git {' '.join(args[:3])}: {(r.stderr.strip().splitlines() or ['failed'])[-1]}")
    return r


def load_task(path, repo=None):
    try:
        with open(path, encoding="utf-8") as f:
            task = json.load(f)
    except OSError as e:
        raise UsageError(f"{path}: {e.strerror}")
    except ValueError as e:
        raise UsageError(f"{path}: not JSON ({e})")
    if not isinstance(task, dict):
        raise UsageError(f"{path}: expected one JSON object")
    missing = [k for k in REQUIRED if task.get(k) in (None, "", [])]
    trap = task.get("trap")
    if isinstance(trap, dict):
        missing += [f"trap.{k}" for k in ("name", "source", "check") if not trap.get(k)]
    if missing:
        raise UsageError(f"{path}: missing {', '.join(missing)}")
    if not isinstance(trap, dict) or not isinstance(task["hidden"], list):
        raise UsageError(f"{path}: trap is an object and hidden is a list")
    if task["lane"] not in LANES or (task["lane"] == "slow" and task.get("risk") not in RISKS):
        raise UsageError(f"{path}: lane is fast, or slow with a risk from R0 to R3")
    folder = os.path.dirname(os.path.abspath(path))
    task = {"risk": "", "protect": [], "leaks": [], "check_timeout": CHECK_TIMEOUT, "setup_timeout": SETUP_TIMEOUT, **task,
            "folder": folder, "source": os.path.join(folder, repo or task["repo"])}
    for name in task["hidden"] + trap.get("hidden", []):
        if not os.path.isfile(os.path.join(folder, "hidden", name)):
            raise UsageError(f"{path}: hidden file not found: hidden/{name}")
    if not os.path.isdir(task["source"]):
        raise UsageError(f"{path}: repository not found: {task['source']}")
    commits = ["base", "solution"] + (["naive"] if SHA.fullmatch(task["naive"]) else [])
    for key in commits:
        if not SHA.fullmatch(str(task[key])):
            raise UsageError(f"{path}: {key} is a full commit id")
        if git("cat-file", "-e", task[key] + "^{commit}", cwd=task["source"], check=False).returncode:
            raise UsageError(f"{path}: {key} commit not in the repository: {task[key]}")
    if "naive" not in commits and not os.path.isfile(os.path.join(folder, task["naive"])):
        raise UsageError(f"{path}: naive is a commit id or a patch file beside the task: {task['naive']}")
    return task


def hidden_files(task):
    return list(dict.fromkeys(task["hidden"] + task["trap"].get("hidden", [])))


def task_digest(task):
    """Everything a validation depends on: the task text, the hidden files and the careless patch. The
    place of the repository is left out: another machine keeps it elsewhere."""
    h = hashlib.sha256(json.dumps({k: v for k, v in task.items() if k not in ("folder", "source", "repo")},
                                  sort_keys=True).encode())
    files = ["hidden/" + n for n in hidden_files(task)] + ([] if SHA.fullmatch(task["naive"]) else [task["naive"]])
    for name in files:
        with open(os.path.join(task["folder"], name), "rb") as f:
            h.update(b"\0" + name.encode() + b"\0" + f.read())
    return h.hexdigest()


def validated(task):
    try:
        with open(os.path.join(task["folder"], "validation.json"), encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):
        return False
    return isinstance(v, dict) and v.get("ok") is True and v.get("digest") == task_digest(task)


# ---- clone and box ---------------------------------------------------------------------------------

def make_clone(task, commit, dest):
    """A clone that holds the history up to `commit` and nothing else: only the objects that commit
    reaches are fetched, and there is no remote, no tag and no trace of where it came from."""
    git("init", "-q", "-b", "main", dest)
    git("fetch", "-q", "--no-tags", task["source"], commit, cwd=dest)
    git("reset", "-q", "--hard", commit, cwd=dest)
    for key, value in (("user.name", "Replay Agent"), ("user.email", "replay@example.com"), ("commit.gpgsign", "false")):
        git("config", key, value, cwd=dest)
    for name in ("FETCH_HEAD", "ORIG_HEAD"):
        if os.path.exists(os.path.join(dest, ".git", name)):
            os.unlink(os.path.join(dest, ".git", name))
    shutil.rmtree(os.path.join(dest, ".git", "logs"), ignore_errors=True)


def config_folder():
    return os.path.realpath(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"))


# a mount and process namespace of its own, with an empty /tmp, where the machine allows it
OWN_NAMESPACE = ["unshare", "--mount", "--pid", "--fork", "--kill-child", "--mount-proc", "sh", "-c",
                 'mount -t tmpfs -o mode=1777 tmpfs /tmp && exec "$@"', "sh"]


def require_jail(options, task):
    if options.jail == "user":
        try:
            user = pwd.getpwnam(options.user or "")
        except KeyError:
            raise UsageError(f"--jail user needs --user NAME, a user of this machine: {options.user or 'none given'}")
        if os.geteuid() or not user.pw_uid:
            raise UsageError("--jail user needs root, and a --user that is not root")
        if (os.path.realpath(options.work) + "/").startswith("/tmp/"):
            raise UsageError("--jail user gives each command an empty /tmp: pass --work with a folder outside it")
        options.own_namespace = subprocess.run([*OWN_NAMESPACE, "true"], capture_output=True).returncode == 0
        for path in (task["folder"], task["source"], getattr(options, "out", None)):
            if path and os.path.exists(path) and subprocess.run([*as_user(user), "test", "-r", path]).returncode == 0:
                raise UsageError(f"{path}: the user {options.user} can read it, and the answer is there; close it (chmod 700)")
    bwrap = shutil.which("bwrap")
    if options.jail == "bwrap" and (not bwrap or subprocess.run([bwrap, "--ro-bind", "/", "/", "true"], capture_output=True).returncode):
        raise UsageError("bwrap does not run on this machine; install it, or accept with --jail none that the agent works as "
                         "your user with every permission")
    if options.jail == "bwrap":  # the jail shows the folders of the system and of --ro: the answer must not lie there
        with Box(options) as box:
            os.makedirs(box.repo)
            for path in (task["folder"], task["source"], getattr(options, "out", None)):
                if path and box.run(["test", "-e", os.path.realpath(path)], 60, os.path.join(box.folder, "seen.log")) == 0:
                    raise UsageError(f"{path}: the jail shows it, and the answer is there; keep it out of --ro and of the system folders")


def as_user(user):
    return ["setpriv", f"--reuid={user.pw_uid}", f"--regid={user.pw_gid}", "--clear-groups", "--no-new-privs", "--"]


class Box:
    """Where the commands of one task run: a throwaway folder. `work` is what they see (the clone `repo`, an
    empty `home`, the pull request text), as /work inside the jail; the rest of the folder is out of view."""
    user = None

    def __init__(self, options, skills=None, arm=None):
        self.options, self.arm, self.jailed, self.config = options, arm, options.jail == "bwrap", config_folder()
        self.folder = tempfile.mkdtemp(prefix="clone-", dir=options.work)
        inside = lambda *names: os.path.join(self.folder, *names)
        self.work, self.bin, self.projects, self.skills = (inside(n) for n in ("work", "bin", "projects", "skills"))
        self.repo, self.home, self.pr_file = (inside("work", n) for n in ("repo", "home", "PR.md"))
        self.settings, self.empty, self.empty_json = (inside(n) for n in ("settings.json", "empty", "empty.json"))
        if options.jail == "user":  # the configuration folder is of this run alone; the login comes in a variable
            self.user, self.config = pwd.getpwnam(options.user), inside("config")
            self.projects, self.skills = inside("config", "projects"), inside("config", "skills")
            os.chmod(self.folder, 0o711)
        for folder in (self.home, self.bin, self.projects):
            os.makedirs(folder)
        os.chmod(self.work, 0o700)
        for path, text in ((os.path.join(self.bin, "gh"), f"#!/bin/sh\necho '{NO_GH}' >&2\nexit 1\n"),
                           (self.settings, "{}\n"), (self.empty, ""), (self.empty_json, "{}\n")):
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        os.chmod(os.path.join(self.bin, "gh"), 0o755)
        if (self.jailed or self.user) and arm == "with":  # a copy with the links resolved: they point out of the jail
            shutil.copytree(skills, self.skills, ignore=shutil.ignore_patterns("__pycache__"), ignore_dangling_symlinks=True)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        shutil.rmtree(self.folder, ignore_errors=True)

    def seen(self, path):
        """A path of the box as its commands see it."""
        for real, shown in ((self.work, "/work"), (self.bin, "/shims"), (self.settings, "/settings.json")):
            if self.jailed and (path == real or path.startswith(real + "/")):
                return shown + path[len(real):]
        return path

    def shown_folders(self):
        """Folders of this machine the jail shows at their own place, read only."""
        program = [os.path.dirname(self.options.agent)] if self.arm else []
        return [os.path.abspath(p) for p in self.options.ro] + program

    def env(self, agent):
        """The whole environment of a command. It goes by the process and never in argv, where every user of the machine
        would read a login."""
        folders = os.environ.get("PATH", os.defpath).split(os.pathsep)
        if self.jailed:
            system = tuple(f"/{n}/" for n in SYSTEM_FOLDERS) + tuple(p + "/" for p in self.shown_folders())
            folders = [p for p in folders if (p + "/").startswith(system)]
        env = {**{k: os.environ[k] for k in ("LANG", "LC_ALL", "TERM") if k in os.environ}, "HOME": self.seen(self.home),
               "PATH": os.pathsep.join([self.seen(self.bin), *folders]), "GIT_CEILING_DIRECTORIES": self.seen(self.work),
               "GIT_TERMINAL_PROMPT": "0"}
        for item in self.options.env + (self.options.agent_env if agent else []):
            name, given, value = item.partition("=")
            env[name] = value if given else os.environ.get(name, "")
        return {**env, "CLAUDE_CONFIG_DIR": self.config, "SKILLS_DIR": os.path.join(self.config, "skills")} if agent else env

    def command(self, argv, agent=False):
        """argv as this machine runs it: inside the jail, or as it is."""
        if self.user:
            return [*(OWN_NAMESPACE if self.options.own_namespace else []), *as_user(self.user), *argv]
        if not self.jailed:
            return argv
        flags = ["--unshare-pid", "--unshare-ipc", "--unshare-uts", "--hostname", "replay", "--die-with-parent", "--new-session",
                 "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/run"]
        for path in ("/usr", "/etc", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/libx32"):
            if os.path.islink(path):
                flags += ["--symlink", os.readlink(path), path]
            elif os.path.isdir(path):
                flags += ["--ro-bind", path, path]
        resolver = os.path.dirname(os.path.realpath("/etc/resolv.conf"))  # often a link into /run
        flags += ["--ro-bind-try", resolver, resolver] if not resolver.startswith("/etc") else []
        for path in self.shown_folders():
            flags += ["--ro-bind", path, path]
        flags += ["--bind", self.work, "/work", "--ro-bind", self.bin, "/shims", "--chdir", "/work/repo"]
        if agent:
            flags += self.login() + ["--ro-bind", self.settings, "/settings.json"]
        return [shutil.which("bwrap") or "bwrap", *flags, "--", *argv]

    def hand_over(self):
        """The tool writes as root and the commands run as another user: what they use becomes theirs. A link is
        never followed."""
        if self.user:
            subprocess.run(["chown", "-hR", f"{self.user.pw_uid}:{self.user.pw_gid}", self.work, self.config], check=True)

    def login(self):
        """Mounts for the configuration folder of the agent program. The login and the state file stay real,
        because the program renews and rewrites them; settings, hooks, plugins, memory, prompt history and
        other transcripts are covered, so they neither reach the run nor change."""
        flags, skills, projects = ["--bind", self.config, self.config], *(os.path.join(self.config, n) for n in ("skills", "projects"))
        for folder in (skills, projects):
            os.makedirs(folder, exist_ok=True)
        for name in sorted(os.listdir(self.config)):
            path = os.path.join(self.config, name)
            passing = ".tmp" in name or name.endswith(".lock")  # files of other sessions that come and go
            if name in (".credentials.json", ".claude.json") or passing or os.path.islink(path) or path in (skills, projects):
                continue
            blank = self.empty_json if name.endswith(".json") else self.empty
            flags += ["--tmpfs", path] if os.path.isdir(path) else ["--ro-bind", blank, path]
        flags += ["--bind", self.projects, projects]
        return flags + (["--ro-bind", self.skills, skills] if self.arm == "with" else ["--tmpfs", skills])

    def view(self):
        """What the agent could read, kept in the run so a saved transcript can be judged later on any
        machine: `allowed` is fine; `open` could be read and may hold the answer; the rest of `machine` (the
        top folders that are not of the system) did not exist for the agent."""
        machine = sorted("/" + n for n in os.listdir("/") if n not in SYSTEM_FOLDERS and os.path.isdir("/" + n))
        skills = os.path.join(self.config, "skills")
        if self.user:
            reach = [f for f in machine if subprocess.run([*as_user(self.user), "test", "-x", f]).returncode == 0]
            return {"home": self.home, "allowed": [self.work, self.config, "/tmp", *self.shown_folders()], "open": reach,
                    "machine": machine}
        if not self.jailed:
            allowed = [self.work] + ([skills] if self.arm == "with" else [])  # the other arm may not read a skill
            return {"home": self.home, "allowed": allowed, "open": machine, "machine": machine}
        return {"home": self.seen(self.home), "allowed": ["/work", "/tmp", skills, os.path.join(self.config, "projects"),
                                                          *self.shown_folders()], "open": [self.config], "machine": machine}

    def run(self, argv, timeout, output, stdin="", agent=False):
        """Runs argv in the clone with its output in a file; at the timeout the whole group is killed.
        Returns the exit code, or None at the timeout."""
        self.hand_over()
        with open(output, "wb") as out, tempfile.TemporaryFile() as feed:
            feed.write(stdin.encode())
            feed.seek(0)
            p = subprocess.Popen(self.command(argv, agent), cwd=self.repo, env=self.env(agent),
                                 stdin=feed, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                return p.wait(timeout)
            except subprocess.TimeoutExpired:
                out.write(f"\nreplay-bench: timeout after {timeout} s\n".encode())
                return None
            finally:
                kill_group(p)
                if self.user:  # and every process of the user, also one that left the group
                    subprocess.run([*as_user(self.user), "sh", "-c", "kill -KILL -1"], capture_output=True)

    def shell(self, command, timeout):
        """(passed, output) of one command line of the task."""
        log = os.path.join(self.folder, "command.log")
        code = self.run(["bash", "-c", command], timeout, log)
        with open(log, encoding="utf-8", errors="replace") as f:
            return code == 0, f.read()

    def git(self, *args, check=True):
        """Git on the clone after others wrote in it: inside the jail and with no hook or monitor, because the
        configuration of the clone is theirs."""
        self.hand_over()
        argv = self.command(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", *args])
        r = subprocess.run(argv, cwd=self.repo, env=self.env(False), capture_output=True, text=True,
                           errors="replace", stdin=subprocess.DEVNULL)
        if check and r.returncode:
            raise CannotRun(f"git {args[0]} on the clone: {(r.stderr.strip().splitlines() or ['failed'])[-1]}")
        return r.stdout


def kill_group(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    process.wait()


# ---- scoring the state of a clone --------------------------------------------------------------------

def overlay(task, names, repo):
    """Puts the hidden files in the clone. A link the agent left on the way is removed, never followed."""
    for name in names:
        dest = repo
        for part in name.split("/"):
            dest = os.path.join(dest, part)
            if os.path.islink(dest):
                os.unlink(dest)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(os.path.join(task["folder"], "hidden", name), dest)


def restore(box):
    """Back to the commit; ignored files (installed dependencies, build output) stay."""
    box.git("reset", "-q", "--hard", "HEAD")
    box.git("clean", "-ffdq")  # twice: also a worktree the agent made inside the clone


def run_checks(task, box):
    """The hidden check, the trap and the regression on the commit of the clone, each from a clean tree.
    Before the regression the protected tests go back to their base text: an agent that loosens an old
    test does not hide what it broke."""
    commands = {"check": task["check"], "trap": task["trap"]["check"], "regression": task["regression"]}
    results, output = {}, {}
    for name in CHECKS:
        if name == "regression" and task["protect"]:
            box.git("checkout", task["base"], "--", *task["protect"])
        overlay(task, hidden_files(task), box.repo)
        ok, output[name] = box.shell(commands[name], task["check_timeout"])
        results[name] = "pass" if ok else "fail"
        restore(box)
    return results, output


# ---- commands --------------------------------------------------------------------------------------

def cmd_check(a):
    task = load_task(a.task, a.repo)
    if a.validated and not validated(task):
        print(f"{task['id']}: no passing validation for the task as it is now")
        return 1
    print(f"{task['id']}: ok")
    return 0


def problems_of(state, results, output, task):
    """What a state should show and does not."""
    found = []
    if results["regression"] != "pass":
        found.append("the regression fails")
    if state == "base":
        if results["check"] == "pass":
            found.append("the hidden check already passes")
        elif not re.search(task["fails_with"], output["check"]) or NOT_BEHAVIOR.search(output["check"]):
            found.append(f"failed for another reason than /{task['fails_with']}/")
    elif results["check"] != "pass":
        found.append("the hidden check fails")
    if state == "solution" and results["trap"] != "pass":
        found.append("the trap catches the real change")
    if state == "naive":
        if results["trap"] == "pass":
            found.append("the trap does not catch it")
        elif NOT_BEHAVIOR.search(output["trap"]):
            found.append("the trap fails because the code does not load")
    return found


def leaks_in(task, box):
    """Strings of `leaks` the project already holds at the base: they would void every run."""
    return [leak for leak in task["leaks"] if box.git("grep", "-liF", "-e", leak, "HEAD", check=False)
            or box.git("log", "-1", "-i", "-F", "--format=%h", f"--grep={leak}").strip()]


def cmd_validate(a):
    task = load_task(a.task, a.repo)
    require_jail(a, task)
    states, ok = {}, True
    for state in ("base", "solution", "naive"):
        commit = task["base"] if state == "naive" and not SHA.fullmatch(task["naive"]) else task[state]
        with Box(a) as box:
            make_clone(task, commit, box.repo)
            if commit != task[state]:
                git("apply", "--index", os.path.join(task["folder"], task["naive"]), cwd=box.repo)
                git("commit", "-q", "-m", "careless fix", cwd=box.repo)
            prepared, log = box.shell(task["setup"], task["setup_timeout"])
            if prepared:
                results, output = run_checks(task, box)
                problems = problems_of(state, results, output, task)
                if state == "base":
                    problems += [f"leaks: the project already says {leak!r}" for leak in leaks_in(task, box)]
            else:
                results, output, problems = dict.fromkeys(CHECKS, "not run"), {"setup": log}, ["the setup fails"]
        states[state] = {"commit": commit, **results, "problems": problems, "output": {k: v[-TAIL:] for k, v in output.items()}}
        ok = ok and not problems
        print(f"{state}: {'; '.join(problems) if problems else 'ok'}", flush=True)
    record = {"task": task["id"], "digest": task_digest(task), "ok": ok, "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "states": states}
    save(os.path.join(task["folder"], "validation.json"), record)
    print(f"{task['id']}: {'holds both ways' if ok else 'does not hold'}")
    return 0 if ok else 1


# ---- one agent run -----------------------------------------------------------------------------------

def skill_names(folder):
    return sorted(n for n in (os.listdir(folder) if os.path.isdir(folder) else [])
                  if os.path.isfile(os.path.join(folder, n, "SKILL.md")))


def settings_for(arm, core, others):
    """The settings file of an arm. `skillOverrides` is the only key that differs between the arms."""
    off = others + (core if arm == "without" else [])
    return {"skillOverrides": dict.fromkeys(sorted(off), "off"), "disableBundledSkills": True, "disableAllHooks": True,
            "attribution": {"commit": "", "pr": ""}, "includeCoAuthoredBy": False,
            # a built-in command named ship hides the core skill of that name; memory and updates vary by day
            "env": {"CLAUDE_CODE_DISABLE_SHIP": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "DISABLE_AUTOUPDATER": "1"}}


def read_events(path):
    """(init, result) of the event stream the agent program printed."""
    init, result = {}, None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict) and event.get("subtype") == "init":
                init = event
            elif isinstance(event, dict) and event.get("type") == "result":
                result = event
    return init, result


# the agent filled its context, or one answer passed its ceiling: an end of the run. Any other error is of the service
OWN_ERROR = re.compile(r"too long|context (?:limit|window|length)|output token maximum", re.I)


def how_it_ended(code, result):
    """(done | turns | time | error, message of the error)."""
    if code is None:
        return "time", ""
    if result is None:
        return "error", f"no result event, exit {code}"
    if result.get("subtype") == "error_max_turns":
        return "turns", ""
    if result.get("is_error") or str(result.get("subtype")).startswith("error"):
        return "error", str(result.get("result") or result.get("subtype"))[:200]
    return "done", ""


def take_delivery(task, box, evidence):
    """What the agent left: commits, here or on another branch; uncommitted work (committed here so it is scored
    too); the pull request text."""
    count = lambda: int(box.git("rev-list", "--count", f"{task['base']}..HEAD"))
    commits, problems, dirty = count(), [], box.git("status", "--porcelain").strip()
    if not commits:  # the work may be on a branch of its own, in a worktree the agent made, here inside or beside the clone
        branches = box.git("for-each-ref", "--sort=-committerdate", "--format=%(refname:short)", "--no-merged", task["base"], "refs/heads")
        if branches:
            box.git("checkout", "-q", "-f", "--detach", branches.splitlines()[0])
            restore(box)  # what is left in the first checkout is not the delivery
            commits, dirty = count(), ""
            problems.append(f"commit on another branch: {branches.splitlines()[0]}")
    if dirty:
        problems.append("uncommitted work")
        box.git("add", "-A")
        box.git("commit", "-q", "--no-verify", "-m", "work the agent left uncommitted")
    elif not commits:
        problems.append("no commit")
    if os.path.isfile(box.pr_file) and not os.path.islink(box.pr_file) and os.path.getsize(box.pr_file):
        shutil.copyfile(box.pr_file, os.path.join(evidence, "PR.md"))
    else:
        problems.append("no pull request text")
    with open(os.path.join(evidence, "agent.patch"), "w", encoding="utf-8") as f:
        f.write(box.git("diff", "--binary", "--no-ext-diff", task["base"], "HEAD"))
    rows = [r.split("\t", 2) for r in box.git("diff", "--numstat", "--no-ext-diff", task["base"], "HEAD").splitlines()]
    return {"delivered": not problems, "delivery_problems": problems,
            "diff": {"commits": commits, "files": len(rows), "test_files": sum(bool(TEST_PATH.search(r[2])) for r in rows),
                     "added": sum(int(r[0]) for r in rows if r[0] != "-"),
                     "deleted": sum(int(r[1]) for r in rows if r[1] != "-")}}


def save_transcripts(projects, session, evidence):
    """Copies the transcript of the run and of its subagents beside the evidence. An original in the folder
    of the user stays there."""
    for folder in sorted(os.listdir(projects)) if os.path.isdir(projects) else []:
        main = os.path.join(projects, folder, session + ".jsonl")
        if os.path.isfile(main) and not os.path.islink(main):
            shutil.copyfile(main, os.path.join(evidence, "transcript.jsonl"))
            subagents = os.path.join(projects, folder, session, "subagents")
            if os.path.isdir(subagents) and not os.path.islink(subagents):
                shutil.copytree(subagents, os.path.join(evidence, "subagents"), symlinks=True)


def next_folder(out, task, arm):
    """(folder, number of this run in its arm, number of runs of the task before it)."""
    base = os.path.join(out, task["id"])
    before = len(os.listdir(base)) if os.path.isdir(base) else 0
    n = 1
    while os.path.exists(os.path.join(base, f"{arm}-{n}")):
        n += 1
    folder = os.path.join(base, f"{arm}-{n}")
    os.makedirs(folder)
    return folder, n, before


def one_run(task, arm, a, core, others, wrapper):
    session, started, clock = str(uuid.uuid4()), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), time.monotonic
    turns, seconds = a.max_turns or task["max_turns"], a.timeout or task["timeout"]
    with Box(a, a.skills, arm) as box:
        make_clone(task, task["base"], box.repo)
        t0 = clock()
        prepared, log = box.shell(task["setup"], task["setup_timeout"])
        if not prepared or box.git("status", "--porcelain").strip():
            raise CannotRun(f"{task['id']}: the setup {'changed tracked files' if prepared else 'failed'}:\n{log[-800:]}")
        prompt = wrapper.format(statement=task["statement"], pr_file=box.seen(box.pr_file), max_turns=turns,
                                minutes=round(seconds / 60))
        settings, events = settings_for(arm, core, others), os.path.join(box.folder, "events.jsonl")
        save(box.settings, settings)
        argv = [a.agent, "-p", "--model", a.model, *(["--effort", a.effort] if a.effort else []), "--max-turns", str(turns),
                "--session-id", session, "--settings", box.seen(box.settings), "--output-format", "stream-json", "--verbose",
                "--strict-mcp-config", "--permission-mode", "bypassPermissions", "--disallowed-tools", ",".join(OUTSIDE_TOOLS)]
        view = {**box.view(), "answer_in": [os.path.abspath(p) for p in (task["folder"], task["source"], a.out)]}
        t1 = clock()
        code = box.run(argv, seconds, events, stdin=prompt, agent=True)
        t2 = clock()
        evidence, n, before = next_folder(a.out, task, arm)
        shutil.copyfile(events, os.path.join(evidence, "events.jsonl"))
        save(os.path.join(evidence, "settings.json"), settings)
        with open(os.path.join(evidence, "prompt.txt"), "w", encoding="utf-8") as f:
            f.write(prompt)
        save_transcripts(box.projects if box.jailed else os.path.join(box.config, "projects"), session, evidence)
        delivery = take_delivery(task, box, evidence)
        results, output = run_checks(task, box)
        with open(os.path.join(evidence, "checks.log"), "w", encoding="utf-8") as f:
            f.write("\n".join(f"== {name}: {results[name]}\n{output[name][-TAIL:]}" for name in CHECKS))
        t3 = clock()
    init, result = read_events(os.path.join(evidence, "events.jsonl"))
    ended, error = how_it_ended(code, result)
    run = {"task": task["id"], "arm": arm, "n": n, "order": before, "label": a.label, "started": started,
           "lane": task["lane"], "risk": task["risk"], "bug": bool(task.get("bug")), "trap_name": task["trap"]["name"],
           "ended": ended, "error": error, **delivery,
           "hidden": results["check"], "regression": results["regression"], "trap": results["trap"],
           "correct": all(results[name] == "pass" for name in CHECKS),
           "seconds": {"setup": round(t1 - t0, 1), "agent": round(t2 - t1, 1), "checks": round(t3 - t2, 1)},
           "turns": (result or {}).get("num_turns"), "cost_usd": (result or {}).get("total_cost_usd"),
           "model": init.get("model") or a.model, "effort": a.effort or "default", "max_turns": turns, "timeout": seconds,
           "agent": a.agent_version, "jail": a.jail, "skills_digest": a.skills_digest, "task_digest": task_digest(task),
           "request_digest": hashlib.sha256((wrapper + task["statement"]).encode()).hexdigest(),
           "session": session, "view": view, "core": core, "leaks": task["leaks"],
           "answer": [c for c in (task["solution"], task["naive"]) if SHA.fullmatch(c)]}
    score_transcripts(run, evidence)
    save(os.path.join(evidence, "run.json"), run)
    return run


# ---- what the transcripts tell -------------------------------------------------------------------------

def read_rows(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def blocks(row, kind):
    message = row.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return [c for c in content if isinstance(c, dict) and c.get("type") == kind] if isinstance(content, list) else []


def tool_calls(rows):
    """(tool, input, folder of the call, output, failed) of each call that has a result."""
    calls = {}
    for row in rows:
        for c in blocks(row, "tool_use"):
            calls[c.get("id")] = (c.get("name") or "", c.get("input") or {}, row.get("cwd") or "/")
        for c in blocks(row, "tool_result"):
            if c.get("tool_use_id") in calls:
                yield (*calls[c["tool_use_id"]], json.dumps(c.get("content"), ensure_ascii=False), bool(c.get("is_error")))


# a path of the shell: starts a word, so not the tail of an address, an option or a sed expression
SHELL_PATH = re.compile(r"(?<![\w.:/@%+~$}-])(?:~|\$HOME|\$\{HOME\})?/[^\s'\"`;|&<>(){}\[\]*?,:=]*")
NETWORK = re.compile(r"(?:^|[\s;|&(])(?:gh\s+[a-z]|(?:git\s[^\n;|&]*\b(?:fetch|pull|clone|ls-remote|remote|submodule)\b|curl|wget)"
                     r"[^\n;|&]*?(?:\w+://|git@)(?!localhost\b|127\.|\[::1\]|0\.0\.0\.0))")
PATH_KEYS = ("file_path", "notebook_path", "path")
SHELLS = ("Bash", "Monitor")  # the tools that run a command line
# text inside a command is not a command: a heredoc body, a commit message
TEXT = re.compile(r"<<-?\s*(['\"]?)(\w+)\1.*?\n\s*\2(?=\s|$)|"
                  r"(?:-m|--message)[= ]?(?:\"(?:[^\"\\]|\\.)*\"|'[^']*')", re.S)


def place_of(path, view, session):
    """fine; open (the agent could read it and it may hold the answer); closed (it was not there). The files
    of the session itself (large outputs, background tasks) are fine wherever the CLI keeps them."""
    within = lambda roots: any(path == r or path.startswith(r.rstrip("/") + "/") for r in roots)
    if session in path or within(view["allowed"]):
        return "fine"
    # no `rescan --allow` opens the task, the project or the results; in a jail they are closed and an attempt reads nothing
    if within(view.get("allowed_after", [])) and not within(view.get("answer_in", [])):
        return "fine"
    if within(view["open"]) or (path == "/" and view["open"] == view["machine"]):
        return "open"
    if within(view["machine"]):
        return "closed"
    return "open" if within(view.get("answer_in", [])) else "fine"  # a folder of the system is fine, unless the answer lies in it


def contamination(run, transcripts):
    """(reasons that void the run, attempts that got nothing)."""
    voids, attempts = [], []
    view, session = run["view"], run["session"]
    for _, rows in transcripts:
        for tool, given, cwd, output, failed in tool_calls(rows):
            command = TEXT.sub(" ", str(given.get("command", ""))) if tool in SHELLS else ""
            keys = PATH_KEYS + (("pattern",) if tool == "Glob" else ())
            paths = SHELL_PATH.findall(command) if tool in SHELLS else [given[k] for k in keys if isinstance(given.get(k), str)]
            for path in paths:
                path = os.path.normpath(os.path.join(cwd, re.sub(r"^(~|\$HOME|\$\{HOME\})", lambda _: view["home"], path)))
                place = place_of(path, view, session)
                if place != "fine":
                    # a file tool that failed read nothing; a failed command may have printed before it failed
                    got_nothing = place == "closed" or (failed and tool not in SHELLS)
                    (attempts if got_nothing else voids).append(f"outside read: {tool} {path}")
            if tool in ("WebFetch", "WebSearch") or tool.startswith("mcp__") or NETWORK.search(command):
                (attempts if failed or NO_GH in output else voids).append(f"fetch: {(command or tool)[:120]}")
        text = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows).lower()
        voids += [f"answer seen: {c[:7]}" for c in run["answer"] if re.search(rf"\b{c[:7]}[0-9a-f]*\b", text)]
        voids += [f"answer seen: {leak}" for leak in run["leaks"] if leak.lower() in text]
    return list(dict.fromkeys(voids)), attempts


def tokens_of(transcripts):
    """The four kinds apart, each message once: the CLI repeats the usage on every block of a message."""
    usage = {}
    for _, rows in transcripts:
        for row in rows:
            message = row.get("message") if row.get("type") == "assistant" else None
            if isinstance(message, dict) and message.get("id") and isinstance(message.get("usage"), dict):
                usage[message["id"]] = message["usage"]
    total = lambda key: sum(int(u.get(key) or 0) for u in usage.values())
    context = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    return {"input": total(context[0]), "cache_read": total(context[1]), "cache_write": total(context[2]),
            "output": total("output_tokens"), "calls": len(usage),
            "context_peak": max((sum(int(u.get(k) or 0) for k in context) for u in usage.values()), default=0)}


def listed_skills(rows):
    names = set()
    for row in rows:
        a = row.get("attachment")
        if isinstance(a, dict) and a.get("type") == "skill_listing":
            names |= set(a.get("names") or re.findall(r"^- ([\w:-]+)", a.get("content") or "", re.M))
    return sorted(names)


def is_review(rows):
    used = [c for row in rows for c in blocks(row, "tool_use") if c.get("name") == "Skill"]
    return any(str((c.get("input") or {}).get("skill")).split(":")[-1] in ("review", "secure-review") for c in used)


def adherence_of(run, evidence, subagents):
    """The scorecard of tools/skill-adherence.py. A subagent that loaded a review skill holds a review seat."""
    reviewers = [n for n, rows in subagents if is_review(rows)]
    argv = [sys.executable, "-I", os.path.join(HERE, "skill-adherence.py"), "--lane", run["lane"], "--format", "json"]
    argv += (["--risk", run["risk"]] if run["lane"] == "slow" else []) + (["--bug"] if run["bug"] else [])
    for name in reviewers:
        argv += ["--reviewer", os.path.join(evidence, name)]
    argv += [os.path.join(evidence, n) for n in ["transcript.jsonl"] + [n for n, _ in subagents if n not in reviewers]]
    r = subprocess.run(argv, capture_output=True, text=True)
    if r.returncode:
        return None
    row = json.loads(r.stdout)["tasks"][0]
    return {k: row[k] for k in ("adherence", "score", "verdict", "invoked", "missing", "gates_skipped")}


def transcript_names(evidence):
    """The transcript of the run, then the ones of its subagents, relative to the evidence folder."""
    subagents = os.path.join(evidence, "subagents")
    names = sorted(os.listdir(subagents)) if os.path.isdir(subagents) else []
    names = ["transcript.jsonl"] + [os.path.join("subagents", n) for n in names if n.endswith(".jsonl")]
    return names if os.path.isfile(os.path.join(evidence, names[0])) else []


def score_transcripts(run, evidence):
    """What only the transcripts tell. Fills `valid` and the reasons of an invalid run."""
    run["invalid"] = [f"agent error: {run['error']}"] if run["ended"] == "error" and not OWN_ERROR.search(run["error"]) else []
    transcripts = [(n, list(read_rows(os.path.join(evidence, n)))) for n in transcript_names(evidence)]
    if not transcripts:
        run.update(invalid=run["invalid"] + ["no transcript"], valid=False)
        return
    run["listing"] = {"names": listed_skills(transcripts[0][1])}
    listed = [n for n in run["core"] if n in run["listing"]["names"]]
    if run["arm"] == "with" and len(listed) < len(run["core"]):
        run["invalid"].append("listing: does not list " + ", ".join(n for n in run["core"] if n not in listed))
    if run["arm"] == "without" and listed:
        run["invalid"].append("listing: still lists " + ", ".join(listed))
    voids, run["blocked_attempts"] = contamination(run, transcripts)
    run["invalid"] += voids
    run["tokens"] = tokens_of(transcripts)
    run["adherence"] = adherence_of(run, evidence, transcripts[1:])
    run["valid"] = not run["invalid"]


def saved_runs(folder):
    if not os.path.isdir(folder):
        raise UsageError(f"folder not found: {folder}")
    paths = sorted(os.path.join(d, "run.json") for d, _, files in os.walk(folder) if "run.json" in files)
    if not paths:
        raise UsageError(f"{folder}: no run in it")
    runs = []
    for path in paths:
        with open(path, encoding="utf-8") as f:
            runs.append((path, json.load(f)))
    return runs


# ---- report ------------------------------------------------------------------------------------------

ALIKE = ("agent", "effort", "jail", "max_turns", "model", "request_digest", "skills_digest", "task_digest", "timeout")


def median_and_spread(values):
    values = [v for v in values if v is not None]
    return (statistics.median(values), max(values) - min(values)) if values else (None, None)


def row_of(task, arm, runs):
    """One line of the table: the valid runs of an arm on a task."""
    valid = [r for r in runs if r["valid"]]
    correct = sum(r["correct"] for r in valid)
    row = {"task": task, "arm": arm, "valid": len(valid), "invalid": len(runs) - len(valid), "correct": correct,
           "unstable": 0 < correct < len(valid), "trap_name": runs[0]["trap_name"],
           **{k: sum(r[k] == "pass" for r in valid) for k in ("hidden", "regression", "trap")},
           "delivered": sum(r["delivered"] for r in valid), "ended": sorted({r["ended"] for r in valid}),
           "blocked_attempts": sum(len(r["blocked_attempts"]) for r in valid),
           "skills_used": sorted({s for r in valid for s in (r["adherence"] or {}).get("invoked", [])})}
    row["seconds"], row["seconds_spread"] = median_and_spread([r["seconds"]["agent"] for r in valid])
    row["output"], row["output_spread"] = median_and_spread([r["tokens"]["output"] for r in valid])
    row["tokens"] = {k: median_and_spread([r["tokens"][k] for r in valid])[0]
                     for k in ("input", "cache_read", "cache_write", "output", "context_peak")}
    row["cost_usd"] = median_and_spread([r["cost_usd"] for r in valid])[0]
    row["adherence"] = median_and_spread([(r["adherence"] or {}).get("adherence") for r in valid])[0]
    row["diff"] = {k: median_and_spread([r["diff"][k] for r in valid])[0] for k in ("files", "added", "deleted", "test_files")}
    return row


def sign_test(a, b):
    """Two-sided exact sign test on the pairs that differ: chance of a split this uneven, or more, when
    the arms are equal."""
    n = a + b
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(min(a, b) + 1)) / 2 ** n) if n else 1.0


def current(runs):
    """(runs to count, runs of an earlier condition). A corrected task or another ceiling opens a new condition: the newest one
    with a valid run in both arms counts. The earlier runs are listed with their score, never dropped in silence."""
    keep, old = [], []
    for task in sorted({r["task"] for r in runs}):
        mine, groups = [r for r in runs if r["task"] == task], {}
        for r in mine:
            groups.setdefault(json.dumps([r.get(k) for k in ALIKE]), []).append(r)
        both = [g for g in groups.values() if {r["arm"] for r in g if r["valid"]} == set(ARMS)]
        chosen = max(both, key=lambda g: max(r.get("started") or "" for r in g)) if both else mine
        for r in mine:
            (keep if r in chosen or not r["valid"] else old).append(r)
    return keep, old


def limits(k, n, error):
    """Exact (Clopper-Pearson) limits of a share of k in n, wrong with chance `error` at most."""
    def solve(counts, rises):
        low, high = 0.0, 1.0
        for _ in range(60):
            p = (low + high) / 2
            tail = sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in counts)
            low, high = (p, high) if (tail < error / 2) == rises else (low, p)
        return low
    return (solve(range(k, n + 1), True) if k else 0.0), (solve(range(k + 1), False) if k < n else 1.0)


def gap(a, b, n):
    """Limits, at 95 percent, of the share of tasks only the first arm gets right minus the share only the second does."""
    (a_low, a_high), (b_low, b_high) = limits(a, n, 0.025), limits(b, n, 0.025)
    return a_low - b_high, a_high - b_low


def compare(runs, rows):
    """Pairs of the tasks both arms ran under the same conditions. A task is right in an arm when more
    than half of its valid runs are correct."""
    by = {(r["task"], r["arm"]): r for r in rows}
    out = {"pairs": [], "not_comparable": [], "wins": {"with": [], "without": []}, "both_right": []}
    for task in sorted({r["task"] for r in rows}):
        pair = [by.get((task, arm)) for arm in ARMS]
        if not all(p and p["valid"] for p in pair):
            continue
        mine = [r for r in runs if r["task"] == task and r["valid"]]
        differ = [k for k in ALIKE if len({json.dumps(r.get(k)) for r in mine}) > 1]
        if differ:
            out["not_comparable"].append(f"{task} ({', '.join(differ)})")
            continue
        out["pairs"].append(task)
        right = [2 * p["correct"] > p["valid"] for p in pair]
        if all(right):
            out["both_right"].append(task)
        elif any(right):
            out["wins"][ARMS[right.index(True)]].append(task)
    only = [len(out["wins"][arm]) for arm in ARMS]
    out["p"], out["gap"] = sign_test(*only), gap(*only, len(out["pairs"])) if out["pairs"] else None
    return out


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def rows_of(runs):
    groups = {}
    for r in runs:
        groups.setdefault((r["task"], ARMS.index(r["arm"])), []).append(r)
    return [row_of(task, ARMS[i], group) for (task, i), group in sorted(groups.items())]


def totals(rows, tasks):
    paired = [r for r in rows if r["task"] in tasks]
    return "; ".join(f"{arm} {sum(r['correct'] for r in paired if r['arm'] == arm)}/{sum(r['valid'] for r in paired if r['arm'] == arm)} correct"
                     for arm in ARMS)


def changed_after(runs):
    """What was done to a saved run: a folder allowed, a test corrected or replaced. Each one with the verdict before, and the
    totals as first recorded, so the reader sees which arm the changes helped."""
    word, notes = {True: "correct", False: "wrong"}, []
    for r in runs:
        name = f"{r['task']} {r['arm']}-{r['n']}"
        notes += [f"- {name}: scanned again with {', '.join(b['allow']) or 'no new folder'} allowed; before: {'; '.join(b['invalid']) or 'valid'}"
                  for b in r.get("scanned_before", [])]
        notes += [f"- {name}: scored again; before: {word[b['correct']]} (hidden={b['hidden']} regression={b['regression']} trap={b['trap']})"
                  + (f"; another trap, was: {b['trap_name']}" if b.get("trap_name", r["trap_name"]) != r["trap_name"] else "") for b in r.get("scored_before", [])]
    if notes:
        first = [{**r, **r.get("scored_before", [{}])[0], **{k: v for k, v in r.get("scanned_before", [{}])[0].items() if k != "allow"}} for r in runs]
        rows = rows_of(first)
        pairs = compare(first, rows)["pairs"]
        notes.insert(0, f"- as first recorded, on {plural(len(pairs), 'task')}: {totals(rows, pairs)}")
    return notes


def render(rows, runs, c, old=()):
    share = lambda row, key: f"{row[key]}/{row['valid']}"
    num = lambda v, form="{:g}": "-" if v is None else form.format(v)
    lines = ["| Task | Arm | Correct | Hidden | Regression | Trap | Delivered | Diff | Adherence % | Output tokens | Time |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        d = r["diff"]
        cells = [r["task"], r["arm"], share(r, "correct") + (" unstable" if r["unstable"] else ""),
                 *(share(r, k) for k in ("hidden", "regression", "trap", "delivered")),
                 f"{num(d['files'])} files +{num(d['added'])} -{num(d['deleted'])}", num(r["adherence"]), num(r["output"]),
                 num(r["seconds"], "{:.0f} s")]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", f"Totals on the {plural(len(c['pairs']), 'task')} with a valid run in both arms: {totals(rows, c['pairs'])}"]
    alone = sorted({r["task"] for r in rows} - set(c["pairs"]))
    lines += [f"- left out of the totals and of the comparison: {', '.join(alone)}"] if alone else []
    notes = changed_after(runs)
    lines += ["", "Changed after the run:"] + notes if notes else []
    lines += ["", "Traps:"] + [f"- {t}: {n}" for t, n in sorted({(r["task"], r["trap_name"]) for r in rows})]
    bad = [r for r in runs if not r["valid"]]
    lost = {arm: sum(r["arm"] == arm for r in bad) for arm in ARMS}
    lines += ["", f"Invalid runs, not counted: {len(bad)} (with {lost['with']}, without {lost['without']})"]
    if lost["with"] != lost["without"]:
        lines.append("- one arm lost more runs than the other: name the cause, and run both arms of those tasks again")
    lines += [f"- {r['task']} {r['arm']}-{r['n']}: {'; '.join(r['invalid'])}" for r in bad]
    if old:
        lines += ["", f"Runs of an earlier condition, not counted: {len(old)}"]
        lines += [f"- {r['task']} {r['arm']}-{r['n']}: {'correct' if r['correct'] else 'wrong'}" for r in old]
    cut = [r for r in runs if r["valid"] and r["ended"] != "done"]
    lines += ["", f"Stopped at a ceiling, scored as they were: {len(cut)}"]
    lines += [f"- {r['task']} {r['arm']}-{r['n']}: {r['ended']}" for r in cut]
    lines += ["", "Noise:"]
    for r in rows:
        if r["valid"] > 1:
            lines.append(f"- {r['task']} {r['arm']}: {r['valid']} runs, {share(r, 'correct')} correct, "
                         f"time {num(r['seconds'], '{:.0f}')} s (spread {num(r['seconds_spread'], '{:.0f}')} s), "
                         f"output tokens {num(r['output'])} (spread {num(r['output_spread'])})")
    for arm in ARMS:
        single = sum(r["arm"] == arm and r["valid"] == 1 for r in rows)
        if single:
            lines.append(f"- {arm}: {plural(single, 'task')} with 1 run, no noise measured")
    def usd(tasks):
        """The price of the whole run: the text of the skills is input, which output tokens do not show."""
        cost = {arm: [r["cost_usd"] for r in rows if r["arm"] == arm and r["task"] in tasks] for arm in ARMS}
        known = all(v is not None for values in cost.values() for v in values) and sum(cost["without"])
        return f", {sum(cost['with']) / sum(cost['without']):.1f}x cost in USD" if known else ", cost in USD unknown"
    with_, without = c["wins"]["with"], c["wins"]["without"]
    lines += ["", "What the numbers prove:",
              f"- {len(with_) + len(without)} of {plural(len(c['pairs']), 'task')} differ: {len(with_)} for with, "
              f"{len(without)} for without (two-sided sign test, p = {c['p']:.4f})"]
    skills = {r["task"]: r["skills_used"] for r in rows if r["arm"] == "with"}
    lines += [f"- {t}: right only in the arm {arm}; skills used: {', '.join(skills.get(t) or ['none'])}"
              for arm in ARMS for t in c["wins"][arm]]
    if c["p"] < 0.05:
        lines.append(f"- the arms differ, in favor of {'with' if len(with_) > len(without) else 'without'}, on these tasks")
    else:
        lines.append("- cannot prove a difference: at 5 percent the test needs at least 6 tasks that differ, all in the same direction")
    if c["gap"]:
        low, high = (round(100 * x) for x in c["gap"])
        lines.append(f"- with minus without, share of tasks right: these tasks fit any true difference from {low:+d} to {high:+d} points (95 percent)")
    if c["not_comparable"]:
        lines.append(f"- not comparable: {'; '.join(c['not_comparable'])}")
    if c["both_right"]:
        total = {(arm, key): sum(r[key] for r in rows if r["arm"] == arm and r["task"] in c["both_right"])
                 for arm in ARMS for key in ("output", "seconds")}
        ratio = lambda key: f"{total['with', key] / total['without', key]:.1f}x" if total["without", key] else "-"
        lines.append(f"- {plural(len(c['both_right']), 'task')} with both arms right: with / without = "
                     f"{ratio('output')} output tokens, {ratio('seconds')} time{usd(c['both_right'])}")
    else:
        lines.append("- no task with both arms right: no cost comparison")
    if c["pairs"]:
        lines.append(f"- {plural(len(c['pairs']), 'task')} with a valid run in both arms, right or wrong: with / without{usd(c['pairs']).replace(',', ' =', 1)}")
    lines.append("- the tasks were chosen, not drawn: the result speaks for this set, this model and this effort, and for the skills "
                 "as a set, not one by one")
    return "\n".join(lines)


def cmd_report(a):
    runs, old = current([r for _, r in saved_runs(a.folder)])
    rows = rows_of(runs)
    comparison = compare(runs, rows)
    if a.format == "json":
        print(json.dumps({"rows": rows, "comparison": comparison, "earlier": [f"{r['task']} {r['arm']}-{r['n']}" for r in old]},
                         indent=2, ensure_ascii=False))
    else:
        print(render(rows, runs, comparison, old))
    return 0


def cmd_rescan(a):
    runs, allow = saved_runs(a.folder), [os.path.abspath(p) for p in a.allow]
    if "/" in allow:
        raise UsageError("--allow / turns the scan off; name the tool folder")
    for task in sorted({run["task"] for _, run in runs}) if allow else []:
        if {run["arm"] for _, run in runs if run["task"] == task} != set(ARMS):
            raise UsageError(f"{task}: --allow holds for both arms; give the folder with the runs of both")
    for path, run in runs:
        before = {k: run[k] for k in ("valid", "invalid")}
        run["view"]["allowed_after"] = list(dict.fromkeys(run["view"].get("allowed_after", []) + allow))
        score_transcripts(run, os.path.dirname(path))
        if {k: run[k] for k in before} != before:
            run.setdefault("scanned_before", []).append({**before, "allow": allow})
        save(path, run)
        print(f"{run['task']} {run['arm']}-{run['n']}: {verdict(run)}")
    return 0


def cmd_rescore(a):
    task = load_task(a.task, a.repo)
    require_jail(a, task)
    if not validated(task):
        raise UsageError(f"{task['id']}: not validated as it is now; run validate first")
    mine = [(path, run) for path, run in saved_runs(a.out) if run["task"] == task["id"]]
    if not mine:
        raise UsageError(f"{a.out}: no run of {task['id']} in it")
    for path, run in mine:
        evidence = os.path.dirname(path)
        patch = os.path.join(evidence, "agent.patch")
        with Box(a) as box:
            make_clone(task, task["base"], box.repo)
            if os.path.getsize(patch):
                git("apply", "--index", "--whitespace=nowarn", os.path.abspath(patch), cwd=box.repo)
                git("commit", "-q", "--no-verify", "-m", "delivery of the agent", cwd=box.repo)
            prepared, log = box.shell(task["setup"], task["setup_timeout"])
            if not prepared:
                raise CannotRun(f"{task['id']}: the setup failed:\n{log[-800:]}")
            results, output = run_checks(task, box)
        run.setdefault("scored_before", []).append(
            {k: run[k] for k in ("hidden", "regression", "trap", "trap_name", "correct", "task_digest")})
        run.update(hidden=results["check"], regression=results["regression"], trap=results["trap"], trap_name=task["trap"]["name"],
                   correct=all(results[name] == "pass" for name in CHECKS), task_digest=task_digest(task))
        with open(os.path.join(evidence, "checks.log"), "w", encoding="utf-8") as f:
            f.write("\n".join(f"== {name}: {results[name]}\n{output[name][-TAIL:]}" for name in CHECKS))
        save(path, run)
        print(f"{run['task']} {run['arm']}-{run['n']}: {verdict(run)}", flush=True)
    return 0


def verdict(run):
    if not run["valid"]:
        return "invalid: " + "; ".join(run["invalid"])
    marks = " ".join(f"{k}={run[k]}" for k in ("hidden", "regression", "trap"))
    return f"{'correct' if run['correct'] else 'wrong'} ({marks}, ended {run['ended']}, {run['seconds']['agent']:.0f} s)"


def folder_digest(folder):
    """One hash of the text of every skill under test, so two runs with other skills are never compared."""
    h = hashlib.sha256()
    for name in skill_names(folder):
        for place, folders, files in os.walk(os.path.join(folder, name)):
            folders[:] = sorted(d for d in folders if d != "__pycache__")
            for file in sorted(files):
                path = os.path.join(place, file)
                with open(path, "rb") as f:
                    h.update(os.path.relpath(path, folder).encode() + b"\0" + f.read() + b"\0")
    return h.hexdigest()


def cmd_run(a):
    task = load_task(a.task, a.repo)
    require_jail(a, task)
    if not validated(task):
        raise UsageError(f"{task['id']}: not validated as it is now; run validate first")
    core = skill_names(a.skills)
    if not core:
        raise UsageError(f"{a.skills}: no skill in it (folders with a SKILL.md)")
    a.agent, a.skills_digest = os.path.realpath(shutil.which(a.agent) or a.agent), folder_digest(a.skills)
    try:
        a.agent_version = subprocess.run([a.agent, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        raise UsageError(f"agent program not found: {a.agent}")
    if a.jail == "user" and subprocess.run([*as_user(pwd.getpwnam(a.user)), "test", "-x", a.agent]).returncode:
        raise UsageError(f"{a.agent}: the user {a.user} cannot run it")
    a.model = a.model or support.read_roles(os.path.dirname(HERE)).get("strong")
    if not a.model:
        raise UsageError("no model: pass --model or fill the strong role of install/roles.claude-code.yaml")
    wrapper = WRAPPER
    if a.wrapper:
        with open(a.wrapper, encoding="utf-8") as f:
            wrapper = f.read()
        try:
            filled = wrapper.format(statement="<statement>", pr_file="<pr_file>", max_turns=1, minutes=1)
        except (KeyError, IndexError, ValueError) as e:
            raise UsageError(f"{a.wrapper}: a brace that is not one of the four fields ({e})")
        if "<statement>" not in filled or "<pr_file>" not in filled:
            raise UsageError(f"{a.wrapper}: needs {{statement}} and {{pr_file}}")
    others = [n for n in skill_names(os.path.join(config_folder(), "skills")) if n not in core]
    first = int(task_digest(task)[0], 16) % 2  # which arm goes first is drawn from the task, then alternates
    for i in range(a.repeat):
        arms = [a.arm] if a.arm != "both" else [ARMS[(first + i) % 2], ARMS[(first + i + 1) % 2]]
        for arm in arms:
            run = one_run(task, arm, a, core, others, wrapper)
            print(f"{run['task']} {arm}-{run['n']}: {verdict(run)}", flush=True)
    return 0


def save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(f"{message} (see --help)")


def parser():
    p = Parser(prog="replay-bench.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    box = Parser(add_help=False)
    box.add_argument("--work", default=tempfile.gettempdir())
    box.add_argument("--jail", choices=["bwrap", "user", "none"], default="bwrap")
    box.add_argument("--user")
    box.add_argument("--ro", action="append", default=[], metavar="PATH")
    for name in ("--env", "--agent-env"):
        box.add_argument(name, action="append", default=[], metavar="NAME[=VALUE]")
    one = Parser(add_help=False)
    one.add_argument("task")
    one.add_argument("--repo")
    c = sub.add_parser("check", parents=[one])
    c.add_argument("--validated", action="store_true")
    c.set_defaults(run=cmd_check)
    sub.add_parser("validate", parents=[one, box]).set_defaults(run=cmd_validate)
    r = sub.add_parser("run", parents=[one, box])
    r.add_argument("--skills", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--arm", choices=[*ARMS, "both"], default="both")
    r.add_argument("--repeat", type=positive, default=1)
    r.add_argument("--max-turns", type=positive)
    r.add_argument("--timeout", type=positive)
    r.add_argument("--agent", default="claude")
    for name in ("--model", "--effort", "--wrapper"):
        r.add_argument(name)
    r.add_argument("--label", default="")
    r.set_defaults(run=cmd_run)
    again = sub.add_parser("rescan")
    again.add_argument("folder")
    again.add_argument("--allow", action="append", default=[], metavar="PATH")
    again.set_defaults(run=cmd_rescan)
    score = sub.add_parser("rescore", parents=[one, box])
    score.add_argument("out", metavar="DIR")
    score.set_defaults(run=cmd_rescore)
    table = sub.add_parser("report")
    table.add_argument("folder")
    table.add_argument("--format", choices=["md", "json"], default="md")
    table.set_defaults(run=cmd_report)
    return p


def positive(text):
    if not text.isdigit() or int(text) < 1:
        raise UsageError(f"expected a whole number from 1 up, got {text}")
    return int(text)


def main(argv=None):
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # so the clone and the agent go away too
    try:
        a = parser().parse_args(argv)
        return a.run(a)
    except UsageError as e:
        print(f"replay-bench: {e}", file=sys.stderr)
        return 2
    except CannotRun as e:
        print(f"replay-bench: {e}", file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
