#!/usr/bin/env python3
"""Optional Claude Code hook (UserPromptSubmit, SubagentStart): a short reminder of the entry skill.

Adds one text of at most 400 characters to the context and never blocks. An automatic notice (a background
task that ended, a message of another agent) is no new task and gets nothing. entry_gate.py is what acts.
A session in a folder the local configuration ignores gets nothing. SKILLS_GATE=off turns it off.

Usage: skill_reminder.py   (reads the hook JSON on stdin; settings: harness/settings.example.json)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from agent_state import folder_rules, run_hook  # noqa: E402
from entry_gate import repository  # noqa: E402

TEXT = ("New task: first call its entry skill with the Skill tool. A change: deliver-task, or fast-lane when it is "
        "small. Many tickets: ship-wave. Read-only: study. Reviewing: review. Then call each skill of the lane at "
        "its step. The first edit in a git repository is denied without the entry skill of a change. A question, "
        "or a task already open, needs none.")

# UserPromptSubmit also runs for a background task that ends and for a message of another agent
NOTICES = ("<task-notification>", "<agent-message ", "<cross-session-message ", "[SYSTEM NOTIFICATION",
           "Another Claude session sent a message")


def handle(event):
    name = event["hook_event_name"]
    if name == "UserPromptSubmit" and (event.get("prompt") or "").lstrip().startswith(NOTICES):
        return None
    cwd = os.path.realpath(event.get("cwd") or "/")
    if name not in ("UserPromptSubmit", "SubagentStart") or folder_rules(cwd, *filter(None, [repository(cwd)]))[1]:
        return None
    return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": TEXT}}


if __name__ == "__main__":
    sys.exit(run_hook(handle))
