"""The ready card, for entry_gate.py: in doubt the agent does not do it, it asks.

A task starts when `ready.py check` (skill task-intake) passes its card: who reads the result, format, size,
what goes in, what stays out, how to know it is finished. This module reads the card in the Bash line that
checks it, with the rules of ready.py itself, so an agent cannot say it passed. It keeps only fixed words:
`ready` (with the document formats the card names), `asked` (the open points), `held` and `let_go`.

The card counts from the last entry skill on: each task has its own. A question stays open until a card passes, and
an answer counts only after a new message of the owner in the transcript (of who launched it, for a subagent).
A subagent is covered by the main session, which needed a card or was let go to launch it, until the subagent has a
question of its own.
"""
import fnmatch
import json
import os
import re
from datetime import datetime, timezone

import agent_state as state
from shell_words import commands

HERE = os.path.dirname(os.path.realpath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "core", "workflow", "task-intake", "scripts", "ready.py")
STAMP = re.compile(r'"timestamp":\s*"([^"]{19,40})"')
UNREAD = ("The gate cannot read this card, so a READY would open nothing. Give it on the command line or in a file saved before "
          "this call: no pipe, no shell variable, no file this same call writes.")
# the first verb in the name of a tool: one that only reads never waits, whatever pattern the configuration has
VERB = re.compile(r"(?:^|_)(?:(?P<reads>get|list|read|search|find|fetch|query|view|describe|download)|create|update|send|"
                  r"schedule|reply|forward|publish|complete|upload|post|add|edit)(?=_|$)")
# programs that write the document they are given the name of; any other program may only read it
MAKERS = {"pandoc", "soffice", "libreoffice", "weasyprint", "wkhtmltopdf", "typst", "google-chrome", "chrome", "chromium",
          "chromium-browser", "python", "python3", "node"}
INTERPRETER = re.compile(r"python[\d.]*|node|perl|ruby|php")
RUNNERS = {"uv", "poetry", "pipenv", "pdm", "conda"}  # they run the interpreter named after them
CODE_FLAGS = {"-c", "-e", "--eval", "-r"}
# code that writes something; without one of these it only reads or cites the document
WRITES = re.compile(r"(?<!stdout\.)(?<!stderr\.)write\w*\(|save\w*\(|to_(?:csv|excel)\(|(?<!load_)workbook\(|\.(?:output|build)\(|export|"
                    r"""subprocess|system\(|["'][rwax]*[wax+][bt+]*["']""", re.I)
LITERAL = re.compile(r"""(["'`])((?:(?!\1)[^\n])+)\1""")
# the owner asks for something that a person will read, and the words that say its format
ASKS = (r"(?<!n[aã]o )(?<!n[aã]o precisa )(?<!n[aã]o quero )(?<!don't )(?:preciso|precisamos|quero|queria|gostaria|ger(?:a|e|ar)|fa(?:z|[cç]a|zer)|mont(?:a|e|ar)|cri(?:a|e|ar)|mand(?:a|e|ar)|envi(?:a|e|ar)|"
        r"prepar(?:a|e|ar)|escrev(?:e|a|er)|export(?:a|e|ar)|elabor(?:a|e|ar)|me d[aáê]|need|want|make|create|generate|send|prepare|write|export|build|"
        r"give|draft)")
