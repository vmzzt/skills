#!/usr/bin/env python3
"""Optional Claude Code hook (SubagentStop): an author hears once which skills of its lane it did not call.

An author is a subagent that edited or committed inside a git repository, as entry_gate.py recorded.
Its skill calls are compared with the author part of the lane chain (tools/skill-adherence.py, one
source). Something missing: the stop is blocked one time with the list; the agent calls the skills or
says in one line why each does not apply, and repeats its whole report, because only the last message
reaches whoever launched it. A reviewer, a study, a search, an agent on a house entry skill
and the main session are never blocked, and no transcript is read.

The lane is the last core entry skill called. The risk of the slow lane and the "review round" lane come
from the arguments of that call or from the final message; with no risk the smallest chain (R0) is asked.
A broken event lets the agent stop; SKILLS_GATE=off turns it off.

Usage: exit_gate.py   (reads the hook JSON on stdin; settings: harness/settings.example.json)
"""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import agent_state as state  # noqa: E402

LANES = dict(zip(state.ENTRY, ("slow", "fast", "wave")))
REVIEWING = {"review", "secure-review", "post-wave-audit", "study"}  # may edit a clone to test a finding
RISK_IN_TEXT = re.compile(r"\b(?:risk|risco)\b[^\n]{0,24}?\b(R[0-3])\b", re.I)


def load_adherence():
    spec = importlib.util.spec_from_file_location(
        "skill_adherence", os.path.join(os.path.dirname(HERE), "tools", "skill-adherence.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def missing(records, last):
    """The skills of the lane this author did not call."""
    sa = load_adherence()
    calls = [r for r in records if r["kind"] == "skill"]
    entry = next((r for r in reversed(calls) if r["name"] in LANES), None)
    if entry is None:
        released = any(r["kind"] == "gave_up" for r in records)
        return ["deliver-task or fast-lane"] if released and not {r["name"] for r in calls} & REVIEWING else []
    lane = LANES[entry["name"]]
    if entry["name"] == "deliver-task" and (entry.get("round") or state.ROUND.search(last)):
        lane = "round"
    said = RISK_IN_TEXT.findall(last)
    risk = entry.get("risk") or (said[-1].upper() if said else "R0")
    called = {sa.canon(r["name"]) for r in calls}
    return [s for s in sa.author_chain({"lane": lane, "risk": risk, "tickets": 1}) if s not in called]


def handle(event):
    agent = event.get("agent_id")
    if event["hook_event_name"] != "SubagentStop" or not agent:
        return None
    records = state.read(event["session_id"], agent)
    kinds = {r["kind"] for r in records}
    if not kinds & {"edit", "commit"} or "exit_block" in kinds:
        return None
    gaps = missing(records, event.get("last_assistant_message") or "")
    if not gaps:
        return None
    state.add(event["session_id"], agent, "exit_block")
    return {"decision": "block", "reason": (
        "You changed a repository and did not call these skills of your lane: " + ", ".join(gaps) + ". Call each now "
        "with the Skill tool and do its step, or write one line per skill saying why it does not apply. The review "
        "is another agent's. Then repeat your whole final report in your last message, with the lines about the skills at "
        "its end: only your last message reaches whoever launched you. This is asked once.")}


if __name__ == "__main__":
    sys.exit(state.run_hook(handle))
