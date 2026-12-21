#!/usr/bin/env python3
"""Optional Claude Code Stop and SubagentStop hook: an agent does not stop before the author chain of
its lane ran.

Reads the transcript that is closing (agent_transcript_path for a subagent, transcript_path for the main
session), finds the entry skill invoked (deliver-task = slow, fast-lane = fast, ship-wave = wave,
study = study; review or secure-review alone = review), and scores the work since that entry with
tools/skill-adherence.py (chain_for, the one source of the chain). What the author owes:
  - every skill of the chain except the review seats (review, secure-review): an independent reviewer
    fills those, and harness/guard.py enforces it at merge time;
  - ship only when a PR was opened; the red and verify gates only when files were written; proof (G0);
  - for the slow lane a declared risk ("Risk: R3" in the agent's text or its brief);
  - for a subagent, a final report with "Skills used:" that claims no skill it never invoked;
  - files written with no entry skill at all, or in a study, are missing an entry skill of a change.
A main session is checked only when a turn closes the task (its last message has "Skills used:", or a
PR was opened), or when it writes files with no entry skill: a turn that asks the owner a question
passes.

When something is missing it prints {"decision": "block", "reason": ...} (Claude Code keeps the agent
working and gives it the reason) with the exact list. Escape: one line in the exceptions queue
($SKILLS_EXCEPTIONS_FILE) holding the escape token of the block message; the hook then lets the stop
through and records "exception". It never loops: after 2 blocks on the same item, that item no longer
blocks and the stop is recorded "gave_up". Any error (bad event, missing transcript) lets the stop
through and is recorded "error": a broken hook never traps an agent.

Every outcome is one JSON line in <state>/adherence.jsonl (lane, risk, outcome, missing items, seat;
never transcript text). <state> is $SKILLS_STATE_DIR, else $XDG_STATE_HOME/skills-harness, else
~/.local/state/skills-harness.

Usage: exit_hook.py            (reads the hook JSON on stdin)
       exit_hook.py --report   (counts per outcome and per missing item)
"""
import datetime as dt
import fcntl
import hashlib
import importlib.util
import json
import os
import sys

PRIMARY = {"deliver-task": "slow", "fast-lane": "fast", "ship-wave": "wave", "study": "study"}
SECONDARY = {"review": "review", "secure-review": "review", "post-wave-audit": "review"}
MAX_BLOCKS = 2
GATE_TEXT = {
    "red": "red test first: a test run that fails before the change and passes after it (skill tdd)",
    "verify": "a passing test or gate run as the last run (the gate of the project)",
    "proof": "proof of the finish line (skill finish-line or its script)",
}
NO_ENTRY = ("entry skill: invoke deliver-task (a change) or fast-lane (small, no trigger) with the Skill "
            "tool before writing files")
STUDY_WRITES = ("study lane is read-only, yet files were written: invoke deliver-task or fast-lane for "
                "the change")
NO_RISK = "Risk line: write \"Risk: Rn\" (deliver-task Step 2) so the chain of the slow lane can be checked"
NO_CLAIM = "Skills used line in the final report (\"Skills used: <names, as invoked>\")"


