#!/usr/bin/env python3
"""The one door of heavy commands: whole suite, browser, quality analysis, build.

It refuses to start a gate whose result would be thrown away, keeps one queue for the machine with the
critical path first, does not repeat a green gate, and ends the command at its deadline.

Usage:
  heavy_run.py run --name NAME --repo WORKTREE --base REMOTE/BRANCH [--wave FILE [--joint]]
                   [--priority critical|normal] [--slots N] [--deadline MIN] [--stall-min MIN]
                   [--max-behind N] [--again REASON] -- COMMAND [ARG ...]
  heavy_run.py freeze --wave FILE [--max-behind N]
  heavy_run.py status [--wave FILE] [--max-behind N]

run      runs COMMAND in WORKTREE (in the current folder when it is inside; a call from another worktree is exit 2)
         and passes its output and exit code through. The gate is its NAME: one name per command.
  refused (exit 3, one line: reason and the command that solves it) before the queue and again when the slot
  comes: uncommitted change; base here different from the remote one (git ls-remote, never the date of a
  fetch); pr_drift.sh says UPDATE_NOW; a PR of the wave off its frozen hash, or with another base in FILE; a
  name that belongs to another command (--again REASON gives it the new one). A base that moves during the
  wait is fetched and the gate keeps its place, unless pr_drift.sh now says UPDATE_NOW.
  HEAD and a clean tree are read again at the end: a change during the run is exit 1 and nothing green is kept.
  already green (exit 0, nothing runs): the last result of the same name, content (tree of HEAD) and base is 0.
  --joint the command reads every PR of the wave (a proof of all of them together): every PR is checked and
          its content is part of the key. Implied when WORKTREE is not a PR of the wave.
  --slots heavy commands at once (default 1). With 2 or more, normal gates never take the last one.
  --deadline default 60, from the start of the command. --stall-min default 15: warns when the output stops.
freeze   records the hash of each PR of the wave; a PR that moved gets a new hash, the others keep theirs.
status   shows the queue, who runs and for how long, and each frozen PR; with --wave, also whether each PR
         is ready now (the daily measure of the base). Always exit 0.

FILE has one PR per line: <pr> <worktree> <remote/branch of its base>. # starts a comment line.
State: ${SKILLS_STATE_DIR:-~/.local/state/skills}/heavy/. runs.jsonl keeps name, commit, folder, content, base, queued,
start, end and exit of each run: what each gate costs, and the green commit rerun_scope.py starts from. Of the command only its sha256: the text may hold a secret.
At the deadline and at a signal the command ends with every descendant, in any process group. If this process is
killed, a guard does it and the slot stays taken until none is alive. What a command starts on another machine
is out of reach.
Exit: the code of COMMAND (128+n when a signal ended it); 1 the code changed during the run; 2 usage error or a
place where this cannot work; 3 refused; 124 deadline.
"""
import argparse
import contextlib
import datetime as dt
import hashlib
import json
import math
import os
import re
import select
import shlex
import signal
import subprocess
import sys
import time
import uuid

try:
    import fcntl
except ImportError:  # not a POSIX system
    fcntl = None

POLL = 0.2        # seconds between two looks at the queue or at the output
GRACE = 10        # seconds between SIGTERM and SIGKILL, never longer than the deadline
SLOT_VAR = "HEAVY_RUN_SLOT"  # ticket of the runner, for a command that calls this script again
MARK_VAR = "HEAVY_RUN_MARKS"  # one mark per runner above a process: finds a descendant that left the session
DIRECT = "run the command directly, one at a time, and write its command, sha and exit code in the ledger"
STOP = []         # signals that asked this process to end; read at known points, never in the middle of a write
GIT_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX")  # set inside a git hook


class Bad(Exception):
    """Bad input or a machine that cannot run this: exit 2."""


class Refused(Exception):
    """The result would be thrown away: exit 3, one line with the reason and the command that solves it."""

    def __init__(self, reason, fix):
        super().__init__(f"{reason}; run: {fix}")
        self.reason, self.fix = reason, fix


class Stopped(Exception):
    """A signal asked this process to end before its command started."""