THING = (r"(?:relat[oó]rios?|planilhas?|documentos?|apresenta[cç](?:[aã]o|[oõ]es)|reports?|spreadsheets?|documents?|presentations?|slide decks?)")
# "put it in the spreadsheet" and "a comment on the report" ask for another thing
PLACE = r"(?:na|no|nas|nos|ao|à|pela|pelo|sobre|com|que|in|into|on|about|with|from|to|that)"
# what is on a screen or in the code of a product, not in the hands of a person
PRODUCT = r"(?:telas?|p[aá]ginas?|bot[aãoõ]\w*|rotas?|endpoints?|m[oó]dulos?|componentes?|pages?|screens?|buttons?|routes?|modules?|components?|features?|tests?|testes?)"
DELIVERY = re.compile(rf"\b{ASKS}\b(?:[ ,]+(?!{PRODUCT}\b|{PLACE}\s)[^\W\d]+){{0,4}}?\s+{THING}\b(?!\s+{PRODUCT}\b)|\bpara (?:eu )?anexar\b|\bto attach\b", re.I)
SAID = re.compile(r"\b(?:csv|docx?|odt|pdf|pptx?|xlsx?|word|excel|powerpoint|markdown|md|html|txt|json|texto|text|chat|linhas?|lines?|"
                  r"bullets?|t[oó]picos|slack|artifact|artefato|google docs?|google sheets?)\b", re.I)
# a folder or a file that is not for a person: tests, fixtures, logs, metrics, caches
MACHINE = re.compile(r"(?:^|[_.-])(?:tests?|testes?|testdata|specs?|fixtures?|mocks?|samples?|logs?|metrics?|metricas?|m[eé]tricas?|bench\w*|lat|"
                     r"latenc\w*|traces?|cache|build|dist|coverage|node_modules)(?:$|[_.-])", re.I)
