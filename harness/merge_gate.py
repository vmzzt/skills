#!/usr/bin/env python3
"""Optional Claude Code PreToolUse hook (Bash): a pull request merges through tools/merge-pr.py.

Refuses a raw `gh pr merge`, `gh pr -R OWNER/REPO merge` or `gh api .../pulls/N/merge` that writes, and
the message names the tool, which checks the CI, the verdict and the reviewer first. The command is read
by its words (shell_words.py): a text, a comment or a heredoc that cites a merge passes. It asks GitHub
nothing. A folder the local configuration ignores merges its own way. A broken event passes;
SKILLS_GATE=off turns it off.

Usage: merge_gate.py   (reads the hook JSON on stdin; settings: harness/settings.example.json)
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
from agent_state import folder_rules, run_hook  # noqa: E402
from entry_gate import repository  # noqa: E402

TOOL = os.path.join(os.path.dirname(HERE), "tools", "merge-pr.py")
MERGE_PATH = re.compile(r"(^|/)pulls/[^/]+/merge$")
FIELDS = {"-f", "--raw-field", "-F", "--field", "--input"}
API_VALUE_OPTS = FIELDS | {"-X", "--method", "-H", "--header", "-q", "--jq", "-t", "--template", "--hostname",
                           "-p", "--preview", "--cache"}


def is_raw_merge(words):
    if os.path.basename(words[0]) != "gh" or {"-h", "--help"} & set(words):
        return False
    if words[1:2] == ["pr"]:
        i = 2
        while i < len(words) and words[i].startswith("-"):
            i += 2 if words[i] in ("-R", "--repo") else 1
        return words[i:i + 1] == ["merge"]
    if words[1:2] != ["api"]:
        return False
    method, writes, merges, i = "", False, False, 2
    while i < len(words):
        w = words[i]
        name, _, value = w.partition("=")
        if name in API_VALUE_OPTS:
            step = 1 if "=" in w else 2
            value = value or "".join(words[i + 1:i + 2])
            writes = writes or name in FIELDS
            method = value if name in ("-X", "--method") else method
            i += step
            continue
        if w.startswith("-X"):
            method = w[2:]
        elif MERGE_PATH.search(w):
            merges = True
        i += 1
    return merges and (method.upper() not in ("", "GET") or not method and writes)


def handle(event):
    text = event["tool_input"]["command"]
    if "merge" not in text:
        return None
    from shell_words import commands
    cwd = event.get("cwd") or "/"
    folders = [c.cwd or cwd for c in commands(text, cwd) if is_raw_merge(c.words)]
    real = [os.path.realpath(f) for f in folders]
    if all(folder_rules(f, *filter(None, [repository(f)]))[1] for f in real):
        return None
    why = (f"Merge with the tool, not with raw gh: python3 {TOOL} --repo OWNER/REPO --pr N. It merges the "
           "checked head only with a green CI and an independent APROVADO for that head. "
           "A reviewer outside this machine or an owner OK has its own option: see --help.")
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": why}}


if __name__ == "__main__":
    sys.exit(run_hook(handle))
