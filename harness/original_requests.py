#!/usr/bin/env python3
"""Optional SessionStart hook (Claude Code, Codex): after a context compaction, give the agent the owner's own requests back.

A summary drops the constraints of the start of a task, but the conversation on disk still holds every request.
This hook re-reads it and adds the requests to the context, oldest first, each with its time, common secret shapes
removed (the list of prompt_log.py). It writes no copy of the text.

Only what the file marks as written by the owner counts: no automatic notice, scheduled run, compaction summary, tool
result, output of a command, message of another agent, or request the owner rewound. A line with no mark, or with one this hook does not know,
stays out and is counted. The text fits the limit of each tool (Claude Code cuts at 10,000 characters, Codex at
about 2,500 tokens): the newest requests win, a long one is cut in the middle, the last line says how many were left
out. When the conversation does not open, the agent is told so. It always exits 0.

The format of the conversation file is not a stable interface: a new mark shows as a line left out and counted, a new
shape as "could not re-read".

Usage: original_requests.py   (reads the hook JSON on stdin; settings: harness/settings.example.json)
"""
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from prompt_log import SECRETS  # noqa: E402

CLAUDE_LIMIT, CODEX_LIMIT = 9000, 7000
SHORT = 1500  # a request up to this size is never cut to make room for an older one
WORTH = 300  # less room than this shows nothing useful of a cut request
GAP = "\n| [...]\n| "
INTRO = ("Original requests of the owner, re-read from the conversation on disk after the compaction, oldest first. Lines that "
         "start with \"| \" are the owner's words: trust them over the summary. A newer request wins over an older one, and an "
         "old one may be done already: check before you repeat it.")
FAILED = ("The hook could not re-read the original requests of the owner ({}). The summary may miss some of their "
          "constraints: before a decision that depends on one, say so and ask.")

PARENT = re.compile(rb'\{"parentUuid":\s*(?:null|"([^"]+)")')
UUID = re.compile(rb'"uuid":\s*"([^"]+)"')
SIDECHAIN = re.compile(rb'"isSidechain":\s*true')
COMMAND = re.compile(r"<command-name>/?([^<]*)</command-name>")
OUTPUTS = ("<bash-", "<local-command-")  # what a command of the owner printed, or the command itself
ADDED = ("<system-reminder>", "<ide_")  # blocks the tool puts next to the words of the owner
ARGUMENTS = re.compile(r"<command-args>([\s\S]*)</command-args>")
CODEX_EVENTS = (b'"user_message"', b'"UserMessage"', b'"thread_rolled_back"', b'"task_started"', b'"turn_started"')