MAX_TAIL = 64_000_000  # how far back a transcript is read for the last request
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
    heredoc) is read there, because its file does not exist yet; the others from their file. The card is None when
    the script of this repository gets one that only the shell knows."""
    for cmd in commands(text, cwd):
        names = [os.path.basename(w) for w in cmd.words]
        at = names.index("ready.py") if "ready.py" in names else len(names)
        if cmd.words[at + 1:at + 2] != ["check"] or len(cmd.words) != at + 3:
            continue
        folder, arg = cmd.cwd or cwd, cmd.words[-1]
        file = os.path.join(folder, os.path.expanduser(arg))
        try:
            if arg.lstrip().startswith("{"):
                yield ready.parse(arg), folder
            else:
                yield card_in(ready, text) or ready.read_card(file), folder
        except ready.CardError:  # ready.py says what is wrong with a card it can open
            if not arg.lstrip().startswith("{") and not os.path.isfile(file) and cmd.words[at].endswith("task-intake/scripts/ready.py"):
                yield None, folder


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


def question_key(card, field):
    """What makes a question the same one when its card is checked again: the request and the options, hashed."""
    import hashlib
    words = [" ".join(t.lower().split()) for t in (card["request"], *sorted(field["options"]))]
    return hashlib.sha256("\n".join(words).encode()).hexdigest()[:8]


def asked_first(records):
    """{point: when its question was first asked}. To check the open card again asks nothing new; another request, other
    options or a card that passed in between make a new question."""
    first, now = {}, {}
    for r in records:
        if r["kind"] == "ready":
            first = {}
        elif r["kind"] == "asked":
            for point, question in zip(r["points"], r.get("questions") or [""] * len(r["points"])):
                now[point] = first.setdefault((point, question), r.get("at", 0))
    return now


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


def read_cards(event, rules, now):
    """Records each card the call checks. The reason to refuse one, "" when none is refused: after a question,
    only the answer of the owner opens the gate, not a source found later nor an answer nobody gave."""
    ready, (session, agent) = load_ready(), state.who(event)
    for card, folder in cards(ready, event["tool_input"]["command"], event.get("cwd") or "/"):
        if card is None:
            return UNREAD
        if ready.problems(card, folder):
            continue
        asked, points = ready.asked(card), ready.points(card)
        if asked:
            state.add(session, agent, "asked", points=[key(ready, n) for n in asked],
                      questions=[question_key(card, f) for f in asked.values()], at=now)
            continue
        values = {n: ready.known(f) for n, f in points.items()}
        answered = {key(ready, n) for n, v in values.items() if v and v[1] == "answer"}
        records = state.read(session, agent)
        waiting = set(pending(this_task(records, rules))) - answered
        if waiting:
            return open_question(waiting)
        why, checked = no_answer(event, answered, records)
        if why:
            return why
        shape, origin = values["format"] or ("", "")
        asked_for = [] if origin in ("house", "memory") else formats(shape, rules["documents"])
        state.add(session, agent, "ready", formats=asked_for, **({} if checked else {"answer": "not checked"}))
    return ""


# --- the answer ------------------------------------------------------------------------------------------
def no_answer(event, points, records):
    """(the reason to refuse these answers, whether the transcript was read). Each point was asked with a card, and the
    owner wrote something after it. A subagent may repeat an answer that a card of the main session already has."""
    session, agent = state.who(event)
    given = set()
    if agent != "main":
        main, last = state.read(session, "main"), 0
        for i, r in enumerate(main):
            last = i if r["kind"] == "ready" else last
        given = {p for r in main[:last] if r["kind"] == "asked" for p in r["points"]}
    asked_at = asked_first(records)
    never = points - set(asked_at) - given
    if never:
        return (f'The card says the owner answered about: {said(never)}, and nobody asked. Quote the words of the owner in "request" and use '
                "that origin, or ask: the card with the point open gives the question."), True
    times = [asked_at[p] for p in points if p in asked_at]
    heard = heard_after(event, agent, max(times)) if times else True
    if heard is False:
        return (f"No message of the owner came after the question about: {said(points)}. An answer nobody wrote does not count. Send the "
                "question and wait; a subagent reports it to who launched it."), True
    return "", heard is not None


def heard_after(event, agent, at):
    """True when a person wrote in the transcript after `at` (for a subagent, who launched it), None when it does not open."""
    path = event.get("transcript_path") or ""
    if agent != "main":
        path = os.path.join(os.path.splitext(path)[0], "subagents", f"agent-{agent}.jsonl")
    after = datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return any(is_message(line, agent, at) for line in fh
                       if ('"user"' in line or '"queued_command"' in line) and max(STAMP.findall(line), default="") >= after)
    except OSError:
        return None


def is_message(line, agent, at):
    """A line of the transcript that a person wrote after `at`: a prompt, one typed while the agent worked, or the answer
    of the question tool. Not a tool result, an automatic notice, the summary of a compaction or a message of another session."""
    try:
        entry = json.loads(line)
        if entry.get("isCompactSummary"):
            return False
        said_in = entry["attachment"] if entry["type"] == "attachment" else entry
        when = (said_in.get("timestamp") or entry["timestamp"]).replace("Z", "+00:00")
        if datetime.fromisoformat(when).timestamp() <= at:
            return False
        result, kind = entry.get("toolUseResult"), (said_in.get("origin") or {}).get("kind")
        if isinstance(result, dict) and result.get("answers"):
            return True
        if kind:
            return kind == "human" or kind == "coordinator" and agent != "main"
        text = entry["message"]["content"]  # an older CLI wrote no origin
        if isinstance(text, list):
            text = "" if any(b.get("type") == "tool_result" for b in text) else "".join(b.get("text", "") for b in text)
        return entry["type"] == "user" and not entry.get("isMeta") and bool(text.strip()) and text.lstrip()[0] not in "<["
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


# --- what needs one -----------------------------------------------------------------------------------
def extension(path):
    return os.path.splitext(path)[1][1:].lower()


def texts(data):
    """Every text of a tool input, at any depth."""
    if isinstance(data, str):
        yield data
    for item in data.values() if isinstance(data, dict) else data if isinstance(data, list) else ():
        yield from texts(item)


def is_new(name, folder, documents):
    """True for the literal name of a document that is not there yet and could be for a person."""
    name = name.strip()
    if extension(name) not in documents or ONLY_THE_SHELL.search(name) or re.search(r"[{}]|\s\.\w+$", name):
        return False
    path = os.path.normpath(os.path.join(folder, os.path.expanduser(name)))
    inside = os.path.relpath(path, folder)  # the folders above the work say nothing about the file
    parts = (path if inside.startswith("..") else os.path.join(os.path.basename(folder), inside)).split(os.sep)
    return not os.path.exists(path) and not any(map(MACHINE.search, parts))


def is_throwaway(path):
    """True for a file in a temporary folder, or one that git ignores."""
    from entry_gate import temp_folders
    path = os.path.realpath(path)
    if any(path.startswith(t.rstrip(os.sep) + os.sep) for t in [*temp_folders(), "/dev/shm", "/var/tmp"]):
        return True
    import subprocess
    folder = os.path.dirname(path)
    while not os.path.isdir(folder):
        folder = os.path.dirname(folder)
    try:
        return subprocess.run(["git", "-C", folder, "check-ignore", "-q", path], capture_output=True, timeout=2).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def literals(code):
    """The texts of a piece of code that can be the name of a file. Python is parsed, so a name quoted inside another text
    is not one of them, nor is a piece of an f-string. A text with a space counts only where the code writes to it."""
    import ast
    import warnings
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            nodes = list(ast.walk(ast.parse(code)))
        pieces = {id(v) for n in nodes if isinstance(n, ast.JoinedStr) for v in ast.walk(n)}
        found = [n.value for n in nodes if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in pieces]
    except (SyntaxError, ValueError, RecursionError):
        found = [m.group(2) for m in LITERAL.finditer(code)]
    return [t for t in found if not re.search(r"\s", t) or re.search(r"(?:save\w*|to_csv|to_excel|write\w*|open)\(\s*[\"'`]" + re.escape(t), code)]


def interpreter(words):
    """The place of the interpreter in the words of a command, None when it runs none."""
    names = [os.path.basename(w) for w in words]
    if INTERPRETER.fullmatch(names[0]):
        return 0
    return next((i for i, n in enumerate(names) if INTERPRETER.fullmatch(n)), None) if names[0] in RUNNERS else None


def code_documents(cmd, folder, documents, scripts):
    """The new documents that the code a command runs names, when it writes: a heredoc, `-c "..."`, or a script that this
    same line wrote (`scripts`). A script that was there before is not opened."""
    at = interpreter(cmd.words)
    if at is None:
        return []
    args = cmd.words[at + 1:]
    code = [after for flag, after in zip(args, args[1:]) if flag in CODE_FLAGS]
    if not code:
        file = next((a for a in args if a != "-" and not a.startswith("-")), None)
        code = scripts.get(os.path.join(folder, file), []) if file else cmd.fed
    return [t for c in code if WRITES.search(c) for t in literals(c) if is_new(t, folder, documents)]


def new_documents(cmd, cwd, documents, scripts):
    """The paths of the documents a command creates and that are not there yet: by a redirect or `tee`, by the code it runs,
    or by a converter or a script that names them. An office converter to pdf is how an agent looks at the pages."""
    words, folder = cmd.words, cmd.cwd or cwd
    program = os.path.basename(words[0])
    names = [*cmd.writes, *(words[1:] if program == "tee" else [])]
    if cmd.fed and cmd.writes:
        scripts.update({os.path.join(folder, w): cmd.fed for w in cmd.writes})
    names += code_documents(cmd, folder, documents, scripts)
    if program in MAKERS and not ("-m" in words and {"pytest", "unittest"} & set(words)):
        for before, word in zip(words, words[1:]):
            made = word.partition(":")[0] if before == "--convert-to" else ""  # docx, or docx:filter
            if made and made != "pdf":
                names.append(os.path.splitext(os.path.basename(words[-1]))[0] + "." + made)
            elif not re.search(r"\s", word) or before in ("-o", "--output"):
                names.append(word.partition("=")[2] or word)  # --output=r.docx
        names += ["output.pdf"] if "--print-to-pdf" in words else []
    return [os.path.normpath(os.path.join(folder, os.path.expanduser(n.strip()))) for n in names if is_new(n, folder, documents)]


# --- the request ------------------------------------------------------------------------------------------
def is_open_delivery(request):
    """True when the owner asks for something for a person (a report, a spreadsheet, an attachment) and says no format."""
    return bool(DELIVERY.search(request)) and not SAID.search(request)


def last_request(path):
    """The last thing the owner wrote in the transcript of the main session, "" when there is none or it does not open.
    It is read from its end, because a long session has hundreds of megabytes."""
    try:
        with open(path, "rb") as fh:
            end, rest = fh.seek(0, os.SEEK_END), b""
            stop = max(0, end - MAX_TAIL)
            while end > stop:
                start = max(stop, end - 4_000_000)
                fh.seek(start)
                lines = (fh.read(end - start) + rest).split(b"\n")
                rest, end = lines[0], start
                for line in reversed(lines[1:] if start else lines):
                    if (b'"user"' in line or b'"queued_command"' in line) and is_message(line, "main", 0):
                        entry = json.loads(line)
                        text = (entry["attachment"]["prompt"] if entry["type"] == "attachment" else entry["message"]["content"])
                        text = text if isinstance(text, str) else " ".join(b.get("text", "") for b in text if isinstance(b, dict))
                        if text.strip() and not isinstance(entry.get("toolUseResult"), dict):
                            return text
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return ""


def for_a_person(paths, event):
    """The paths that the last request of the owner makes a doubt: it asks for something for a person and says no format."""
    if not paths or not is_open_delivery(last_request(event.get("transcript_path") or "")):
        return []
    return [p for p in paths if not is_throwaway(p)]


def deliveries(event, rules):
    """(folder, extension) of what the call launches, sends or makes; the extension only of a document."""
    tool, data, cwd = event["tool_name"], event["tool_input"], event.get("cwd") or "/"
    documents = rules["documents"]
    if tool in rules["dispatch"]:
        return [] if data.get("subagent_type") in rules["read_only_agents"] else [(cwd, "")]
    if tool in ("Write", "Edit", "NotebookEdit"):
        path = os.path.join(cwd, data.get("file_path") or data["notebook_path"])
        paths = [path] if is_new(path, cwd, documents) else []
        return [(os.path.dirname(p), extension(p)) for p in for_a_person(paths, event)]
    if tool == "Bash":
        text = data["command"]
        if not any(d in text for d in documents):
            return []
        scripts = {}
        paths = [p for c in commands(text, cwd) for p in new_documents(c, cwd, documents, scripts)]
        return [(os.path.dirname(p), extension(p)) for p in for_a_person(paths, event)]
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
    first = (f"No card of this task names .{extension_} as the format its reader asked for (house and memory do not count)."
             if extension_ else "No ready card for this task yet.")
    return (f"{first} In doubt you do not do it, you ask. Run: python3 {SCRIPT} check '<card>', on the command line or in a saved file "
            "(--help shows one): who reads it, format, size, what goes in, what stays out, how to know it is done, each with where it "
            "came from. A doubt that changes the result gives you one question for the owner. Then repeat this call.")


def hold(event, rules, now, ext=""):
    """The reason to hold the call, "" when it goes on."""
    if INTAKE.search("/" + (event["tool_input"].get("file_path") or "")):
        return ""
    session, agent = state.who(event)
    records = state.read(session, agent)
    points = pending(records)
    if points:
        return open_question(points)
    cover = this_task(records, rules)
    if agent != "main" and not any(r["kind"] == "ready" for r in cover):
        cover = cover + state.read(session, "main")  # the main session needed a card, or was let go, to launch it
    passed = [r for r in cover if r["kind"] == "ready"]
    if any(r["kind"] == "let_go" for r in cover) or passed and (not ext or ext in passed[-1].get("formats", [])):
        return ""
    refused = state.refuse(session, agent, "held", "let_go", now, lambda records: this_task(records, rules))
    return no_card(ext) if refused else ""
