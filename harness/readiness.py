"""The ready card, for entry_gate.py: in doubt the agent does not do it, it asks.

A task starts when `ready.py check` (skill task-intake) passes its card: who reads the result, format, size,
what goes in, what stays out, how to know it is finished. This module reads the card in the Bash line that
checks it, with the rules of ready.py itself, so an agent cannot say it passed. It keeps only fixed words:
`ready` (with the document formats the card names), `asked` (the open points), `held` and `let_go`.

The card counts from the last entry skill on: each task has its own. A question stays open until a card passes.
A subagent is covered by the card of the main session, which needed one to launch it, until the subagent has a
question of its own.
"""
import fnmatch
import json
import os
import re

import agent_state as state
from shell_words import commands

HERE = os.path.dirname(os.path.realpath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "core", "workflow", "task-intake", "scripts", "ready.py")
MAX_ROUNDS = 2
ROUND_SECONDS = 3
# the first verb in the name of a tool: one that only reads never waits, whatever pattern the configuration has
VERB = re.compile(r"(?:^|_)(?:(?P<reads>get|list|read|search|find|fetch|query|view|describe|download)|create|update|send|"
                  r"schedule|reply|forward|publish|complete|upload|post|add|edit)(?=_|$)")
# programs that write the document they are given the name of; any other program may only read it
MAKERS = {"pandoc", "soffice", "libreoffice", "weasyprint", "wkhtmltopdf", "typst", "google-chrome", "chrome", "chromium",
          "chromium-browser", "python", "python3", "node"}
ONLY_THE_SHELL = re.compile(r"[*?$\[]|://")  # a glob, a variable or an address: no name of a file here
# what the intake writes before there is a card: the matrix, the brief and the card
INTAKE = re.compile(r"/\.agent/|[/-](?:card\.json|brief\.md)$")
NOT_THIS = re.compile(r"\b(?:not|never|without|sem|n[ãa]o|nem|nunca)\b|\bno \.")


