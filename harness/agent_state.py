"""What each agent did, for the skill gates: one small append-only file per (session, agent).

`<state>/agents/<session>.<agent>.jsonl` (agent "main" for the main session), mode 0600, one JSON
record per line: skill (name, and the risk and review-round words of its arguments), edit, commit,
denied, gave_up, exit_block, of the ready card ready, asked, held, let_go (readiness.py), and of the steps
card, publish_asked, text_asked, draft_asked, round_asked, reviewed, verdict (steps.py). Fixed words, times, the number of a pull request, a hash of its
repository and the start of its heads: never a path, a command or a text, but for the one line of a promise (promise.py). A record is one O_APPEND write; what is read first and written after
(the rounds of refuse()) takes the lock of the file. <state> is $SKILLS_STATE_DIR, else
$XDG_STATE_HOME/skills-harness, else ~/.local/state/skills-harness, as in prompt_log.py. A file with no
new record for 7 days is deleted when another agent starts its own.
"""
import contextlib
import json
import os
import re
import sys
import time

try:
    import fcntl
except ImportError:  # no file lock on this platform: parallel calls may count as two rounds
    fcntl = None

ENTRY = ("deliver-task", "fast-lane", "ship-wave")
SKILL_NAME = re.compile(r"[a-z0-9][a-z0-9:_-]{0,63}")
RISK = re.compile(r"\bR([0-3])\b")
NEEDS = {"skill": "name", "denied": "at", "held": "at", "asked": "points", "reviewed": "key"}  # the field a record of this kind is useless without
READY_LISTS = ("dispatch", "read_only_agents", "deliver", "documents")
KEEP_SECONDS = 7 * 86400
MAX_ROUNDS = 2
ROUND_SECONDS = 3
ROUND = re.compile(r"review round|rodada de revis", re.I)


def state_dir():
    root = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.environ.get("SKILLS_STATE_DIR") or os.path.join(root, "skills-harness")


def path(session, agent):
    safe = [re.sub(r"[^A-Za-z0-9_-]", "_", str(x))[:80] for x in (session, agent or "main")]
    return os.path.join(state_dir(), "agents", ".".join(safe) + ".jsonl")