def load_adherence():
    tools = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "tools")
    spec = importlib.util.spec_from_file_location("skill_adherence", os.path.join(tools, "skill-adherence.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def state_dir():
    base = os.environ.get("SKILLS_STATE_DIR")
    if base:
        return base
    root = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(root, "skills-harness")


def seat_of(session, agent=""):
    agent = agent[len("agent-"):] if agent.startswith("agent-") else agent
    return hashlib.sha256(f"{session}/{agent}".encode()).hexdigest()[:12]


def known_skills(sa):
    names = set(sa.ALIASES.values()) | {"debugging", "plan-and-execute", "work-communication", "study"}
    for task in ({"lane": "slow", "risk": "R3", "screen": True, "build": True}, {"lane": "fast"},
                 {"lane": "wave", "tickets": 5}, {"lane": "review"}, {"lane": "audit"}):
        for slot in sa.chain_for(task)[0]:
            names |= set(slot.split("|"))
    return names


def claimed(sa, text):
    claims = sa.CLAIM.findall(text or "")
    if not claims:
        return None
    return [sa.canon(n) for n in sa.NAME.findall(claims[-1].lower())]


def evaluate(event, sa):
    """Returns (lane, risk, since, missing list) or None when this stop is not checked."""
    kind = event.get("hook_event_name")
    sub = kind == "SubagentStop"
    path = event.get("agent_transcript_path") if sub else event.get("transcript_path")
    if not isinstance(path, str) or not os.path.isfile(path):
        raise ValueError("no transcript to read")
    last = event.get("last_assistant_message")
    last = last if isinstance(last, str) else ""
    full = sa.read_transcript(path)
    primary = [(ts, PRIMARY[n]) for ts, n in full["skills"] if n in PRIMARY]
    secondary = [(ts, SECONDARY[n]) for ts, n in full["skills"] if n in SECONDARY]
    if not primary and not secondary:
        if full["writes"]:
            return None, None, None, [NO_ENTRY]
        return (None, None, None, []) if sub else None
    since, lane = primary[-1] if primary else secondary[0]
    win = sa.read_transcript(path, since)
    claim = claimed(sa, last) or (claimed(sa, win["claim_text"]) if win["claim_text"] else None)
    if not sub and not claimed(sa, last) and not win["pr_opened"]:
        return None  # a turn in the middle of the task (a question to the owner): not checked
    missing = []
    if lane == "study":
        if win["writes"]:
            missing.append(STUDY_WRITES)
    risk = None
    if lane == "slow":
        risk = win["risk"] or full["risk"] or full["risk_brief"]
        if not risk:
            missing.append(NO_RISK)  # the chain below is the smallest one (R0) until the risk is declared
    task = {"lane": lane, "risk": risk or ("R0" if lane == "slow" else None), "tickets": 1, "transcripts": [path],
            "since": since,
            "ship_by_hand": os.environ.get("SKILLS_SHIP_BY_HAND") == "1"}
    row = sa.score_task(task, [])
    skills, gates = sa.author_chain(task)
    for slot in skills:
        if slot in row["missing"] and not (slot == "ship" and not win["pr_opened"]):
            missing.append(slot.replace("|", " or "))
    for gate in gates:
        if gate in row["gates_skipped"] and not (gate in ("red", "verify") and not win["writes"]):
            missing.append(GATE_TEXT[gate])
    if sub:
        if claim is None:
            missing.append(NO_CLAIM)
        else:
            over = sorted({c for c in claim if c in known_skills(sa)} - set(row["invoked"]))
            if over:
                missing.append("the report claims skills it never invoked: " + ", ".join(over))
    return lane, risk, since, missing


class Store:
    """State of the blocks per task and the outcome log, under one lock."""

    def __init__(self):
        self.dir = state_dir()
        os.makedirs(self.dir, mode=0o700, exist_ok=True)
        self.lock = open(os.path.join(self.dir, "adherence.lock"), "a")
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.path = os.path.join(self.dir, "adherence-state.json")
        try:
            with open(self.path, encoding="utf-8") as fh:
                self.state = json.load(fh)
        except (OSError, ValueError):
            self.state = {}

    def save(self):
        fd = os.open(self.path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(self.state, fh)
        os.replace(self.path + ".tmp", self.path)

    def log(self, record):
        record = {"time": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), **record}
        fd = os.open(os.path.join(self.dir, "adherence.jsonl"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")


def excepted(token):
    path = os.environ.get("SKILLS_EXCEPTIONS_FILE")
    if not path or not os.path.isfile(path):
        return False
    with open(path, encoding="utf-8", errors="replace") as fh:
        return token in fh.read()


def message(lane, risk, missing, token, n):
    where = os.environ.get("SKILLS_EXCEPTIONS_FILE")
    escape = (f"If an item truly does not apply, append one line to {where} with `{token}`, the item and the "
              f"reason, then stop again." if where else
              "No exceptions queue is configured (SKILLS_EXCEPTIONS_FILE): an item that truly does not apply "
              "goes to the conductor in your report.")
    task = f"the {lane} lane{', risk ' + risk if risk else ''} task" if lane else "this task"
    return ("Skills gate (harness/exit_hook.py): " + task + " is not done. Missing:\n"
            + "\n".join("- " + m for m in missing)
            + "\nInvoke each missing skill with the Skill tool now and do its step; run each missing gate. "
            "The review seats are not yours: an independent reviewer comes before the merge. "
            + escape + f" Block {n} of {MAX_BLOCKS} for these items.")


def handle(event, sa):
    if not isinstance(event, dict) or event.get("hook_event_name") not in ("Stop", "SubagentStop"):
        return None
    session = event.get("session_id") if isinstance(event.get("session_id"), str) else ""
    agent = event.get("agent_id") if event.get("hook_event_name") == "SubagentStop" else ""
    agent = agent if isinstance(agent, str) else ""
    store = Store()
    base = {"event": event["hook_event_name"], "seat": seat_of(session, agent)}
    try:
        result = evaluate(event, sa)
    except (ValueError, OSError, sa.UsageError) as e:
        store.log({**base, "outcome": "error", "error": type(e).__name__})
        return None
    if result is None:
        return None
    lane, risk, since, missing = result
    base.update({"lane": lane, "risk": risk})
    if not missing:
        store.log({**base, "outcome": "pass" if lane else "no_entry_readonly", "missing": []})
        return None
    token = "skills-exc:" + hashlib.sha256(f"{session}/{agent}/{since}".encode()).hexdigest()[:10]
    if excepted(token):
        store.log({**base, "outcome": "exception", "missing": missing})
        return None
    counts = store.state.setdefault(token, {})
    active = [m for m in missing if counts.get(m, 0) < MAX_BLOCKS]
    if not active:
        store.log({**base, "outcome": "gave_up", "missing": missing})
        return None
    for m in active:
        counts[m] = counts.get(m, 0) + 1
    store.save()
    store.log({**base, "outcome": "block", "missing": active})
    return {"decision": "block", "reason": message(lane, risk, active, token, max(counts[m] for m in active))}


def report():
    path = os.path.join(state_dir(), "adherence.jsonl")
    if not os.path.isfile(path):
        print("no records yet: " + path)
        return 0
    outcomes, items = {}, {}
    with open(path, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            try:
                r = json.loads(raw)
            except ValueError:
                continue
            outcomes[r.get("outcome")] = outcomes.get(r.get("outcome"), 0) + 1
            for m in r.get("missing") or []:
                key = (m[:60], r.get("outcome"))
                items[key] = items.get(key, 0) + 1
    print("| Outcome | Stops |\n|---|---|")
    for k, v in sorted(outcomes.items(), key=lambda kv: -kv[1]):
        print(f"| {k} | {v} |")
    if items:
        print("\n| Missing item | Outcome | Count |\n|---|---|---|")
        for (m, o), v in sorted(items.items(), key=lambda kv: -kv[1]):
            print(f"| {m} | {o} | {v} |")
    return 0


def main(argv):
    if argv in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    if argv == ["--report"]:
        return report()
    if argv:
        print("usage: exit_hook.py [--report]   (reads the hook JSON on stdin)", file=sys.stderr)
        return 2
    try:
        event = json.loads(sys.stdin.read())
    except ValueError:
        return 0
    try:
        out = handle(event, load_adherence())
    except Exception:  # never trap an agent because the hook broke
        return 0
    if out:
        json.dump(out, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