def emit(fd, data):
    """Write to our output. When nobody reads it any more the gate goes on, and nothing is left in a buffer: a
    failed flush at exit would change the exit code of a green gate."""
    while data:
        try:
            data = data[os.write(fd, data):]
        except BlockingIOError:  # a full pipe that the caller made non-blocking: wait for its reader
            select.select([], [fd], [])
        except OSError:
            return


def note(text):
    emit(2, f"heavy_run: {text}\n".encode())


class Once(argparse.Action):
    """An option given twice is a usage error, never a silent "the last one wins"."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, "_seen_" + self.dest, False):
            parser.error(f"{option_string} given more than once; pass one value")
        if isinstance(values, float) and (values != values or values in (float("inf"), float("-inf"))):
            parser.error(f"{option_string} must be a finite number, got {values}")
        setattr(namespace, "_seen_" + self.dest, True)
        setattr(namespace, self.dest, values)


class OnceParser(argparse.ArgumentParser):
    """ArgumentParser whose value options (action store) each accept one occurrence."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)


# ---- the code under the gate ---------------------------------------------------------------------

def ask(*cmd):
    """Completed command: never asks for a password, never takes an optional lock in the worktree of another
    agent, never waits more than a minute."""
    env = {k: v for k, v in os.environ.items() if k not in GIT_VARS}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    try:
        return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", env=env,
                              timeout=60)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", "")


def git(repo, *args):
    return ask("git", "-C", repo, *args)


def worktree(path):
    r = git(path, "rev-parse", "--show-toplevel") if os.path.isdir(path) else None
    if not r or r.returncode:
        raise Bad(f"{path}: not a git worktree")
    return os.path.realpath(r.stdout.strip())


def snapshot(repo):
    """(commit, tree) of HEAD."""
    r = git(repo, "rev-parse", "HEAD", "HEAD^{tree}")
    if r.returncode:
        raise Bad(f"{repo}: no commit to test")
    return r.stdout.split()


def refuse_open_code(repo):
    r = git(repo, "status", "--porcelain", "--untracked-files=normal")
    if r.returncode:
        raise Bad(f"{repo}: git status failed")
    names = [line[3:] for line in r.stdout.splitlines()]
    if names:
        shown = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
        # the rule of deliver-task/references/gate-rules.md: a matrix is never committed, nor its folder in .gitignore
        matrix = ("; `.agent/matrix/` goes in the file `git rev-parse --git-path info/exclude` prints (`.agent`, no slash, when "
                  "it is a symlink)" if any(n.startswith(".agent") for n in names) else "")
        raise Refused(f"uncommitted change in {repo} ({shown}): commit only the files of this task, and put what a "
                      f"tool generates in .gitignore{matrix}", f"git -C {shlex.quote(repo)} status --short")


def change_since(repo, commit):
    """What is not as it was when the run started: HEAD or a clean tree. None when nothing changed."""
    try:
        refuse_open_code(repo)
        return None if snapshot(repo)[0] == commit else f"HEAD moved in {repo}"
    except (Refused, Bad) as e:
        return getattr(e, "reason", str(e))


def remote_branch(repo, base):
    """(remote, branch, the ref as the remote has it) of a base such as origin/main, or of a local branch that
    tracks one."""
    full = git(repo, "rev-parse", "--symbolic-full-name", base).stdout.strip()
    if full.startswith("refs/heads/"):
        full = git(repo, "rev-parse", "--symbolic-full-name", full[len("refs/heads/"):] + "@{upstream}").stdout.strip()
    names = git(repo, "remote").stdout.split()
    if not names:
        raise Bad(f"{repo} has no remote to compare the base with: {DIRECT}")
    remotes = [r for r in names if full.startswith(f"refs/remotes/{r}/")]
    if not remotes:
        raise Bad(f"--base {base}: not a branch of a remote; write it as in origin/main")
    remote = max(remotes, key=len)
    branch = full[len(f"refs/remotes/{remote}/"):]
    return remote, branch, f"{remote}/{branch}"


