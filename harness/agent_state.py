"""What each agent did, for the skill gates: one small append-only file per (session, agent).

`<state>/agents/<session>.<agent>.jsonl` (agent "main" for the main session), mode 0600, one JSON
record per line: skill (name, and the risk and review-round words of its arguments), edit, commit,
denied, gave_up, exit_block. Fixed words only: never a path, a command or a text. A record is one
O_APPEND write, so parallel hooks of an agent need no lock. <state> is $SKILLS_STATE_DIR, else
$XDG_STATE_HOME/skills-harness, else ~/.local/state/skills-harness, as in prompt_log.py.
"""
import json
import os
import re
import sys

ENTRY = ("deliver-task", "fast-lane", "ship-wave")
SKILL_NAME = re.compile(r"[a-z0-9][a-z0-9:_-]{0,63}")
RISK = re.compile(r"\bR([0-3])\b")
ROUND = re.compile(r"review round|rodada de revis", re.I)


def state_dir():
    root = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.environ.get("SKILLS_STATE_DIR") or os.path.join(root, "skills-harness")


def path(session, agent):
    safe = [re.sub(r"[^A-Za-z0-9_-]", "_", str(x))[:80] for x in (session, agent or "main")]
    return os.path.join(state_dir(), "agents", ".".join(safe) + ".jsonl")


def read(session, agent):
    try:
        with open(path(session, agent), encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.endswith("\n")]
    except FileNotFoundError:
        return []


def add(session, agent, kind, **facts):
    file = path(session, agent)
    os.makedirs(os.path.dirname(file), mode=0o700, exist_ok=True)
    fd = os.open(file, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, (json.dumps({"kind": kind, **facts}) + "\n").encode())
    finally:
        os.close(fd)


def add_skill(session, agent, name, args):
    name = name.strip()
    if not SKILL_NAME.fullmatch(name):
        return
    facts, args = {}, args if isinstance(args, str) else ""
    risks = RISK.findall(args)
    if risks:
        facts["risk"] = "R" + max(risks)
    if ROUND.search(args):
        facts["round"] = True
    add(session, agent, "skill", name=name.rsplit(":", 1)[-1], **facts)


def folder_rules(target):
    """(extra entry skills, ignored) of a path, from the local file $SKILLS_GATE_CONFIG or
    ~/.config/skills-repo/skill-gate.json (format: harness/skill-gate.example.json)."""
    file = os.environ.get("SKILLS_GATE_CONFIG") or os.path.expanduser("~/.config/skills-repo/skill-gate.json")
    if not os.path.isfile(file):
        return [], False
    names, ignored = [], False
    try:
        with open(file, encoding="utf-8") as fh:
            for rule in json.load(fh)["folders"]:
                base = os.path.realpath(os.path.expanduser(rule["path"]))
                if target == base or target.startswith(base.rstrip(os.sep) + os.sep):
                    names += rule.get("entry", [])
                    ignored = ignored or bool(rule.get("ignore"))
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise RuntimeError(f"{file} is not a valid gate configuration ({type(e).__name__})") from None
    return names, ignored


def run_hook(handle):
    """Main of every gate: a broken event, state or configuration never stops an agent."""
    if os.environ.get("SKILLS_GATE") == "off":
        return 0
    try:
        out = handle(json.loads(sys.stdin.read()))
        if out:
            sys.stdout.write(json.dumps(out))
    except Exception as e:
        print(f"{os.path.basename(sys.argv[0])}: not checked ({type(e).__name__}: {str(e)[:200]})", file=sys.stderr)
    return 0