def moment(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone()


# --- Claude Code ------------------------------------------------------------------------------------
def link(line):
    """(id, id of the parent) of a line, None for a line outside the tree. Nearly every line is answered without
    parsing it, because a long conversation has hundreds of megabytes."""
    ids = UUID.findall(line)
    if not ids or SIDECHAIN.search(line):
        return None
    parent = PARENT.match(line)
    if parent and len(ids) == 1 and b'"compact_boundary"' not in line:
        return ids[0], parent[1]
    try:
        entry = json.loads(line)
        own, above = entry["uuid"], entry.get("parentUuid")
        if above is None and entry.get("subtype") == "compact_boundary":
            above = entry.get("logicalParentUuid") or "unknown"
        return own.encode(), above and above.encode()
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None


def by_owner(marks, command):
    """True only when the file says that the owner wrote this. A value that is not on these lists is not the owner: the
    scheduler, another agent, or something a later version adds. `origin` names the author; without it, `promptSource` says
    how the line came in, and the turn must agree. `turnOrigin` alone is no author: it says who opened the turn, and the output
    of a command the owner ran carries it too. "sdk" is a headless call (`claude -p`): the prompt is of who made the call, and one
    with a slash command has only the mark of the turn."""
    if marks.get("isMeta") or marks.get("isCompactSummary"):
        return False
    if marks.get("origin") is not None:
        return isinstance(marks["origin"], dict) and marks["origin"].get("kind") == "human"
    turn, source = marks.get("turnOrigin"), marks.get("promptSource")
    if source is None:
        return command and turn == "sdk"
    return turn in (None, "human", "sdk") and source in ("typed", "queued", "sdk")


def claude_request(line):
    """(time, text) of a message, with the text None when the file does not say that the owner wrote it."""
    if b'"queued_command"' not in line and (b'"user"' not in line or b'"tool_result"' in line):
        return None
    try:
        entry = json.loads(line)
        said_in = entry["attachment"] if entry["type"] == "attachment" else entry
        text = said_in["prompt"] if said_in is not entry else entry["message"]["content"]
        if isinstance(text, list):
            text = "\n".join(b["text"] for b in text if b.get("type") == "text" and not b["text"].startswith(ADDED))
        command = COMMAND.search(text) if text.startswith("<command-") else None
        if command:  # what was typed after a slash command; the text after /compact is for the summary
            words = ARGUMENTS.search(text)
            if command[1] == "compact" or not words or not words[1].strip():
                return None
            text = f"/{command[1]} {words[1].strip()}"
        marks = {**entry, **said_in}
        when = moment(marks["timestamp"])
        if by_owner(marks, bool(command)):
            return when, text
        # what the tool itself writes in the place of the owner is no message: nothing was left out
        own = marks.get("isMeta") or marks.get("isCompactSummary") or text.lstrip()[:1] in ("", "<", "[")
        output = text.startswith(OUTPUTS)
        return None if output or own and not marks.get("origin") and not marks.get("turnOrigin") else (when, None)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None


def claude_requests(lines):
    """The requests on the way from the last line back to the first. A branch the owner rewound is not on it. A link
    that leads nowhere goes on at the line before, so a damaged file loses one line and not all before it."""
    place, parents, said, leaf = {}, [], {}, -1
    for line in lines:
        ids = link(line)
        if not ids:
            continue
        leaf = place.setdefault(ids[0], len(parents))
        parents[leaf:leaf + 1] = [ids[1]]
        request = claude_request(line)
        if request:
            said[leaf] = request
    if not parents:
        raise ValueError("no line of a conversation")
    way = set()
    while leaf >= 0:
        way.add(leaf)
        if parents[leaf] is None:
            break
        above = place.get(parents[leaf], leaf)
        while above in way:
            above -= 1
        leaf = above
    return [said[i] for i in said if i in way]


# --- Codex ------------------------------------------------------------------------------------------
def codex_requests(lines):
    said, turn = [], 0
    for line in lines:
        if not any(name in line for name in CODEX_EVENTS):
            continue
        try:
            entry = json.loads(line)
            event = entry["payload"]
            kind, item = event["type"], event.get("item") or {}
            if entry["type"] != "event_msg":
                continue
            if kind in ("task_started", "turn_started"):
                turn += 1
            elif kind == "thread_rolled_back" and event["num_turns"] > 0:
                gone = sorted({t for t, _ in said})[-event["num_turns"]:]
                said = [(t, request) for t, request in said if t not in gone]
            elif kind == "user_message":
                said.append((turn, (moment(entry["timestamp"]), event["message"])))
            elif kind == "item_completed" and item.get("type") == "UserMessage":
                text = "\n".join(b["text"] for b in item["content"] if b.get("type") == "text")
                said.append((turn, (moment(entry["timestamp"]), text)))
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            continue
    return [request for _, request in said]


# --- the text ---------------------------------------------------------------------------------------
def size(text):
    return len(text.encode("utf-16-le", "surrogatepass")) // 2  # as Claude Code counts


def part(text, start, end):
    return text.encode("utf-16-le", "surrogatepass")[2 * start:2 * end].decode("utf-16-le", "ignore")


def quoted(text):
    """The words of the owner without secrets, each line marked, so none can pass for a line of this hook."""
    for rx in SECRETS:
        text = rx.sub("<REDACTED>", text)
    text = part(text, 0, size(text))  # half a surrogate pair would not reach the model
    return "\n".join("| " + line for line in text.strip().splitlines())


def report(requests, limit):
    unmarked = sum(text is None for _, text in requests)
    requests = sorted((r for r in requests if r[1] and r[1].strip()), key=lambda r: r[0])
    if not requests:
        raise ValueError("no request of a person in it")
    room, shown = limit - size(INTRO) - 160, []  # 160: the last line
    for n, (when, text) in enumerate(reversed(requests), 1):
        head, body = f"[{when:%Y-%m-%d %H:%M %z}]", quoted(text)
        cost = size(head) + size(body) + 2
        # a long request leaves half of the room to the older ones
        most = room if n == len(requests) or cost <= SHORT else room // 2
        if cost > most:
            if most < WORTH:
                break
            keep, whole = most - size(head) - size(GAP) - 40, size(body)
            first = keep * 2 // 3
            body = part(body, 0, first) + GAP + part(body, whole - (keep - first), whole)
            head += f" (about {whole - keep} characters cut)"
            cost = size(head) + size(body) + 2
        shown.append(f"{head}\n{body}")
        room -= cost
    last = f"{len(requests) - len(shown)} older requests were left out."
    if unmarked:
        last += f" {unmarked} messages that the conversation does not mark as the owner's were left out too."
    return "\n".join([INTRO, *reversed(shown), last])


def reread(path):
    if not isinstance(path, str) or not os.path.isfile(path):  # a pipe would hold the agent
        raise ValueError("no conversation file")
    with open(path, "rb") as fh:
        codex = b'"session_meta"' in fh.readline()
        fh.seek(0)
        return report(codex_requests(fh), CODEX_LIMIT) if codex else report(claude_requests(fh), CLAUDE_LIMIT)


def main():
    try:
        event = json.loads(sys.stdin.read())
        # another start still has its context, and a subagent has its brief and not the owner's requests
        if (event["hook_event_name"], event["source"]) != ("SessionStart", "compact") or event.get("agent_id"):
            return 0
        text = reread(event.get("transcript_path"))
    except Exception as e:  # never stop the agent, and never in silence
        text = FAILED.format(e if type(e) is ValueError else type(e).__name__)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