def base_tip(repo, base, say=None):
    """Commit of the base, the same here and on the remote now. A stale base counts the work of the team as
    ours and makes every later answer wrong. With `say` (after a wait) a base that moved is fetched here."""
    remote, branch, tracked = remote_branch(repo, base)
    here = git(repo, "rev-parse", "--verify", "-q", f"{base}^{{commit}}").stdout.strip()
    q = shlex.quote(repo)
    r = git(repo, "ls-remote", remote, f"refs/heads/{branch}")
    if r.returncode:
        raise Refused(f"could not read {remote} (git exit {r.returncode}), so {base} is not proven fresh",
                      f"git -C {q} ls-remote {remote}")
    tip = dict(reversed(line.split("\t")) for line in r.stdout.splitlines()).get(f"refs/heads/{branch}")
    if not tip:
        raise Refused(f"{remote} has no branch {branch} any more", f"git -C {q} fetch --prune {remote}")
    if tip != here and say and base == tracked and git(
            repo, "fetch", "-q", remote, f"+refs/heads/{branch}:refs/remotes/{tracked}").returncode == 0:
        tip = git(repo, "rev-parse", f"refs/remotes/{tracked}").stdout.strip()
        say(f"{base} moved while it waited, from {here[:9]} to {tip[:9]}: fetched, the gate keeps its place")
    elif tip != here:
        hint = "" if base == tracked else f", pass --base {tracked}"
        raise Refused(f"{base} is {here[:9]} here and {tip[:9]} on the remote{hint}",
                      f"git -C {q} fetch {remote} {shlex.quote(branch)}")
    return tip


def drift_script():
    """pr_drift.sh of the sibling skill: beside this one as called (installed, any prefix) or in the repository."""
    for path in (os.path.abspath(__file__), os.path.realpath(__file__)):
        skill = os.path.dirname(os.path.dirname(path))
        prefix = os.path.basename(skill).removesuffix("plan-and-execute")
        for sibling in ("deliver-task", "ship"):
            script = os.path.join(os.path.dirname(skill), prefix + sibling, "scripts", "pr_drift.sh")
            if os.path.isfile(script):
                return script
    raise Bad("pr_drift.sh not found: install deliver-task beside plan-and-execute")


def refuse_drift(repo, base, max_behind):
    r = ask("bash", drift_script(), repo, base, "--max-behind", str(max_behind))
    if r.returncode == 0:
        return
    if r.returncode != 1 or "verdict=UPDATE_NOW" not in r.stdout:
        raise Bad(f"pr_drift.sh did not measure {repo} against {base} (exit {r.returncode})")
    found = dict(re.findall(r"\b(behind|conflicts|overlap)=(\d+)", r.stdout))
    raise Refused(f"pr_drift.sh says UPDATE_NOW on {base} ({', '.join(f'{k} {v}' for k, v in found.items())})",
                  f"git -C {shlex.quote(repo)} merge {shlex.quote(base)}")


def ready(repo, base, max_behind, say=None):
    """Tip of the base, or Refused when a result on this code would be thrown away."""
    refuse_open_code(repo)
    tip = base_tip(repo, base, say)
    refuse_drift(repo, base, max_behind)
    return tip


def ready_pr(repo, base, max_behind, say=None):
    """The same for a PR of the wave, whose worktree may belong to another agent."""
    try:
        return ready(repo, base, max_behind, say)
    except Refused as e:
        raise Refused(f"{repo}, for the owner of that worktree to settle: {e.reason}", e.fix) from None


# ---- state: queue, register, freeze --------------------------------------------------------------

def state_dir():
    root = os.environ.get("SKILLS_STATE_DIR") or os.path.expanduser("~/.local/state/skills")
    path = os.path.join(root, "heavy")
    os.makedirs(os.path.join(path, "queue"), mode=0o700, exist_ok=True)
    os.chmod(path, 0o700)
    return path


