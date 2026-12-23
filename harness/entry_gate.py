#!/usr/bin/env python3
"""Optional Claude Code hook: no change inside a git repository before the entry skill of a lane.

Events: PreToolUse (Skill, Write, Edit, NotebookEdit, Bash, and the tools of the optional parts) and UserPromptExpansion (a /skill the owner
types never reaches PreToolUse).
  - A skill call is recorded for its agent (agent_state.py). No transcript is read.
  - The first Write, Edit, NotebookEdit or git command that commits (MAKES_COMMITS) inside a git repository needs deliver-task,
    fast-lane or ship-wave recorded for that agent, or a house name the local configuration accepts in
    that folder. Without one the call is denied and the message says which skill to call. A review or a
    study gives no pass: a reviewer reports, it does not fix.
  - After 2 denied rounds the agent is released and `gave_up` is recorded. The parallel calls of one
    answer are one round (agent_state.refuse).
  - With `"ready": {"on": true}` in the configuration, the first change after the entry skill, a dispatch of
    a subagent, a tool that reaches a person and a new document also need a card that ready.py passes
    (readiness.py). An open question is not released: only the answer of the owner opens it.
  - With a switch of `steps` on in the configuration, a step that was skipped is asked before a push, a message to a person
    or one review round too many (steps.py).
  - Not covered: a file outside a git repository, an ignored folder, a clone in a temp folder, a commit
    in a folder only the shell knows, a file written by a Bash command (its commit is).
A broken event, state or configuration lets the call pass. SKILLS_GATE=off turns the gates off.

Usage: entry_gate.py   (reads the hook JSON on stdin; settings: harness/settings.example.json)
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import agent_state as state  # noqa: E402

MAKES_COMMITS = {"commit", "merge", "rebase", "cherry-pick", "revert", "am", "pull", "commit-tree"}
# forms that write no commit; `pull` (an update) and `commit-tree` (moves no branch) are no change either
NOT_A_CHANGE = {"-h", "--help", "--dry-run", "--no-commit", "-n", "--ff-only", "--abort", "--quit"}
GIT_VALUE_OPTS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--exec-path"}


def temp_folders():
    """Where a clone is throwaway: $SKILLS_GATE_TEMP, else the temp folders of the system and of the tool."""
    own = os.environ.get("SKILLS_GATE_TEMP")
    found = own.split(os.pathsep) if own else [os.environ.get(k) for k in ("CLAUDE_CODE_TMPDIR", "TMPDIR")] + ["/tmp"]
    return [os.path.realpath(f) for f in found if f]


def git_folder(folder):
    """The git folder of the repository that holds `folder`, "" outside one. A worktree belongs to the repository its
    .git file points to, wherever the worktree is."""
    while not os.path.exists(os.path.join(folder, ".git")):
        parent = os.path.dirname(folder)
        if parent == folder:
            return ""
        folder = parent
    git = os.path.join(folder, ".git")
    if os.path.isfile(git):
        with open(git, encoding="utf-8", errors="replace") as fh:
            git = os.path.realpath(os.path.join(folder, fh.read().partition("gitdir:")[2].strip()))
    return git


def repository(folder):
    """The git folder of the repository that holds `folder`; "" outside one and in a clone in a temp folder."""
    git = git_folder(folder)
    return "" if any(git.startswith(t.rstrip(os.sep) + os.sep) for t in temp_folders()) else git


def commit_folder(cmd):
    """Folder of a git command that commits, "" when it does not or its folder is unknown."""
    words, folder, i = cmd.words, cmd.cwd, 1
    if os.path.basename(words[0]) != "git":
        return ""
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "-C" and i + 1 < len(words):
            # an unknown folder stays unknown for a relative -C: "/$" never exists
            folder = os.path.join(folder or "/$", os.path.expanduser(words[i + 1]))
        i += 2 if words[i] in GIT_VALUE_OPTS else 1
    verb, options = "".join(words[i:i + 1]), set(words[i + 1:])
    if verb not in ("cherry-pick", "revert"):
        options -= {"-n"}  # "no commit" only for these two
    if verb not in MAKES_COMMITS - {"pull", "commit-tree"} or options & NOT_A_CHANGE:
        return ""
    return folder if folder and os.path.isdir(folder) else ""


def targets(tool, data, cwd):
    """(kind, path) of each change the call makes."""
    if tool == "Bash":
        text = data["command"]
        if "git" not in text:
            return []
        from shell_words import commands
        return [("commit", f) for f in map(commit_folder, commands(text, cwd)) if f]
    if tool not in ("Write", "Edit", "NotebookEdit"):
        return []
    file = data.get("file_path") or data["notebook_path"]
    return [("edit", os.path.dirname(os.path.join(cwd, file)))]


def denial(extra):
    names = ", ".join([*extra, "fast-lane (small)", "deliver-task (any other change)", "ship-wave (many tickets)"])
    return ("No entry skill yet: before the first change in this repository, call one with the Skill tool: "
            + names + ". It gives the lane and its steps; then repeat this call. "
            "Reviewing or studying? Report the change instead, and keep notes outside the repository.")


def is_ignored(folder):
    folder = os.path.realpath(folder)
    return state.folder_rules(folder, *filter(None, [repository(folder)]))[1]


def since_entry(records, extra=()):
    """The records of the current task: from the last entry skill on, core or house."""
    starts = [i for i, r in enumerate(records) if r["kind"] == "skill" and r["name"] in {*state.ENTRY, *extra}]
    return records[starts[-1] if starts else 0:]


def skipped_step(event, now):
    """The reason to hold a call whose step of the chain was skipped, None when it goes on."""
    if event["tool_name"] == "Bash" and not any(w in event["tool_input"]["command"] for w in ("push", "create", "review", "ready.py")):
        return None  # nearly every command: nothing to read
    rules = state.step_rules()
    if not rules:
        return None
    from steps import missed
    return missed(event, rules, now) or None


def undelivered(event, rules, now):
    """The reason to hold what the call launches, sends or makes, None when it goes on."""
    import readiness
    for folder, ext in readiness.deliveries(event, rules):
        why = "" if is_ignored(folder) else readiness.hold(event, rules, now, ext)
        if why:
            return why
    return None


def check(event, now):
    (session, agent), tool = state.who(event), event["tool_name"]
    if tool == "Skill":
        state.add_skill(session, agent, event["tool_input"]["skill"], event["tool_input"].get("args"), now)
        return None
    records, rules = None, state.ready_rules()
    if rules and tool == "Bash" and "ready.py" in event["tool_input"]["command"]:
        from readiness import read_cards
        why = read_cards(event, rules, now)
        if why and not is_ignored(event.get("cwd") or "/"):
            return why
    for kind, folder in targets(tool, event["tool_input"], event.get("cwd") or "/"):
        folder = os.path.realpath(folder)
        git = repository(folder)
        if not git:
            continue
        extra, ignored = state.folder_rules(folder, git)
        if ignored:
            continue
        records = state.read(session, agent) if records is None else records
        kinds = {r["kind"] for r in records}
        task = {r["kind"] for r in since_entry(records, extra)}
        called = {r["name"] for r in records if r["kind"] == "skill"}
        if not called & {*state.ENTRY, *extra} and "gave_up" not in kinds:
            if state.refuse(session, agent, "denied", "gave_up", now):
                return denial(extra)
            records.append({"kind": "gave_up"})
        if rules:
            from readiness import hold
            why = hold(event, rules, now)
            if why:
                return why
        if kind not in task:  # once per task: the publish step asks what changed since the entry skill
            state.add(session, agent, kind, at=now)
            records.append({"kind": kind})
    return (undelivered(event, rules, now) if rules else None) or skipped_step(event, now)


def handle(event, now=None):
    if not isinstance(event["session_id"], str):
        raise ValueError("no session_id")
    if event["hook_event_name"] == "UserPromptExpansion":
        state.add_skill(event["session_id"], "main", event["command_name"], event.get("command_args"))
        return None
    why = check(event, time.time() if now is None else now)
    return why and {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                           "permissionDecisionReason": why}}


if __name__ == "__main__":
    sys.exit(state.run_hook(handle))
