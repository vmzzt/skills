#!/usr/bin/env python3
"""heavy_run.py is the one door of heavy commands (plan-and-execute Step 5.6, ship-wave Step 4).

Real git repositories, real processes, short commands. A gate whose result would be thrown away is refused
before it starts (old base, drifted branch, uncommitted change, PR off its frozen hash); a green gate is
not repeated; the critical one goes first; a dead process frees its slot; the deadline ends the command.

Run: python3 -I core/workflow/plan-and-execute/tests/test_heavy_run.py
"""
import contextlib
import datetime as dt
import fcntl
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(SKILL, "scripts", "heavy_run.py")
WORD = "only-in-the-command"  # stands for a password typed in the command line
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.test", "GIT_CONFIG_GLOBAL": os.devnull}


def until_exists(path):
    """Shell loop that waits for a file, one minute at most: a broken script never leaves it running for good."""
    return f"i=0; while [ ! -e {path} ] && [ $i -lt 1200 ]; do i=$((i+1)); sleep 0.05; done"


def alive(pid):
    try:
        os.kill(pid, 0)
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except ProcessLookupError:
        return False
    except OSError:
        return os.path.isdir("/proc/self") is False  # no /proc: the signal was accepted, so it lives


class HeavyRun(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="heavy-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.env = dict(os.environ, SKILLS_STATE_DIR=os.path.join(self.d, "state"), **GIT_ENV)
        self.env.pop("HEAVY_RUN_SLOT", None)
        self.state = os.path.join(self.d, "state", "heavy")
        self.log = os.path.join(self.d, "log")
        self.procs = []
        self.base = "origin/main"
        self.addCleanup(self.end_all)
        self.git(self.d, "init", "-q", "--bare", "-b", "main", "origin.git")
        self.git(self.d, "clone", "-q", "origin.git", "team")
        self.commit("team", {"a.txt": "a\n", "b.txt": "b\n", ".gitignore": "*.log\n"})
        self.git("team", "push", "-q", "origin", "HEAD:main")
        self.api = self.clone("api")

    def started(self):
        """{pid: environment} of every live process born from this test, in any group or session (needs /proc)."""
        found, mark = {}, f"SKILLS_STATE_DIR={self.env.get('SKILLS_STATE_DIR')}".encode()
        for pid in filter(str.isdigit, os.listdir("/proc") if os.path.isdir("/proc/self") else ()):
            with contextlib.suppress(OSError), open(f"/proc/{pid}/environ", "rb") as f:
                env = f.read().split(b"\0")
                if mark in env:
                    found[int(pid)] = env
        return found

    def end_all(self):
        """Nothing outlives a test, also when it fails: a broken runner leaves its command behind."""
        for p in self.procs:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGKILL)
        for _ in range(3):  # a process may be starting another one
            for pid in self.started():
                with contextlib.suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
            time.sleep(0.05)
        for p in self.procs:
            p.communicate(timeout=30)

    # ---- repositories

    def path(self, name):
        return os.path.join(self.d, name)

    def git(self, repo, *a):
        r = subprocess.run(["git", "-C", self.path(repo), *a], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, f"git {a}: {r.stderr}")
        return r.stdout.strip()

    def write(self, repo, files):
        for rel, text in files.items():
            with open(os.path.join(self.path(repo), rel), "w", encoding="utf-8") as f:
                f.write(text)

    def commit(self, repo, files, msg="x"):
        self.write(repo, files)
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", msg)

    def clone(self, name):
        self.git(self.d, "clone", "-q", "origin.git", name)
        self.git(name, "checkout", "-q", "-b", f"feat/{name}")
        self.commit(name, {f"{name}.txt": "1\n"})
        return self.path(name)

    def team_pushes(self, files):
        self.commit("team", files)
        self.git("team", "push", "-q", "origin", "HEAD:main")

    def wave(self, *names):
        with open(self.path("wave.txt"), "w", encoding="utf-8") as f:
            f.write("# the wave\n" + "".join(f"{n}#1 {self.path(n)} origin/main\n" for n in names))
        return self.path("wave.txt")

    # ---- the script

    def args(self, name, cmd, repo=None, opts=()):
        return [sys.executable, "-I", SCRIPT, "run", "--name", name, "--repo", repo or self.api, "--base",
                self.base, *opts, "--", *cmd]

    def call(self, *a, cwd=None):
        r = subprocess.run([sys.executable, "-I", SCRIPT, *a], capture_output=True, text=True, env=self.env,
                           cwd=cwd or self.d, timeout=60)
        return r.returncode, r.stdout, r.stderr

    def gate(self, name, repo=None, opts=(), cmd=None):
        """Run a gate whose command writes its name in the log."""
        cmd = cmd or ["sh", "-c", f"echo {name} >> {self.log}"]
        r = subprocess.run(self.args(name, cmd, repo, opts), capture_output=True, text=True, env=self.env,
                           cwd=self.d, timeout=60)
        return r.returncode, r.stdout, r.stderr

    def bg(self, name, repo=None, opts=(), cmd=None):
        cmd = cmd or ["sh", "-c", f"echo {name} >> {self.log}"]
        p = subprocess.Popen(self.args(name, cmd, repo, opts), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, env=self.env, cwd=self.d, start_new_session=True)
        self.procs.append(p)
        return p

    def held(self, name):
        return ["sh", "-c", f"touch {self.path('on-' + name)}; {until_exists(self.path('go-' + name))}"]

    def hold(self, name, opts=()):
        """A gate that runs until its file go-<name> exists."""
        p = self.bg(name, opts=opts, cmd=self.held(name))
        self.until(lambda: os.path.exists(self.path("on-" + name)), f"{name} did not start")
        return p

    def release(self, name):
        open(self.path("go-" + name), "w").close()

    def until(self, cond, msg, limit=20):
        end = time.monotonic() + limit
        while not cond():
            self.assertLess(time.monotonic(), end, msg)
            time.sleep(0.05)

    def queued(self, *names):
        """Wait until the queue shows these gates waiting, in this order."""
        def seen():
            out = self.call("status")[1]
            return [ln.split()[2] for ln in out.splitlines() if ln.startswith("waiting ")] == list(names)
        self.until(seen, f"queue is not {names}: {self.call('status')[1]}")

    def ran(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as f:
            return f.read().split()

    def runs(self):
        with open(os.path.join(self.state, "runs.jsonl"), encoding="utf-8") as f:
            return [json.loads(ln) for ln in f]

    def assertRefused(self, res, *texts):
        code, _, err = res
        self.assertEqual(code, 3, f"the gate was not refused: {err}")
        lines = [ln for ln in err.splitlines() if "refused:" in ln]
        self.assertEqual(len(lines), 1, err)
        self.assertRegex(lines[0], r"^heavy_run: .*refused: .+; run: .+")
        for t in texts:
            self.assertIn(t, lines[0])
        return lines[0].split("; run: ", 1)[1]

    # ---- 1. the command, unchanged

    def test_the_command_runs_in_the_worktree_and_its_output_and_exit_code_pass_through(self):
        code, out, err = self.gate("suite", cmd=["sh", "-c", "pwd; echo to-err >&2; exit 7"])
        self.assertEqual((code, out), (7, os.path.realpath(self.api) + "\n"), err)
        self.assertIn("to-err", err)
        os.makedirs(os.path.join(self.api, "sub"))  # an empty folder is no change for git
        r = subprocess.run(self.args("where", ["pwd"]), capture_output=True, text=True, env=self.env,
                           cwd=os.path.join(self.api, "sub"))
        self.assertEqual(r.stdout, os.path.realpath(self.api) + "/sub\n", r.stderr)

    def test_a_command_that_reopens_its_output_or_leaves_a_child_behind_loses_nothing(self):
        start = time.monotonic()
        code, out, err = self.gate("suite", cmd=["sh", "-c", "sleep 30 & echo a; echo b > /dev/stdout; echo c; echo d | tee /dev/stderr"])
        self.assertEqual((code, out), (0, "a\nb\nc\nd\n"), err)
        self.assertIn("\nd\n", err)
        self.assertLess(time.monotonic() - start, 20, "a child left behind held the gate")

    # ---- 2. refusals

    def test_a_local_base_that_is_not_the_remote_one_is_refused_and_the_printed_command_solves_it(self):
        self.team_pushes({"other.txt": "new\n"})
        fix = self.assertRefused(self.gate("suite"), "origin/main", "fetch")
        self.assertEqual(self.ran(), [])
        self.assertEqual(subprocess.run(["sh", "-c", fix], env=self.env, capture_output=True).returncode, 0, fix)
        self.assertEqual(self.gate("suite")[0], 0)
        self.assertEqual(self.ran(), ["suite"])

    def test_a_fetch_made_just_now_does_not_hide_an_old_base(self):
        self.team_pushes({"other.txt": "new\n"})
        self.git("team", "push", "-q", "origin", "HEAD:side")
        self.git("api", "fetch", "-q", "origin", "side:refs/remotes/origin/side")  # FETCH_HEAD is of this second
        self.assertRefused(self.gate("suite"), "origin/main")
        self.assertEqual(self.ran(), [])

    def test_an_old_local_branch_as_base_is_refused(self):
        self.team_pushes({"other.txt": "new\n"})
        self.git("api", "fetch", "-q", "origin")  # origin/main is fresh, the local main is not
        self.base = "main"
        self.assertRefused(self.gate("suite"), "--base origin/main")
        self.assertEqual(self.ran(), [])

    def test_a_remote_that_cannot_be_read_is_refused_never_taken_as_fresh(self):
        self.git("api", "remote", "set-url", "origin", self.path("gone.git"))
        self.assertRefused(self.gate("suite"), "could not read origin")
        self.assertEqual(self.ran(), [])

    def test_a_branch_that_pr_drift_sends_to_update_is_refused(self):
        self.team_pushes({"api.txt": "the team wrote it too\n"})
        self.git("api", "fetch", "-q", "origin")
        self.assertRefused(self.gate("suite"), "UPDATE_NOW", "merge origin/main")
        self.assertEqual(self.ran(), [])

    def test_uncommitted_changes_are_refused_and_ignored_files_are_not(self):
        self.write("api", {"api.txt": "2\n"})
        self.assertRefused(self.gate("suite"), "api.txt", "commit")
        self.git("api", "checkout", "-q", "--", "api.txt")
        self.write("api", {"new.txt": "x\n"})
        self.assertRefused(self.gate("suite"), "new.txt")
        self.assertEqual(self.ran(), [])
        os.unlink(os.path.join(self.api, "new.txt"))
        self.write("api", {"build.log": "x\n"})
        self.assertEqual(self.gate("suite")[0], 0)

    def test_the_folder_of_the_matrix_goes_where_gate_rules_says(self):
        """deliver-task/references/gate-rules.md: never committed, so never in .gitignore (audit of 22/12)."""
        os.makedirs(os.path.join(self.api, ".agent", "matrix"))
        self.write("api", {".agent/matrix/x.md": "x\n"})
        self.assertRefused(self.gate("suite"), ".agent/", "`.agent/matrix/`", "git rev-parse --git-path info/exclude", "`.agent`, no slash")
        os.unlink(os.path.join(self.api, ".agent", "matrix", "x.md"))
        self.write("api", {"new.txt": "x\n"})
        self.assertNotIn("info/exclude", self.gate("suite")[1])

    def test_a_pr_of_the_wave_off_its_frozen_hash_is_refused(self):
        web = self.clone("web")
        w = self.wave("api", "web")
        self.assertEqual(self.call("freeze", "--wave", w)[0], 0)
        self.assertEqual(self.gate("sonar", web, ("--wave", w))[0], 0)
        self.commit("api", {"api.txt": "2\n"})
        self.assertRefused(self.gate("e2e", web, ("--wave", w)), "api#1", "freeze --wave")
        self.assertEqual(self.ran(), ["sonar"])

    def test_a_wave_that_was_never_frozen_is_refused(self):
        w = self.wave("api")
        self.assertRefused(self.gate("sonar", opts=("--wave", w)), "api#1", "freeze --wave")
        self.assertEqual(self.ran(), [])

    def test_a_base_that_moved_during_the_wait_is_fetched_and_the_gate_keeps_its_place(self):
        self.hold("first")
        late, last = self.bg("late"), None
        self.queued("late")
        last = self.bg("last")
        self.queued("late", "last")
        self.team_pushes({"other.txt": "new\n"})
        self.release("first")
        err = late.communicate(timeout=30)[1]
        last.communicate(timeout=30)
        self.assertEqual((late.returncode, self.ran()), (0, ["late", "last"]), err)
        self.assertIn("origin/main moved while it waited", err)
        self.assertEqual(self.runs()[-1]["base"], self.git("team", "rev-parse", "HEAD"))

    def test_a_base_that_touched_the_same_file_during_the_wait_is_refused(self):
        self.hold("first")
        late = self.bg("late")
        self.queued("late")
        self.team_pushes({"api.txt": "the team wrote it too\n"})
        self.release("first")
        err = late.communicate(timeout=30)[1]
        self.assertRefused((late.returncode, "", err), "UPDATE_NOW")
        self.assertEqual(self.ran(), [])

    def test_a_refusal_never_prints_a_command_that_stages_files(self):
        self.write("api", {".env": "A=1\n"})
        fix = self.assertRefused(self.gate("suite"), ".env", "only the files of this task")
        self.assertEqual(fix, f"git -C {os.path.realpath(self.api)} status --short")
        subprocess.run(["sh", "-c", fix], env=self.env, check=True, capture_output=True)
        self.assertEqual(self.git("api", "diff", "--cached", "--name-only"), "")
        w = self.wave("api")
        line = self.call("freeze", "--wave", w)[2]
        self.assertIn(os.path.realpath(self.api), line)
        self.assertIn("the owner of that worktree", line)
        self.assertNotIn("add -A", line)

    def test_a_call_from_inside_another_worktree_is_refused_with_both_paths(self):
        self.git("api", "worktree", "add", "-q", "-b", "feat/x", "side.log/x")  # ignored folder inside the repository
        inner = os.path.realpath(os.path.join(self.api, "side.log/x"))
        r = subprocess.run(self.args("suite", ["sh", "-c", f"pwd >> {self.log}"]), capture_output=True, text=True,
                           env=self.env, cwd=inner)
        self.assertEqual((r.returncode, self.ran()), (2, []), r.stderr)
        self.assertIn(inner, r.stderr)
        self.assertIn(os.path.realpath(self.api) + " ", r.stderr + " ")

    def test_where_the_script_cannot_work_it_says_how_to_run_the_command(self):
        path = "run the command directly, one at a time, and write its command, sha and exit code in the ledger"
        with open(os.path.join(SKILL, "references", "heavy-run.md"), encoding="utf-8") as f:
            self.assertIn(path, " ".join(f.read().split()))
        self.git("api", "remote", "remove", "origin")
        code, _, err = self.gate("suite")
        self.assertEqual(code, 2)
        self.assertIn(path, err)
        no_flock = "import sys, runpy; sys.modules['fcntl'] = None; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
        r = subprocess.run([sys.executable, "-c", no_flock, SCRIPT, *self.args("suite", ["true"])[3:]],
                           capture_output=True, text=True, env=self.env, cwd=self.d)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn(path, r.stderr)

    def test_a_gate_of_a_frozen_pr_without_the_wave_warns_and_another_base_is_refused(self):
        w = self.wave("api")
        self.assertNotIn("frozen", self.gate("before")[2])
        self.call("freeze", "--wave", w)
        code, _, err = self.gate("sonar")
        self.assertEqual(code, 0)
        self.assertIn(f"api#1 is frozen in the wave {os.path.realpath(w)}", err)
        self.assertIn("--wave", err)
        self.assertNotIn("is frozen in the wave", self.gate("suite", opts=("--wave", w))[2])
        self.git("team", "push", "-q", "origin", "HEAD:dev")
        self.git("api", "fetch", "-q", "origin")
        self.base = "origin/dev"
        self.assertRefused(self.gate("e2e", opts=("--wave", w)), "api#1", "origin/main", "origin/dev")

    # ---- 3. freeze and status

    def test_moving_one_pr_drops_only_its_freeze_and_names_the_gates_that_fall(self):
        web = self.clone("web")
        w = self.wave("api", "web")
        self.call("freeze", "--wave", w)
        for repo in (self.api, web):
            self.assertEqual(self.gate("sonar", repo, ("--wave", w))[0], 0)
        self.commit("api", {"api.txt": "2\n"})
        out = self.call("status", "--wave", w)[1]
        api, other = (next(ln for ln in out.splitlines() if ln.split()[:1] == [n]) for n in ("api#1", "web#1"))
        self.assertIn("moved", api)
        self.assertIn("falls: sonar", api)
        self.assertNotIn("moved", other)
        self.assertRefused(self.gate("sonar", web, ("--wave", w)), "api#1", "falls: sonar")
        code, out, err = self.call("freeze", "--wave", w)
        self.assertEqual(code, 0, err)
        self.assertIn("falls: sonar", out)
        self.assertIn("already green", self.gate("sonar", web, ("--wave", w))[2])
        self.assertNotIn("already green", self.gate("sonar", self.api, ("--wave", w))[2])
        self.assertEqual(len(self.ran()), 3)

    def test_an_amended_message_moves_the_hash_and_no_gate_falls(self):
        w = self.wave("api")
        self.call("freeze", "--wave", w)
        self.gate("sonar", opts=("--wave", w))
        self.git("api", "commit", "-q", "--amend", "-m", "better words")
        self.assertIn("falls: none", self.call("freeze", "--wave", w)[1])
        self.assertIn("already green", self.gate("sonar", opts=("--wave", w))[2])

    def test_status_shows_who_runs_who_waits_and_for_how_long(self):
        self.hold("first")
        self.bg("second")
        self.queued("second")
        self.bg("third", opts=("--priority", "critical"))
        self.queued("third", "second")
        code, out, _ = self.call("status")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"(?m)^running +first +normal +api +\d+ min")
        self.assertRegex(out, r"(?m)^waiting 1 +third +critical +api +\d+ min")
        self.assertRegex(out, r"(?m)^waiting 2 +second +normal +api +\d+ min")
        self.release("first")

    def test_an_old_wave_with_no_worktree_never_breaks_the_view_of_the_queue(self):
        self.clone("web")
        self.assertEqual(self.call("freeze", "--wave", self.wave("web"))[0], 0)
        shutil.rmtree(self.path("web"))
        self.hold("first")
        code, out, err = self.call("status")
        self.assertEqual(code, 0, err)
        self.assertRegex(out, r"(?m)^running +first")
        self.assertIn("cannot read it", out)
        self.release("first")

    def test_a_joint_proof_falls_when_any_pr_of_the_wave_moves(self):
        web = self.clone("web")
        w = self.wave("api", "web")
        joint = ("--wave", w, "--joint")
        self.call("freeze", "--wave", w)
        self.assertEqual(self.gate("e2e", web, joint)[0], 0)
        self.assertIn("already green", self.gate("e2e", web, joint)[2])
        self.commit("api", {"api.txt": "2\n"})
        self.assertIn("falls: e2e", self.call("freeze", "--wave", w)[1])
        self.assertEqual(self.gate("e2e", web, joint)[0], 0)
        self.assertEqual(self.ran(), ["e2e", "e2e"])

    def test_a_joint_proof_reads_the_base_of_every_pr_and_an_integration_folder_is_joint(self):
        self.clone("web")
        integration = self.clone("integration")
        w = self.wave("api", "web")
        self.call("freeze", "--wave", w)
        self.assertEqual(self.gate("e2e", integration, ("--wave", w))[0], 0)
        self.write("web", {"web.txt": "open\n"})
        self.assertRefused(self.gate("smoke", integration, ("--wave", w)), "web.txt")
        self.git("web", "checkout", "-q", "--", "web.txt")
        self.commit("api", {"api.txt": "2\n"})
        self.call("freeze", "--wave", w)
        self.assertEqual(self.gate("e2e", integration, ("--wave", w))[0], 0)
        self.assertEqual(self.ran(), ["e2e", "e2e"])

    def test_freeze_refuses_a_pr_whose_code_is_still_open_and_keeps_the_others(self):
        self.clone("web")
        w = self.wave("api", "web")
        self.write("web", {"web.txt": "open\n"})
        code, out, err = self.call("freeze", "--wave", w)
        self.assertRefused((code, out, err), "web#1", "web.txt")
        self.assertIn("api#1", out)
        self.assertIn("not frozen", next(ln for ln in self.call("status", "--wave", w)[1].splitlines() if "web#1" in ln))

    # ---- 4. no repeat

    def test_a_green_gate_does_not_run_twice_on_the_same_content_and_base(self):
        self.assertEqual(self.gate("sonar")[0], 0)
        at = self.runs()[-1]["end"][11:16]
        code, _, err = self.gate("sonar")
        self.assertEqual(code, 0)
        self.assertIn(f"already green at {at}", err)
        self.git("api", "commit", "-q", "--amend", "-m", "other words, same tree")
        self.assertIn("already green", self.gate("sonar")[2])
        self.assertEqual(self.ran(), ["sonar"])

    def test_red_new_content_new_base_or_another_name_run_again(self):
        cmd = ["sh", "-c", f"echo sonar >> {self.log}; [ -e {self.path('ok')} ]"]
        self.assertEqual(self.gate("sonar", cmd=cmd)[0], 1)
        open(self.path("ok"), "w").close()
        self.assertEqual(self.gate("sonar", cmd=cmd)[0], 0)             # red before
        self.assertEqual(self.gate("suite")[0], 0)                      # another name
        self.commit("api", {"api.txt": "2\n"})
        self.assertEqual(self.gate("sonar", cmd=cmd)[0], 0)             # new content
        self.team_pushes({"other.txt": "new\n"})
        self.git("api", "fetch", "-q", "origin")
        self.assertEqual(self.gate("sonar", cmd=cmd)[0], 0)             # new base
        self.assertEqual(self.ran(), ["sonar", "sonar", "suite", "sonar", "sonar"])

    def test_the_last_result_counts_not_an_older_green(self):
        cmd = ["sh", "-c", f"echo sonar >> {self.log}; [ ! -e {self.path('red')} ]"]
        self.gate("sonar", cmd=cmd)
        open(self.path("red"), "w").close()
        self.assertEqual(self.gate("sonar", opts=("--again", "looks flaky"), cmd=cmd)[0], 1)
        self.assertNotIn("already green", self.gate("sonar", cmd=cmd)[2])
        self.assertEqual(self.ran(), ["sonar"] * 3)

    def test_again_needs_a_reason_and_records_it(self):
        self.gate("sonar")
        self.assertEqual(self.gate("sonar", opts=("--again", " "))[0], 2)
        self.assertEqual(self.ran(), ["sonar"])
        self.assertEqual(self.gate("sonar", opts=("--again", "new rules on the server"))[0], 0)
        self.assertEqual(self.ran(), ["sonar", "sonar"])
        self.assertEqual(self.runs()[-1]["again"], "new rules on the server")

    def assertChangedDuringTheRun(self, change, undo):
        code, _, err = self.gate("sonar", cmd=["sh", "-c", change])
        self.assertEqual(code, 1, err)
        self.assertIn("the code changed during the run", err)
        self.assertNotIn(0, [r["exit"] for r in self.runs()])
        for a in undo:
            self.git("api", *a)
        self.assertNotIn("already green", self.gate("sonar", opts=("--again", "undone"))[2])
        self.assertEqual(self.ran(), ["sonar"])

    def test_a_commit_made_during_the_run_is_not_recorded_as_green(self):
        self.assertChangedDuringTheRun("echo 2 > api.txt; git commit -qam moved", [("reset", "-q", "--hard", "HEAD~1")])

    def test_an_edit_without_commit_during_the_run_is_not_recorded_as_green(self):
        self.assertChangedDuringTheRun("echo 2 > api.txt", [("checkout", "-q", "--", "api.txt")])

    def test_a_new_file_during_the_run_is_not_recorded_as_green(self):
        self.assertChangedDuringTheRun("echo 2 > new.txt", [("clean", "-qf", "new.txt")])

    def test_a_name_reused_with_another_command_is_refused(self):
        other = ["sh", "-c", f"echo other >> {self.log}"]
        self.assertEqual(self.gate("suite")[0], 0)
        self.assertRefused(self.gate("suite", cmd=other), "suite", "another command")
        self.commit("api", {"api.txt": "2\n"})
        self.assertRefused(self.gate("suite", cmd=other), "another command")  # an area run is no suite on new code either
        self.assertEqual(self.ran(), ["suite"])
        web = self.clone("web")
        self.assertEqual(self.gate("suite", web, cmd=other)[0], 0)            # another repository, its own command
        self.assertEqual(self.gate("suite", opts=("--again", "new runner"), cmd=other)[0], 0)
        self.assertIn("already green", self.gate("suite", cmd=other)[2])

    # ---- 5. priority and slots

    def test_critical_goes_first_and_ties_go_by_arrival(self):
        self.hold("busy")
        waiting = []
        for name, prio, order in (("n1", "normal", ["n1"]), ("n2", "normal", ["n1", "n2"]),
                                  ("c1", "critical", ["c1", "n1", "n2"]), ("c2", "critical", ["c1", "c2", "n1", "n2"])):
            waiting.append(self.bg(name, opts=("--priority", prio)))
            self.queued(*order)
        self.release("busy")
        for p in waiting:
            p.communicate(timeout=30)
        self.assertEqual(self.ran(), ["c1", "c2", "n1", "n2"])

    def test_with_two_slots_one_is_always_free_for_critical(self):
        two = ("--slots", "2")
        self.hold("busy", two)
        n = self.bg("normal", opts=two)
        self.queued("normal")
        time.sleep(1)
        self.assertEqual(self.ran(), [], "a normal gate took the slot kept for the critical one")
        self.assertEqual(self.gate("critical", opts=(*two, "--priority", "critical"))[0], 0)
        self.assertEqual(self.ran(), ["critical"])
        self.assertIsNone(n.poll())
        self.release("busy")
        n.communicate(timeout=30)
        self.assertEqual(self.ran(), ["critical", "normal"])

    def test_a_running_critical_leaves_the_other_slot_to_a_normal_one(self):
        two = ("--slots", "2")
        self.hold("path", (*two, "--priority", "critical"))
        self.assertEqual(self.gate("normal", opts=two)[0], 0)
        self.release("path")

    def test_a_gate_that_asked_for_one_slot_is_never_joined_by_a_caller_with_more(self):
        self.hold("alone")
        other = self.bg("other", opts=("--slots", "3", "--priority", "critical"))
        self.queued("other")
        time.sleep(0.6)
        self.assertEqual(self.ran(), [])
        self.release("alone")
        other.communicate(timeout=30)
        self.assertEqual(self.ran(), ["other"])

    def test_processes_that_fight_for_one_slot_never_run_together(self):
        cmd = ["sh", "-c", f"echo in >> {self.log}; sleep 0.15; echo out >> {self.log}"]
        for p in [self.bg(f"g{i}", cmd=cmd) for i in range(6)]:
            p.communicate(timeout=60)
            self.assertEqual(p.returncode, 0)
        self.assertEqual(self.ran(), ["in", "out"] * 6)

    def test_the_same_gate_asked_twice_at_once_runs_once(self):
        cmd = ["sh", "-c", f"echo x >> {self.log}; sleep 0.5"]
        errs = []
        for p in [self.bg("sonar", cmd=cmd) for _ in range(2)]:
            errs.append(p.communicate(timeout=30)[1])
            self.assertEqual(p.returncode, 0)
        self.assertEqual(self.ran(), ["x"])
        self.assertEqual(sum("already green" in e for e in errs), 1, errs)

    def test_the_same_gate_never_takes_two_slots(self):
        two = ("--slots", "2")
        self.hold("sonar", two)
        twin = self.bg("sonar", opts=(*two, "--priority", "critical"), cmd=self.held("sonar"))
        self.queued("sonar")
        self.assertEqual(self.gate("other", opts=(*two, "--priority", "critical"))[0], 0)  # the twin holds nobody
        self.release("sonar")
        self.assertIn("already green", twin.communicate(timeout=30)[1])
        self.assertEqual((twin.returncode, self.ran()), (0, ["other"]))

    def test_a_killed_runner_frees_its_slot_and_its_command_dies_with_it(self):
        pid = self.path("pid")
        p = self.bg("dies", cmd=["sh", "-c", f"sleep 60 & echo $! > {pid}.new; mv {pid}.new {pid}; wait"])
        self.until(lambda: os.path.exists(pid), "the command did not start")
        with open(pid, encoding="utf-8") as f:
            child = int(f.read())
        nxt = self.bg("next")
        self.queued("next")
        p.send_signal(signal.SIGKILL)
        nxt.communicate(timeout=30)
        self.assertEqual((nxt.returncode, self.ran()), (0, ["next"]))
        self.until(lambda: not alive(child), "the command outlived its runner: two heavy commands at once", 10)

    ESCAPES = {"timeout": "timeout 40 sh -c '{0}'; true",
               "setsid": "(setsid sh -c '{0}' &); sleep 40",                # no parent and no session in common
               "clean-env": "(env -i PATH=$PATH sh -c '{0}' &); sleep 40"}  # no parent and no mark

    def escape(self, kind):
        """A command whose child leaves the process group, the session or the environment, and its pid file."""
        pid = self.path("pid-" + kind)
        return ["sh", "-c", self.ESCAPES[kind].format(f"echo $$ > {pid}.new; mv {pid}.new {pid}; sleep 40; :")], pid

    def child_of(self, pid):
        self.until(lambda: os.path.exists(pid), "the command did not start")
        with open(pid, encoding="utf-8") as f:
            return int(f.read())

    def test_no_descendant_outlives_the_deadline(self):
        for kind in self.ESCAPES:
            with self.subTest(kind):
                cmd, pid = self.escape(kind)
                code, _, err = self.gate(kind, opts=("--deadline", "0.02"), cmd=cmd)
                self.assertEqual(code, 124, err)
                self.assertFalse(alive(self.child_of(pid)), "a descendant outlived the deadline")

    def test_no_descendant_outlives_a_terminated_runner(self):
        for kind in self.ESCAPES:
            with self.subTest(kind):
                cmd, pid = self.escape(kind)
                p = self.bg(kind, cmd=cmd)
                child = self.child_of(pid)
                p.send_signal(signal.SIGTERM)
                p.communicate(timeout=30)
                self.assertEqual(p.returncode, 143)
                self.assertFalse(alive(child), "a descendant outlived the runner")

    def test_after_a_killed_runner_the_next_gate_starts_with_no_descendant_alive(self):
        for kind in self.ESCAPES:
            with self.subTest(kind):
                cmd, pid = self.escape(kind)
                p = self.bg(kind, cmd=cmd)
                child = self.child_of(pid)
                nxt = self.bg("next-" + kind, cmd=["sh", "-c", f"kill -0 {child} 2>/dev/null && echo beside >> {self.log} || echo alone >> {self.log}"])
                self.queued("next-" + kind)
                p.send_signal(signal.SIGKILL)
                nxt.communicate(timeout=30)
                self.assertEqual(self.ran()[-1:], ["alone"])

    @unittest.skipUnless(os.path.isdir("/proc/self"), "needs /proc")
    def test_the_command_itself_holds_the_slot_when_everything_around_it_is_killed(self):
        cmd, pid = self.escape("timeout")
        p = self.bg("alone", cmd=cmd)
        child = self.child_of(pid)
        nxt = self.bg("next")
        self.queued("next")
        for other, env in self.started().items():  # the runner and what guards it, never the command nor the next gate
            if other != nxt.pid and not any(v.startswith(b"HEAVY_RUN_SLOT=") for v in env):
                with contextlib.suppress(ProcessLookupError):
                    os.kill(other, signal.SIGKILL)
        p.wait(10)
        time.sleep(1.5)
        self.assertTrue(alive(child))
        self.assertEqual(self.ran(), [], "the next gate ran beside a command still alive")
        for other, env in self.started().items():
            if any(v.startswith(b"HEAVY_RUN_SLOT=") for v in env):
                with contextlib.suppress(ProcessLookupError):
                    os.kill(other, signal.SIGKILL)
        nxt.communicate(timeout=30)
        self.assertEqual(self.ran(), ["next"])

    def test_a_killed_waiter_leaves_the_queue(self):
        self.hold("busy")
        n1 = self.bg("n1")
        self.queued("n1")
        n2 = self.bg("n2")
        self.queued("n1", "n2")
        n1.send_signal(signal.SIGKILL)
        self.queued("n2")
        self.release("busy")
        n2.communicate(timeout=30)
        self.assertEqual(self.ran(), ["n2"])

    def test_a_terminated_runner_stops_its_command_and_records_it(self):
        p = self.hold("stopped")  # returns when the command really started, not when the slot was taken
        p.send_signal(signal.SIGTERM)
        p.communicate(timeout=30)
        self.assertEqual((p.returncode, self.runs()[-1]["exit"]), (143, 143))
        self.assertEqual(self.call("status")[1], "queue empty\n")

    def test_a_terminated_waiter_leaves_with_nothing_run_and_nothing_recorded(self):
        self.hold("busy")
        p = self.bg("waits")
        self.queued("waits")
        p.send_signal(signal.SIGTERM)
        p.communicate(timeout=30)
        self.assertEqual((p.returncode, self.ran()), (143, []))
        self.queued()
        self.assertFalse(os.path.exists(os.path.join(self.state, "runs.jsonl")))

    def test_a_reader_that_goes_away_does_not_stop_the_gate_nor_leave_it_alone(self):
        cmd = ["sh", "-c", f"echo first; sleep 1; echo second; echo second >&2; echo ended >> {self.log}"]
        p = subprocess.Popen(self.args("suite", cmd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             env=self.env, cwd=self.d)
        p.stdout.readline()
        p.stdout.close()
        self.assertEqual(p.wait(timeout=30), 0)
        self.assertEqual((self.ran(), self.runs()[-1]["exit"]), (["ended"], 0))

    def test_a_command_that_calls_the_script_again_uses_the_slot_it_has(self):
        code, _, err = self.gate("outer", cmd=self.args("inner", ["sh", "-c", f"echo inner >> {self.log}"]))
        self.assertEqual((code, self.ran()), (0, ["inner"]), err)

    # ---- 6. deadline and heartbeat

    def test_the_deadline_ends_the_command_and_its_children(self):
        pid = self.path("pid")
        cmd = ["sh", "-c", f"trap '' TERM; sleep 60 & echo $! > {pid}; for i in $(seq 300); do sleep 0.1; done"]
        code, _, err = self.gate("stuck", opts=("--deadline", "0.02"), cmd=cmd)
        self.assertEqual(code, 124, err)
        self.assertIn("deadline", err)
        start, end = (dt.datetime.fromisoformat(self.runs()[-1][k]) for k in ("start", "end"))
        self.assertLess((end - start).total_seconds(), 8)  # 1.2 s of deadline and as much of grace
        with open(pid, encoding="utf-8") as f:
            child = int(f.read())
        self.until(lambda: not alive(child), "a child outlived the deadline", 10)
        self.assertEqual(self.runs()[-1]["exit"], 124)

    def test_a_silent_command_is_reported_and_a_talking_one_is_not(self):
        opts = ("--stall-min", "0.025")
        code, _, err = self.gate("silent", opts=opts, cmd=["sh", "-c", "echo one; sleep 2.5"])
        self.assertEqual(code, 0)
        self.assertIn("no new output for", err)
        code, out, err = self.gate("talks", opts=opts, cmd=["sh", "-c", "for i in 1 2 3 4 5 6 7 8 9 10 11 12; do echo $i; sleep 0.2; done"])
        self.assertEqual((code, len(out.split())), (0, 12))
        self.assertNotIn("no new output", err)

    # ---- 7. state

    def files(self):
        return [os.path.join(dp, f) for dp, _, fs in os.walk(os.path.join(self.d, "state")) for f in fs]

    def test_the_state_is_private_outside_the_repository_and_never_holds_the_command(self):
        go = self.path("go-secret")
        p = self.bg("secret", cmd=["sh", "-c", f": {WORD}; echo {WORD}; {until_exists(go)}"])
        self.until(lambda: "secret" in self.call("status")[1], "it did not start")
        time.sleep(0.5)
        during = self.files()
        self.release("secret")
        p.communicate(timeout=30)
        for f in {*during, *self.files()}:
            if os.path.exists(f):
                self.assertEqual(stat.S_IMODE(os.stat(f).st_mode), 0o600, f)
                with open(f, encoding="utf-8", errors="replace") as fh:
                    self.assertNotIn(WORD, fh.read(), f)
        self.assertEqual(stat.S_IMODE(os.stat(self.state).st_mode), 0o700)
        rec = self.runs()[-1]
        self.assertEqual({k: rec[k] for k in ("name", "content", "base", "exit")},
                         {"name": "secret", "content": self.git("api", "rev-parse", "HEAD^{tree}"),
                          "base": self.git("api", "rev-parse", "origin/main"), "exit": 0})
        self.assertLessEqual(rec["start"], rec["end"])
        self.assertEqual(self.git("api", "status", "--porcelain"), "")

    def test_without_the_variable_the_state_goes_to_the_home_of_the_user(self):
        del self.env["SKILLS_STATE_DIR"]
        self.env["HOME"] = self.path("home")
        self.assertEqual(self.gate("suite")[0], 0)
        self.assertTrue(os.path.isfile(self.path("home/.local/state/skills/heavy/runs.jsonl")))

    def test_bad_input_exits_2_with_one_line_and_no_traceback(self):
        w = self.path("bad.txt")
        ok = ["run", "--name", "x", "--repo", self.api, "--base", "origin/main"]
        self.git("api", "branch", "local-only")
        with open(w, "w", encoding="utf-8") as f:
            f.write("api#1 " + self.api + "\n")
        for a in ([], ["run"], [*ok], [*ok, "--"], [*ok, "--", "no-such-command-here"], [*ok, "--deadline", "0", "--", "true"],
                  [*ok, "--deadline", "nan", "--", "true"], [*ok, "--stall-min", "inf", "--", "true"], [*ok, "--slots", "0", "--", "true"], [*ok, "--joint", "--", "true"],
                  [*ok, "--name", "y", "--", "true"], [*ok[:-1], "HEAD~1", "--", "true"], [*ok[:-1], "local-only", "--", "true"],
                  [*ok[:-1], "nope", "--", "true"], ["run", "--name", "a b", *ok[3:], "--", "true"],
                  [*ok[:4], self.d, *ok[5:], "--", "true"], ["freeze", "--wave", w], ["freeze", "--wave", w + ".none"],
                  [*ok, "--wave", w, "--", "true"]):
            code, _, err = self.call(*a)
            self.assertEqual(code, 2, f"{a}: {err}")
            self.assertNotIn("Traceback", err)
            self.assertTrue(err.strip(), a)

    def test_a_broken_line_in_the_register_is_skipped_and_the_gate_runs(self):
        self.gate("sonar")
        with open(os.path.join(self.state, "runs.jsonl"), "a", encoding="utf-8") as f:
            f.write('{"name": "sonar", "exit"\n[1]\n')
        self.assertIn("already green", self.gate("sonar")[2])
        self.assertEqual(self.gate("suite")[0], 0)

    # ---- 8 and 9. the texts, and a house that has its own queue

    def test_the_skills_send_every_heavy_command_through_the_script(self):
        def step(skill, n):
            with open(os.path.join(os.path.dirname(SKILL), skill, "SKILL.md"), encoding="utf-8") as f:
                return re.search(rf"(?ms)^## Step {n}\. .*?(?=^## )", f.read()).group(0)
        five = step("plan-and-execute", 5)
        self.assertIn('"$SKILLS_DIR/plan-and-execute/scripts/heavy_run.py" run', five[five.index("\n6. "):])
        four = step("ship-wave", 4)
        self.assertIn('"$SKILLS_DIR/plan-and-execute/scripts/heavy_run.py" freeze --wave', four)
        self.assertIn("--joint", four)

    @unittest.skipUnless(shutil.which("flock"), "flock is not installed")
    def test_a_house_queue_is_wrapped_without_changing_it(self):
        house = self.path("house.lock")
        with open(house, "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            p = self.bg("suite", cmd=["flock", "-o", house, "sh", "-c", f"echo x >> {self.log}; echo out; exit 5"])
            self.until(lambda: re.search(r"(?m)^running +suite", self.call("status")[1]), "it did not start")
            time.sleep(0.5)
            self.assertEqual(self.ran(), [], "the house lock was not respected")
        out, _ = p.communicate(timeout=30)
        self.assertEqual((p.returncode, out), (5, "out\n"))


if __name__ == "__main__":
    unittest.main()