def read(session, agent):
    """The records of an agent. A line that is not a whole record is skipped: it neither opens nor closes a gate."""
    out = []
    try:
        with open(path(session, agent), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                    if NEEDS.get(r["kind"], "kind") in r:
                        out.append(r)
                except (ValueError, KeyError, TypeError):
                    pass
    except FileNotFoundError:
        pass
    return out


def delete_old(folder):
    for name in os.listdir(folder):
        file = os.path.join(folder, name)
        try:
            if name.endswith(".jsonl") and time.time() - os.path.getmtime(file) > KEEP_SECONDS:
                os.unlink(file)
        except OSError:
            pass  # another agent deleted it first


def opened(session, agent):
    """The file of an agent, open to append; the first one of an agent deletes the old ones."""
    file = path(session, agent)
    os.makedirs(os.path.dirname(file), mode=0o700, exist_ok=True)
    if not os.path.exists(file):
        delete_old(os.path.dirname(file))
    return os.open(file, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)


def add(session, agent, kind, **facts):
    fd = opened(session, agent)
    try:
        os.write(fd, (json.dumps({"kind": kind, **facts}) + "\n").encode())
    finally:
        os.close(fd)


@contextlib.contextmanager
def alone(session, agent):
    """One hook of an agent at a time. The lock ends with the process, so nothing is left behind."""
    fd = opened(session, agent)
    try:
        if fcntl:
            fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def refuse(session, agent, kind, released, now, of_task=list):
    """True while a call is refused; after MAX_ROUNDS rounds `released` is recorded and the calls go. A round is one
    answer of the agent, however many calls it makes in parallel: a refusal less than ROUND_SECONDS from the last is
    the same one."""
    with alone(session, agent):
        records = of_task(read(session, agent))
        rounds = [r["at"] for r in records if r["kind"] == kind]
        if any(r["kind"] == released for r in records):
            return False
        if rounds and abs(now - rounds[-1]) < ROUND_SECONDS:
            return True
        if len(rounds) < MAX_ROUNDS:
            add(session, agent, kind, at=now)
            return True
        add(session, agent, released)
        return False


def add_skill(session, agent, name, args, now=None):
    name = name.strip()
    if not SKILL_NAME.fullmatch(name):
        return
    facts, args = {}, args if isinstance(args, str) else ""
    risks = RISK.findall(args)
    if risks:
        facts["risk"] = "R" + max(risks)
    if ROUND.search(args):
        facts["round"] = True
    add(session, agent, "skill", name=name.rsplit(":", 1)[-1], at=time.time() if now is None else now, **facts)


def who(event):
    return event["session_id"], event.get("agent_id") or "main"


def installed(name, folder):
    """True when the skill is in the profile, or in the .claude folder of the project that holds `folder`."""
    profile = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    parents = [folder]
    while os.path.dirname(parents[-1]) != parents[-1]:
        parents.append(os.path.dirname(parents[-1]))
    return bool(SKILL_NAME.fullmatch(name)) and any(
        os.path.isfile(os.path.join(root, "skills", name, "SKILL.md"))
        for root in [profile] + [os.path.join(p, ".claude") for p in parents])


def configured(read, default):
    """read(configuration) of the local file $SKILLS_GATE_CONFIG or ~/.config/skills-repo/skill-gate.json
    (format: harness/skill-gate.example.json); `default` without the file."""
    file = os.environ.get("SKILLS_GATE_CONFIG") or os.path.expanduser("~/.config/skills-repo/skill-gate.json")
    if not os.path.isfile(file):
        return default
    try:
        with open(file, encoding="utf-8") as fh:
            return read(json.load(fh))
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise RuntimeError(f"{file} is not a valid gate configuration ({type(e).__name__})") from None


def folder_rules(*targets):
    """(installed house entry skills, ignored) of a folder, given as each of its real paths (itself and,
    for a worktree, its repository)."""
    def read(config):
        names, ignored = [], False
        for rule in config.get("folders", []):
            if "path" not in rule:  # it names no folder, so it changes none
                continue
            base = os.path.realpath(os.path.expanduser(rule["path"]))
            if any(t == base or t.startswith(base.rstrip(os.sep) + os.sep) for t in targets):
                names += [n for n in rule.get("entry", []) if installed(n, targets[0])]
                ignored = ignored or bool(rule.get("ignore"))
        return names, ignored
    return configured(read, ([], False))


def ready_rules():
    """The `ready` part of the configuration with the entry skills of every folder, None while it is off."""
    def read(config):
        rules = config.get("ready", {})
        if not isinstance(rules.get("on", False), bool):
            raise TypeError
        if not rules.get("on"):
            return None
        # a list that is not there is the one of the example
        with open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "skill-gate.example.json"), encoding="utf-8") as fh:
            rules = {**json.load(fh)["ready"], **rules}
        for name in READY_LISTS:
            if not isinstance(rules[name], list) or not all(isinstance(x, str) for x in rules[name]):
                raise TypeError
        documents = [e.lstrip(".").lower() for e in rules["documents"]]
        return {**rules, "documents": documents, "entries": {*ENTRY, *(n for f in config.get("folders", []) for n in f.get("entry", []))}}
    return configured(read, None)


STEP_SWITCHES = ("publish", "text", "rounds", "promise", "draft")
STEP_LISTS = ("text_tools", "text_skills")


def step_rules():
    """The `steps` part of the configuration, None while every step is off."""
    def read(config):
        rules = config.get("steps", {})
        with open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "skill-gate.example.json"), encoding="utf-8") as fh:
            rules = {**json.load(fh)["steps"], **rules}
        if not all(isinstance(rules[k], bool) for k in STEP_SWITCHES) or not all(
                isinstance(rules[k], list) and all(isinstance(x, str) for x in rules[k]) for k in STEP_LISTS) or not isinstance(
                rules["draft_limits"], list):
            raise TypeError
        return rules if any(rules[k] for k in STEP_SWITCHES) else None
    return configured(read, None)


def run_hook(handle):
    """Main of every gate: a broken event, state or configuration never stops an agent, and says so where
    a person sees it (stderr of an exit 0 is not shown, systemMessage is)."""
    if os.environ.get("SKILLS_GATE") == "off":
        return 0
    try:
        out = handle(json.loads(sys.stdin.read()))
        if out:
            sys.stdout.write(json.dumps(out))
    except Exception as e:
        name = os.path.basename(sys.argv[0])
        print(f"{name}: not checked ({type(e).__name__}: {str(e)[:200]})", file=sys.stderr)
        sys.stdout.write(json.dumps({"systemMessage": f"{name}: not checked ({type(e).__name__}). The skill gate let "
                                                      "this pass. See harness/README.md, When a gate is not checking."}))
    return 0
