#!/usr/bin/env python3
"""Optional Claude Code UserPromptSubmit and SubagentStart hook: the first action of a new task is its
entry skill.

Adds one short line to the context (hookSpecificOutput.additionalContext): invoke the entry skill with
the Skill tool (deliver-task, fast-lane when small, study when read-only); it picks the lane and the
chain. It also gives the seat id of this transcript (12 hex of sha256 "<session id>/<agent id>"): a
reviewer quotes it in its APROVADO comment, and harness/guard.py resolves it to the transcript before a
merge. A prompt that is a typed slash command gets only the seat. It never blocks: a malformed event
exits 0 with no output. The text is kept short because it is loaded on every prompt.

Usage: entry_hook.py   (reads the hook JSON on stdin)
"""
import hashlib
import json
import sys

ENTRY = ("Skills: first action of a new task: invoke its entry skill with the Skill tool: deliver-task "
         "(a change), fast-lane (small, no trigger), study (read-only). It picks the lane and the chain; "
         "invoke each chain skill at its step. A question or a task already open needs none.")
SEAT = "seat: {seat} (an APROVADO review comment you post carries this line)."
EVENTS = ("UserPromptSubmit", "SubagentStart")


def seat_of(session: str, agent: str = "") -> str:
    agent = agent[len("agent-"):] if agent.startswith("agent-") else agent
    return hashlib.sha256(f"{session}/{agent}".encode()).hexdigest()[:12]


def main() -> int:
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    try:
        event = json.loads(sys.stdin.read())
        name = event.get("hook_event_name")
        session = event.get("session_id")
        if name not in EVENTS or not isinstance(session, str) or not session:
            return 0
        agent = event.get("agent_id") if name == "SubagentStart" else ""
        seat = seat_of(session, agent if isinstance(agent, str) else "")
        prompt = event.get("prompt") if name == "UserPromptSubmit" else ""
        slash = isinstance(prompt, str) and prompt.lstrip().startswith("/")
        text = SEAT.format(seat=seat) if slash else ENTRY + " " + SEAT.format(seat=seat)
        json.dump({"hookSpecificOutput": {"hookEventName": name, "additionalContext": text}}, sys.stdout)
    except Exception:  # never break a prompt or a subagent start
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