def load_ready():
    import importlib.util  # here, not above: only the check of a card pays for it
    spec = importlib.util.spec_from_file_location("ready", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- the card ---------------------------------------------------------------------------------------
def cards(ready, text, cwd):
    """(card, folder) of each `ready.py check` of a Bash line. A card the line itself holds (the argument, a
    heredoc) is read there, because its file does not exist yet; the others from their file."""
    for cmd in commands(text, cwd):
        names = [os.path.basename(w) for w in cmd.words]
        after = cmd.words[names.index("ready.py") + 1:] if "ready.py" in names else []
        if len(after) != 2 or after[0] != "check":
            continue
        folder, arg = cmd.cwd or cwd, after[1]
        try:
            if arg.lstrip().startswith("{"):
                yield ready.parse(arg), folder
            else:
                yield card_in(ready, text) or ready.read_card(os.path.join(folder, os.path.expanduser(arg)), None), folder
        except ready.CardError:
            pass  # ready.py says what is wrong with it


def card_in(ready, text):
    """The last JSON object of a text that has the six fields, None without one."""
    found, decoder, i = None, json.JSONDecoder(), text.find("{")
    while i >= 0:
        try:
            obj, end = decoder.raw_decode(text, i)
        except ValueError:
            end = i + 1
        else:
            found = obj if set(ready.FIELDS) <= set(obj) else found
        i = text.find("{", end)
    return found


def key(ready, name):
    """A point as the state keeps it: one of the six names, or the hash of the name of a decision."""
    import hashlib
    return name if name in ready.FIELDS else "#" + hashlib.sha256(name.encode()).hexdigest()[:8]


def pending(records):
    """The points asked and not answered yet."""
    points = []
    for r in records:
        points = [] if r["kind"] == "ready" else points + r["points"] if r["kind"] == "asked" else points
    return points


def formats(shape, documents):
    """The document extensions a format asks for; what it refuses ("not a .docx") is not one."""
    asks = " ".join(clause for clause in re.split(r"[,;()]", shape.lower()) if not NOT_THIS.search(clause))
    return [e for e in documents if re.search(r"(?<!\w)" + re.escape(e) + r"(?!\w)", asks)]


def said(points):
    return ", ".join(sorted({"a decision" if p.startswith("#") else p for p in points}))


def read_cards(event, rules):
    """Records each card the call checks. The reason to refuse one, "" when none is refused: after a question,
    only the answer of the owner opens the gate, not a source found later."""
    ready, (session, agent) = load_ready(), state.who(event)
    for card, folder in cards(ready, event["tool_input"]["command"], event.get("cwd") or "/"):
        if ready.problems(card, folder):
            continue
        asked, points = ready.asked(card), ready.points(card)
        if asked:
            state.add(session, agent, "asked", points=[key(ready, n) for n in asked])
            continue
        values = {n: ready.known(f) for n, f in points.items()}
        answered = {key(ready, n) for n, v in values.items() if v and v[1] == "answer"}
        waiting = set(pending(this_task(state.read(session, agent), rules))) - answered
        if waiting:
            return open_question(waiting)
        state.add(session, agent, "ready", formats=formats((values["format"] or [""])[0], rules["documents"]))
    return ""


# --- what needs one -----------------------------------------------------------------------------------
def extension(path):
    return os.path.splitext(path)[1][1:].lower()


def texts(data):
    """Every text of a tool input, at any depth."""
    if isinstance(data, str):
        yield data
    for item in data.values() if isinstance(data, dict) else data if isinstance(data, list) else ():
        yield from texts(item)


def makes_document(cmd, cwd, documents):
    """True for a converter or a script that names a document which is not there yet. An office converter to
    pdf is not one: it is how an agent looks at the pages."""
    words, folder = cmd.words, cmd.cwd or cwd
    if os.path.basename(words[0]) not in MAKERS:
        return False
    for before, word in zip(words, words[1:]):
        name = word.partition("=")[2] or word  # --output=r.docx
        made = name.partition(":")[0] if before == "--convert-to" else ""  # docx, or docx:filter
        if made in documents and made != "pdf":
            return True
        if extension(name) in documents and not ONLY_THE_SHELL.search(name) and not os.path.exists(os.path.join(folder, name)):
            return True
    return "--print-to-pdf" in words and "pdf" in documents


def deliveries(event, rules):
    """(folder, extension) of what the call launches, sends or makes; the extension only of a document it sends."""
    tool, data, cwd = event["tool_name"], event["tool_input"], event.get("cwd") or "/"
    documents = rules["documents"]
    if tool in rules["dispatch"]:
        return [] if data.get("subagent_type") in rules["read_only_agents"] else [(cwd, "")]
    if tool in ("Write", "Edit", "NotebookEdit"):
        path = os.path.join(cwd, data.get("file_path") or data["notebook_path"])
        return [(os.path.dirname(path), "")] if extension(path) in documents else []
    if tool == "Bash":
        text = data["command"]
        if not any(d in text for d in documents):
            return []
        return [(c.cwd or cwd, "") for c in commands(text, cwd) if makes_document(c, cwd, documents)]
    verb = VERB.search(tool.rsplit("__", 1)[-1])
    if verb and verb["reads"] or not any(fnmatch.fnmatchcase(tool, p) for p in rules["deliver"]):
        return []
    sent = {extension(t) for t in texts(data) if len(t) < 4096 and extension(t) in documents
            and os.path.isfile(os.path.join(cwd, os.path.expanduser(t)))}
    return [(cwd, e) for e in sorted(sent)] or [(cwd, "")]


# --- the gate -------------------------------------------------------------------------------------------
def this_task(records, rules):
    """The records since the last entry skill, core or house."""
    starts = [i for i, r in enumerate(records, 1) if r["kind"] == "skill" and r["name"] in rules["entries"]]
    return records[starts[-1] if starts else 0:]


def open_question(points):
    return (f"The owner was asked about: {said(points)}. A question does not open this gate. Wait for the answer, write it in the "
            'card as ["<the answer>", "answer"] and run ready.py check again. The owner asked for something else instead? What that '
            "request says is the answer. No owner here? Report the question and stop.")


def no_card(extension_):
    first = (f"The card of this task does not name .{extension_} as the format its reader wants." if extension_ else
             "No ready card for this task yet.")
    return (f"{first} In doubt you do not do it, you ask. Run: python3 {SCRIPT} check '<card>' (--help shows one; or a saved file): "
            "who reads it, format, size, what goes in, what stays out, how to know it is done, each with where it came from. A doubt "
            "that changes the result gives you one question for the owner. Then repeat this call.")


def hold(event, rules, now, ext=""):
    """The reason to hold the call, "" when it goes on."""
    if INTAKE.search("/" + (event["tool_input"].get("file_path") or "")):
        return ""
    session, agent = state.who(event)
    records = state.read(session, agent)
    points = pending(records)
    if points:
        return open_question(points)
    mine = this_task(records, rules)
    passed = [r for r in mine if r["kind"] == "ready"]
    if not passed and agent != "main":
        passed = [r for r in state.read(session, "main") if r["kind"] == "ready"]
    if any(r["kind"] == "let_go" for r in mine) or passed and (not ext or ext in passed[-1].get("formats", [])):
        return ""
    rounds = [r["at"] for r in mine if r["kind"] == "held"]
    if rounds and 0 <= now - rounds[-1] < ROUND_SECONDS:
        return no_card(ext)
    if len(rounds) < MAX_ROUNDS:
        state.add(session, agent, "held", at=now)
        return no_card(ext)
    state.add(session, agent, "let_go")
    return ""