@contextlib.contextmanager
def guard(state):
    """Short exclusive section over the state folder. The kernel frees it when the process dies."""
    fd = os.open(os.path.join(state, "lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def read_runs(state):
    """Records of the register, oldest first; a line cut by a crash is skipped."""
    runs = []
    with contextlib.suppress(FileNotFoundError), open(os.path.join(state, "runs.jsonl"), encoding="utf-8") as f:
        for line in f:
            with contextlib.suppress(ValueError):
                record = json.loads(line)
                if isinstance(record, dict):
                    runs.append(record)
    return runs


def add_run(state, record):
    with guard(state):
        fd = os.open(os.path.join(state, "runs.jsonl"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def tickets(state):
    """Live tickets in arrival order. Every process keeps its own ticket locked while it lives: a ticket that
    can be locked belongs to a dead one and goes away with its slot. Call it inside guard()."""
    live, folder = [], os.path.join(state, "queue")
    for name in sorted(os.listdir(folder)):
        fd = os.open(os.path.join(folder, name), os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.unlink(os.path.join(folder, name))
        except BlockingIOError:
            live.append(dict(json.loads(os.read(fd, 65536)), id=name))
        finally:
            os.close(fd)
    return live


class Ticket:
    """Place of this process in the queue."""

    def __init__(self, state, info):
        self.state, self.info = state, info
        with guard(state):
            last = max((int(t["id"].split("-")[0]) for t in tickets(state)), default=0)
            self.id = f"{last + 1:08d}-{os.getpid()}"
            self.path = os.path.join(state, "queue", self.id)
            self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
            fcntl.flock(self.fd, fcntl.LOCK_EX)
            self.write()

    def write(self, **more):
        self.info.update(more)
        data = json.dumps(self.info).encode()
        os.ftruncate(self.fd, 0)
        os.pwrite(self.fd, data, 0)

    def try_start(self):
        """Take a slot if it is this ticket's turn. Returns the live tickets when it is not, else None."""
        with guard(self.state):
            live = tickets(self.state)
            if not my_turn(self.id, live):
                return live
            self.write(start=time.time())
            return None

    def leave(self):
        with guard(self.state):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(self.path)
            os.close(self.fd)


def queue_order(live):
    """Waiting tickets, critical first, then by arrival (the ids grow)."""
    return sorted((t for t in live if not t["start"]), key=lambda t: (t["priority"] != "critical", t["id"]))


def my_turn(me, live):
    """True when the first of the queue is this ticket and a slot is free for its priority. The limit is the
    smallest one asked by it and by those that run; with 2 or more, normal gates never take the last slot."""
    running = [t for t in live if t["start"]]
    twins = [t["gate"] for t in running]  # the same gate runs now: wait for its result instead of repeating it
    first = next((t for t in queue_order(live) if t["gate"] not in twins), None)
    if not first or first["id"] != me:
        return False
    slots = min([first["slots"]] + [t["slots"] for t in running])
    if len(running) >= slots:
        return False
    normal = sum(t["priority"] == "normal" for t in running)
    return first["priority"] == "critical" or slots == 1 or normal < slots - 1


def read_wave(path):
    """{pr: (worktree, base)} of a wave file."""
    prs = {}
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            words = shlex.split(line)
            if len(words) != 3 or words[0] in prs:
                raise Bad(f"{path}:{n}: expected one line per PR: <pr> <worktree> <base>")
            repo = os.path.join(os.path.dirname(os.path.abspath(path)), os.path.expanduser(words[1]))
            prs[words[0]] = (worktree(repo), words[2])
    if not prs:
        raise Bad(f"{path}: no PR in the wave")
    return prs


def freezes(state):
    """The freeze records of the machine: {file, prs}."""
    for name in sorted(os.listdir(state)):
        if name.startswith("freeze-") and name.endswith(".json"):
            with open(os.path.join(state, name), encoding="utf-8") as f:
                yield json.load(f)


def frozen_here(state, repo):
    """(pr, wave file) of each frozen PR that lives in this worktree and is still in its wave."""
    for record in freezes(state):
        with contextlib.suppress(OSError), open(record["file"], encoding="utf-8") as f:
            listed = {line.split()[0] for line in f if line.strip()}
            for pr, entry in record["prs"].items():
                if pr in listed and entry.get("repo") == repo:
                    yield pr, record["file"]


def freeze_file(state, wave):
    digest = hashlib.sha256(os.path.realpath(wave).encode()).hexdigest()[:16]
    return os.path.join(state, f"freeze-{digest}.json")


def read_freeze(state, wave):
    """{pr: {commit, content, at}} of the last freeze of the wave."""
    try:
        with open(freeze_file(state, wave), encoding="utf-8") as f:
            return json.load(f)["prs"]
    except FileNotFoundError:
        return {}


def falls(pr, entry, tree, runs):
    """Text with the green gates a moved PR takes down: its own and the joint proofs that read it."""
    names = {r["name"] for r in runs if r.get("exit") == 0 and entry["content"] != tree
             and (r["wave"].get(pr, [None])[0] if r.get("wave") else r.get("content")) == entry["content"]}
    return "falls: " + (", ".join(sorted(names)) or "none")


def moved(pr, repo, frozen, runs):
    """Why this PR is off its frozen hash, or None."""
    entry, (commit, tree) = frozen.get(pr), snapshot(repo)
    if not entry:
        return f"{pr} is not frozen"
    if entry["commit"] != commit:
        return f"{pr} moved from {entry['commit'][:9]} to {commit[:9]} after the freeze, {falls(pr, entry, tree, runs)}"
    return None


# ---- the command ---------------------------------------------------------------------------------

def clock(when):
    """hh:mm, with the day when it is not today."""
    when = when if isinstance(when, dt.datetime) else dt.datetime.fromtimestamp(when).astimezone()
    return when.strftime("%H:%M" if when.date() == dt.date.today() else "%Y-%m-%d %H:%M")


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def processes():
    """{pid: (parent, session)} of the live processes; a zombie is dead."""
    found = {}
    if os.path.exists("/proc/self/stat"):
        for pid in filter(str.isdigit, os.listdir("/proc")):
            with contextlib.suppress(OSError), open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as f:
                state, parent, _, session = f.read().rsplit(")", 1)[1].split()[:4]
                if state not in "ZX":
                    found[int(pid)] = (int(parent), int(session))
        return found
    for line in ask("ps", "-A", "-o", "pid=,ppid=,stat=").stdout.splitlines():
        pid, parent, state = line.split()[:3]
        with contextlib.suppress(OSError):
            if not state.startswith("Z"):
                found[int(pid)] = (int(parent), os.getsid(int(pid)))
    return found


def marked(pid, mark):
    with contextlib.suppress(OSError), open(f"/proc/{pid}/environ", "rb") as f:
        return any(v.startswith(MARK_VAR.encode()) and mark.encode() in v for v in f.read().split(b"\0"))
    return False


def family(session, mark):
    """Live processes of the command: its session (whatever the process group), those that carry its mark, and
    their children."""
    alive = processes()
    found = {pid for pid, (_, own) in alive.items() if own == session or marked(pid, mark)}
    while more := {pid for pid, (parent, _) in alive.items() if parent in found} - found:
        found |= more
    return found


def end_family(session, mark, grace):
    """SIGTERM to the whole family, SIGKILL to what is left, until none is alive. Returns the processes that this
    user may not end."""
    out_of_reach = set()

    def send(number):
        left = family(session, mark) - out_of_reach
        for pid in left:
            try:
                os.kill(pid, number)
            except ProcessLookupError:
                pass
            except PermissionError:
                out_of_reach.add(pid)
        return left - out_of_reach

    limit = time.monotonic() + grace
    if grace and send(signal.SIGTERM):
        while family(session, mark) - out_of_reach and time.monotonic() < limit:
            time.sleep(0.05)
    while send(signal.SIGKILL):
        time.sleep(0.05)
    return out_of_reach


def leash(session, mark, keep):
    """A guard that ends the family when this process dies, however it dies: the pipe closes with it. It holds the
    ticket until then, so a slot freed by a death is really free."""
    read_end, write_end = os.pipe()
    guard_process = subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "_leash", str(session), mark],
                                     stdin=read_end, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     start_new_session=True, pass_fds=keep)
    os.close(read_end)
    return guard_process, write_end


def leash_main(session, mark):
    for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(number, signal.SIG_IGN)
    if not os.read(0, 16):
        end_family(int(session), mark, 0)
    return 0


def execute(cmd, cwd, ticket_id, keep, deadline, stall, say):
    """Run the command, pass its output through and return its exit code. A child that stays alive after the
    command and keeps the pipes open never holds this process. The command inherits the ticket (`keep`)."""
    mark = uuid.uuid4().hex
    marks = ":".join(filter(None, (os.environ.get(MARK_VAR), mark)))

    def stop():
        left = end_family(proc.pid, mark, min(GRACE, deadline))
        proc.wait()
        if left:
            say(f"still alive and not ours to end: {', '.join(map(str, sorted(left)))}")

    pairs = [os.pipe() for _ in range(2)]
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=pairs[0][1], stderr=pairs[1][1], start_new_session=True,
                                pass_fds=keep, env=dict(os.environ, **{SLOT_VAR: ticket_id, MARK_VAR: marks}))
    except OSError as e:
        raise Bad(f"the command after -- did not start ({e.strerror})") from None  # its text may hold a secret
    finally:
        for _, write_end in pairs:
            os.close(write_end)
    guard_process, tied = leash(proc.pid, mark, keep)
    ours = {pairs[0][0]: 1, pairs[1][0]: 2}
    begin = last = time.monotonic()
    warnings, ended = 0, None
    try:
        while True:
            code = proc.poll()
            ready_ends = select.select(list(ours), [], [], POLL if code is None else 0)[0]
            for end in ready_ends:
                if data := os.read(end, 65536):
                    emit(ours[end], data)
                    last, warnings = time.monotonic(), 0
                else:
                    del ours[end]
            t = time.monotonic()
            if code is not None:
                ended = ended or t
                if not ready_ends or t - ended > 1:  # all it wrote is out; what a leftover child writes is not its output
                    return code if code >= 0 else 128 - code
            elif STOP:
                stop()
                return 128 + STOP[0]
            elif t - begin > deadline:
                say(f"deadline of {deadline / 60:g} min passed; the command was stopped")
                stop()
                return 124
            elif t - last > stall * (warnings + 1):
                warnings += 1
                say(f"no new output for {(t - last) / 60:.3g} min; it still runs, deadline at "
                    f"{clock(time.time() + deadline - (t - begin))}")
    finally:
        if proc.poll() is not None:  # still alive after an error here: the leash ends it
            with contextlib.suppress(OSError):
                os.write(tied, b"done\n")
        os.close(tied)
        guard_process.wait()


# ---- actions -------------------------------------------------------------------------------------

def itself(*args):
    return " ".join(shlex.quote(a) for a in (sys.argv[0], *args))


def identity(a, repo, state, say=None):
    """(key, watched) of the gate now. Key: content, base and, for a joint proof, content and base of every PR of
    the wave. Watched: {worktree: commit} that must not change while it runs. Refused when the result would be
    thrown away."""
    base, joint, prs = ready(repo, a.base, a.max_behind, say), None, {}
    if a.wave:
        prs, frozen, runs = read_wave(a.wave), read_freeze(state, a.wave), read_runs(state)
        off = [m for m in (moved(pr, r, frozen, runs) for pr, (r, _) in prs.items()) if m]
        if off:
            raise Refused("; ".join(off), itself("freeze", "--wave", a.wave))
        if a.joint or repo not in [r for r, _ in prs.values()]:
            joint = {pr: [snapshot(r)[1], ready_pr(r, b, a.max_behind, say)] for pr, (r, b) in prs.items()}
        for pr, (r, b) in prs.items():
            ours, theirs = remote_branch(repo, a.base)[2], remote_branch(r, b)[2]
            if r == repo and ours != theirs:
                raise Refused(f"the wave has {theirs} as the base of {pr} and --base says {ours}",
                              f"the same line with --base {theirs}")
    commit, content = snapshot(repo)
    watched = {r: snapshot(r)[0] for r, _ in (prs.values() if joint else ())} | {repo: commit}
    return {"content": content, "base": base, "wave": joint}, watched


def last_result(state, name, key):
    """Last record of this gate for this key; a run whose code changed under it has no key."""
    same = [r for r in read_runs(state) if r.get("name") == name and not r.get("moved")
            and all(r.get(k) == v for k, v in key.items())]
    return same[-1] if same else None


def refuse_borrowed_name(state, name, repo, key, command):
    """One name, one command: a short run under the name of the suite would pass for the suite."""
    here = [r for r in read_runs(state) if r.get("name") == name and r.get("worktree") == repo]
    for r in (here[-1] if here else None, last_result(state, name, key)):
        if r and r.get("command", command) != command:
            raise Refused(f"the name {name} belongs to another command",
                          'the same line with another --name, or with --again "<why the command of this gate changed>"')


def take_slot(ticket, stall, say):
    """Wait for a slot. True when it had to wait: what was measured before the queue may be old."""
    told = -math.inf
    while (live := ticket.try_start()) is not None:
        stop_if_asked()
        if time.monotonic() - told > stall:
            told = time.monotonic()
            place = [t["id"] for t in queue_order(live)].index(ticket.id) + 1
            busy = ", ".join(f"{t['name']} ({t['priority']}, {minutes_since(t['start'])} min)" for t in live if t["start"])
            say(f"waiting, place {place} in the queue; running: {busy or 'none'}")
        time.sleep(POLL)
    return told > -math.inf


def minutes_since(when):
    return int((time.time() - when) // 60)


def run(a, cmd, state):
    repo, here = worktree(a.repo), os.path.realpath(os.getcwd())
    try:
        root = worktree(here)
    except Bad:
        root = None  # called from outside any repository: the command runs in --repo
    if root not in (None, repo):
        raise Bad(f"--repo is {repo} and this call comes from {root} : go to the one the command must read")
    cwd = here if root else repo
    folder = os.path.relpath(cwd, repo)
    command = hashlib.sha256(json.dumps(cmd).encode()).hexdigest()

    def say(text):
        note(f"{a.name}: {text}")

    def green(key):
        if not a.again:
            refuse_borrowed_name(state, a.name, repo, key, command)
        last = None if a.again else last_result(state, a.name, key)
        if not last or last["exit"] != 0 or last.get("folder", folder) != folder:
            return False
        say(f"already green at {clock(dt.datetime.fromisoformat(last['end']))} for this content and base; nothing ran. "
            "To repeat it: --again \"<reason>\"")
        return True

    key, watched = identity(a, repo, state)
    for pr, wave in [] if a.wave else frozen_here(state, repo):
        say(f"warning: {pr} is frozen in the wave {wave}; without --wave nobody checks the other PRs")
    if green(key):
        return 0
    queued, outer = now(), os.environ.get(SLOT_VAR)
    with guard(state):
        nested = any(t["id"] == outer for t in tickets(state))
    ticket = None if nested else Ticket(state, {"name": a.name, "repo": os.path.basename(repo), "priority": a.priority,
                                                "slots": a.slots, "queued": time.time(), "start": None,
                                                "gate": [a.name, *key.values()]})
    try:
        if ticket:
            if take_slot(ticket, a.stall_min * 60, say):
                key, watched = identity(a, repo, state, say)
            if green(key):  # its twin may have ended while this one waited
                return 0
        stop_if_asked()
        start = now()
        say(f"started, content {key['content'][:9]}, base {key['base'][:9]}, deadline at {clock(time.time() + a.deadline * 60)}")
        code = execute(cmd, cwd, ticket.id if ticket else outer, (ticket.fd,) if ticket else (), a.deadline * 60, a.stall_min * 60, say)
        changed = list(filter(None, (change_since(r, commit) for r, commit in watched.items())))
        code = 1 if changed and code == 0 else code
        record = {"name": a.name, **{k: v for k, v in key.items() if v}, "commit": watched[repo], "worktree": repo, "folder": folder, "command": command,
                  "queued": queued, "start": start, "end": now(), "exit": code}
        if a.again:
            record["again"] = a.again
        if changed:
            record["moved"] = True
        add_run(state, record)
    finally:
        if ticket:
            ticket.leave()
    took = dt.datetime.fromisoformat(record["end"]) - dt.datetime.fromisoformat(start)
    say(f"exit {code} after {took.total_seconds() / 60:.1f} min")
    if changed:
        say(f"the code changed during the run, so the result proves no commit and is not kept: {'; '.join(changed)}")
    return code


def freeze(a, state):
    prs, frozen, runs, refused = read_wave(a.wave), read_freeze(state, a.wave), read_runs(state), 0
    entries = {}
    for pr, (repo, base) in prs.items():
        entry = frozen.get(pr)
        try:
            ready_pr(repo, base, a.max_behind)
        except Refused as e:
            note(f"{pr}: refused: {e}")
            refused += 1
            if entry:
                entries[pr] = entry
            continue
        commit, tree = snapshot(repo)
        why = moved(pr, repo, frozen, runs)
        entries[pr] = {"commit": commit, "content": tree, "repo": repo, "at": now()} if why else entry
        print((f"{why}; " if why and entry else f"{pr} ")
              + f"frozen at {clock(dt.datetime.fromisoformat(entries[pr]['at']))}, {commit[:9]}")
    path = freeze_file(state, a.wave)
    with guard(state):
        fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"file": os.path.realpath(a.wave), "prs": entries}, f)
        os.replace(path + ".new", path)
    return 3 if refused else 0


def status(a, state):
    with guard(state):
        live = tickets(state)
    for t in sorted((t for t in live if t["start"]), key=lambda t: t["start"]):
        print(f"running    {t['name']:<20} {t['priority']:<8} {t['repo']:<20} {minutes_since(t['start'])} min")
    for n, t in enumerate(queue_order(live), 1):
        print(f"waiting {n}  {t['name']:<20} {t['priority']:<8} {t['repo']:<20} {minutes_since(t['queued'])} min")
    if not live:
        print("queue empty")
    waves = [a.wave] if a.wave else [record["file"] for record in freezes(state)]
    runs = read_runs(state)
    for wave in waves:
        print(f"wave {wave}")
        frozen = read_freeze(state, wave)
        try:
            prs = read_wave(wave)
        except (Bad, OSError, ValueError) as e:
            print(f"cannot read it: {e}")  # an old wave, its worktrees already removed
            continue
        for pr, (repo, base) in prs.items():
            why = moved(pr, repo, frozen, runs)
            line = why or f"{pr} frozen at {clock(dt.datetime.fromisoformat(frozen[pr]['at']))}, {frozen[pr]['commit'][:9]}"
            if a.wave:
                try:
                    ready_pr(repo, base, a.max_behind)
                    line += "; ready"
                except (Refused, Bad) as e:
                    line += f"; not ready: {e}"
            print(line)
    return 0


def minutes(text):
    value = float(text)
    if value <= 0:  # nan and inf: refused by Once
        raise ValueError(text)
    return value


def at_least(low):
    def number(text):
        value = int(text)
        if value < low:
            raise ValueError(text)
        return value
    return number


def parse(argv):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="action", required=True)
    actions = {name: sub.add_parser(name) for name in ("run", "freeze", "status")}
    r = actions["run"]
    r.add_argument("--name", required=True)
    r.add_argument("--repo", required=True)
    r.add_argument("--base", required=True)
    r.add_argument("--joint", action="store_true")
    r.add_argument("--priority", choices=("critical", "normal"), default="normal")
    r.add_argument("--slots", type=at_least(1), default=1)
    r.add_argument("--deadline", type=minutes, default=60.0)
    r.add_argument("--stall-min", type=minutes, default=15.0)
    r.add_argument("--again")
    for name, q in actions.items():
        q.add_argument("--wave", required=name == "freeze")
        q.add_argument("--max-behind", type=at_least(0), default=20)
    a = p.parse_args(argv)
    if a.action == "run":
        if not re.fullmatch(r"[\w.:-]{1,64}", a.name):
            r.error("--name: letters, digits and _ . : - only, up to 64")
        if a.again is not None and not a.again.strip():
            r.error("--again needs the reason")
        if a.joint and not a.wave:
            r.error("--joint needs --wave")
    return a


def on_signal(number, _frame):
    STOP.append(number)


def stop_if_asked():
    if STOP:
        raise Stopped(STOP[0])


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["_leash"]:  # this script guarding a run of its own
        return leash_main(*argv[1:])
    cut = argv.index("--") if "--" in argv else len(argv)
    a, cmd = parse(argv[:cut]), argv[cut + 1:]
    try:
        if fcntl is None:
            raise Bad(f"this system has no flock: {DIRECT}")
        if (a.action == "run") != bool(cmd):
            raise Bad("run needs the command after --" if not cmd else f"{a.action} takes no command")
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            if signal.getsignal(number) != signal.SIG_IGN:  # nohup and background jobs keep what they ignore
                signal.signal(number, on_signal)
        state = state_dir()
        return run(a, cmd, state) if a.action == "run" else {"freeze": freeze, "status": status}[a.action](a, state)
    except Refused as e:
        note(f"refused: {e}")
        return 3
    except Stopped as e:
        return 128 + e.args[0]
    except (Bad, OSError, ValueError) as e:
        note(e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
