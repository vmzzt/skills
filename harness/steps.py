"""Steps of the chain that real sessions skip, for entry_gate.py: each is asked at the moment it matters.

  publish  the main session that changed a repository hears once per task, at `git push` or `gh pr create`, which skills of
           its lane it did not call. A subagent hears it when it stops (exit_gate.py), with the same chain.
  text     a tool that writes to a person waits for a writing skill of the last FRESH_SECONDS.
  draft    a message to a person is measured against `draft_limits`, the limits the house wrote for that tool: size, lines, format,
           forbidden words. The same text again goes: who repeats it decided.
  rounds   a message that asks an agent to review a new head of a pull request with MAX_HEADS reviewed heads waits for a line
           `Round reason: <why>`. Skill `review` has two rounds and a last confirmation, no more.

Each has its switch in the `steps` block of the configuration, all off by default. `text` and `rounds` let go after
MAX_ROUNDS refusals. The state holds fixed words, times, skill names, the number of a
pull request, a hash of its repository and the start of its heads.
"""
import fnmatch
import glob
import hashlib
import os
import re

import agent_state as state
from shell_words import commands

FRESH_SECONDS = 4 * 3600  # how long a skill called before still counts: its text is in the context, until a compaction
PARALLEL_SECONDS = 1  # calls of one answer come together; an agent that repeats a refused call takes 2 seconds or more
MAX_HEADS = 3  # round 1, round 2, and who asked for a fix confirms it: core/workflow/review/SKILL.md Step 3
# the head a message asks for: the end of a range, or the hash after the word head. A base or a merge commit is none.
ASKED_HEAD = re.compile(r"(?:\.\.\.?|\bhead\b[^\n.;,]{0,24}?[\s`:(])`?([0-9a-f]{40})\b", re.I)
VERDICT = re.compile(r"(?:\b|\\n)Head:\s*`?([0-9a-f]{40})\b")
PR_PATH = re.compile(r"(?:^|/)repos/([^/]+/[^/]+)/pulls/(\d+)/reviews$")
PR_URL = re.compile(r"github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)")
REPO_OPTION = re.compile(r"(?:--repo|(?<!\S)-R)[ =]([\w.-]+/[\w.-]+)")
PR_NUMBER = re.compile(r"(?:\bPR ?#?|(?<![\w/])#|/pull/)(\d{1,6})\b", re.I)
REMOTE = re.compile(r'^[ \t]*\[remote "origin"\]([^\[]*)', re.M)
REMOTE_URL = re.compile(r"^[ \t]*url[ \t]*=[ \t]*(\S+)", re.M)
ON_A_HOST = re.compile(r"(?:://[^/]+/|^[^/:]+:)([\w.-]+/[\w.-]+?)(?:\.git)?/?$")  # an address by https or by ssh
ASKS_REVIEW = re.compile(r"\b(?:review|re-?read|round|delta|revis\w+|rodada|leitura)\b", re.I)
REASON = re.compile(r"^[ \t>*_`-]{0,8}Round reason:[ \t*_`]{0,8}\S.{14,}$", re.I | re.M)
DRAFT_KEYS = {"tools", "max_chars", "max_lines", "no_format", "forbidden"}
DRAFT_FIELDS, HTML_FIELDS = ("message", "text", "body", "content", "comment"), ("htmlBody", "html_body")
CODE = re.compile(r"```.*?(?:```|\Z)|~~~.*?(?:~~~|\Z)|`[^`\n]*`", re.S)
FORMATS = {"dash": re.compile(r"[\u2013\u2014]"), "heading": re.compile(r"^#{1,6} ", re.M), "table": re.compile(r"^[ \t]*\|.*\|", re.M),
           "list": re.compile(r"^[ \t]*(?:[-*\u2022]|\d{1,3}[.)])[ \t]", re.M),
           "bold": re.compile(r"(?<![\w*])\*\*[^*\s](?:[^*\n]{0,400}[^*\s])?\*\*(?![\w*])|"
                              r"(?<![\w*(])\*\*?[^*\s](?:[^*\n]{0,400}[^*\s])?\*\*?(?![\w*])"),
           "code": re.compile(r"```"), "emoji": re.compile("[\U0001f1e6-\U0001f1ff\U0001f300-\U0001faff\u2600-\u27bf\u2b50\u2b55]")}
# a mail in HTML closes its tags; a message that cites one, in code or not, is no HTML
IS_HTML = re.compile(r"</(?:html|body|p|div|span|a|ul|ol|li|b|strong|i|em|table|pre|style|h[1-6])>", re.I)
UNSEEN = ("style", "script", "head")  # tags whose inside no reader sees
# what the tags of a mail say, in the signs the formats are read by; every other tag is no text
HTML = [(re.compile(rf"<{tag}\b[^<>]*>", re.I), sign) for tag, sign in (("li", "\n- "), (r"h[1-6]", "\n# "), ("table", "\n| |\n"), (r"/?(?:b|strong)", "**"), ("/?pre", "\n```\n"), (r"(?:br|/?p|/?div)", "\n"))]
DRAFT_SECONDS, DRAFT_ROUNDS = 600, 4
REVIEW_TEXT = {"-c", "--comment", "-a", "--approve", "-r", "--request-changes", "-b", "--body", "-F", "--body-file"}
API_WRITES = {"-f", "--raw-field", "-F", "--field", "--input"}
FILE_OPTIONS = {"-F", "--body-file", "--field", "--input"}


def option(words, *names):
    """The value of the first of these options, "" without one."""
    for i, word in enumerate(words):
        name, equals, value = word.partition("=")
        if name in names:
            return value if equals else "".join(words[i + 1:i + 2])
    return ""


def asked(session, agent, kind, now, rounds, since=0, key=""):
    """True while the call is refused: `rounds` answers of the agent after `since`, then it goes. The parallel calls of one
    answer are one round."""
    with state.alone(session, agent):
        before = [r["at"] for r in state.read(session, agent)
                  if r["kind"] == kind and r.get("key", "") == key and r.get("at", 0) >= since]
        if before and abs(now - before[-1]) < PARALLEL_SECONDS:
            return True
        if len(before) >= rounds:
            return False
        state.add(session, agent, kind, at=now, **({"key": key} if key else {}))
        return True


# --- publish ----------------------------------------------------------------------------------------
def publishes(cmd):
    """The folder of a command that sends a change out, "" for any other."""
    from entry_gate import GIT_VALUE_OPTS
    words, folder, i = cmd.words, cmd.cwd or "", 1
    name = os.path.basename(words[0])
    if name == "gh":
        return folder if words[1:3] == ["pr", "create"] and not {"-h", "--help", "--dry-run"} & set(words) else ""
    if name != "git":
        return ""
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "-C":
            folder = os.path.join(folder, os.path.expanduser("".join(words[i + 1:i + 2])))
        i += 2 if words[i] in GIT_VALUE_OPTS else 1
    if words[i:i + 1] != ["push"]:
        return ""
    rest = words[i + 1:]
    removes = {"-d", "--delete"} & set(rest) or any(w.startswith(":") for w in rest)
    return "" if removes or {"-n", "--dry-run", "-h", "--help"} & set(rest) else folder


def owed(session, folder, now):
    """(the skills of the lane that nobody in this task called, when the task started); no skills when it changed nothing."""
    import exit_gate
    from entry_gate import repository, since_entry
    extra, ignored = state.folder_rules(folder, *filter(None, [repository(folder)]))
    records = state.read(session, "main")
    task = since_entry(records, extra)
    if ignored or not task or task[0].get("name") not in state.ENTRY:  # a house entry skill has a chain of its own
        return [], 0
    start = task[0].get("at", 0)
    others = [r for file in glob.glob(glob.escape(state.path(session, "main")[:-len("main.jsonl")]) + "*.jsonl")
              for r in state.read(session, os.path.basename(file)[:-len(".jsonl")].rpartition(".")[2])]
    if not any(r["kind"] in ("edit", "commit") and (r in task or r.get("at", 0) >= start > 0) for r in task + others):
        return [], start
    fresh = [r for r in records + others if r["kind"] == "skill" and r["name"] not in state.ENTRY
             and r.get("at", 0) >= min(start, now - FRESH_SECONDS)]
    gaps = exit_gate.missing([task[0], *fresh], "")
    if any(r["kind"] in ("ready", "card") for r in task):
        gaps = [g for g in gaps if g != "task-intake"]  # the card is the intake
    return gaps, start


def record_card(event, now):
    """Keeps that a card of `ready.py check` passed. With the ready card on, readiness.py does it, with its own rules."""
    import readiness
    ready = readiness.load_ready()
    for card, folder in readiness.cards(ready, event["tool_input"]["command"], event.get("cwd") or "/"):
        if card is not None and not ready.problems(card, folder) and not ready.asked(card):
            state.add(*state.who(event), "card", at=now)


def unfinished(event, now):
    session, agent = state.who(event)
    text = event["tool_input"]["command"]
    if agent != "main" or "push" not in text and "create" not in text:
        return ""
    for folder in filter(None, map(publishes, commands(text, event.get("cwd") or "/"))):
        gaps, start = owed(session, os.path.realpath(folder), now)
        if gaps and asked(session, agent, "publish_asked", now, 1, key=f"{start:.0f}"):
            return ("Before you publish: this task did not call these skills of its lane: " + ", ".join(gaps) + ". Call each now with the "
                    "Skill tool and do its step, or write one line per skill saying why it does not apply. Then repeat this call. This is "
                    "asked once per task.")
    return ""


# --- text -------------------------------------------------------------------------------------------
def is_message(tool, rules):
    from readiness import VERB
    verb = VERB.search(tool.rsplit("__", 1)[-1])
    return not (verb and verb["reads"]) and any(fnmatch.fnmatchcase(tool, p) for p in rules["text_tools"])


def unwritten(event, rules, now):
    session, agent = state.who(event)
    since = now - FRESH_SECONDS
    records = state.read(session, "main") + (state.read(session, agent) if agent != "main" else [])
    if any(r["kind"] == "skill" and r["name"] in rules["text_skills"] and r.get("at", 0) > since for r in records):
        return ""
    if not asked(session, agent, "text_asked", now, state.MAX_ROUNDS, since):
        return ""
    return ("A person will read this. No writing skill was called in the last 4 hours: call " + " or ".join(rules["text_skills"])
            + " with the Skill tool, check the text against it, then repeat this call.")


# --- draft ------------------------------------------------------------------------------------------
def limits_of(tool, rules):
    """The limits of the house for a tool: the first of `draft_limits` that names it, None without one."""
    for one in rules["draft_limits"]:
        names, words = one["tools"], one.get("forbidden", [])
        wrong = set(one) - DRAFT_KEYS or not all(isinstance(x, str) for x in [*names, *words]) or isinstance(names, str) or isinstance(words, str)
        wrong = wrong or not all(w.strip() for w in words)
        if wrong or set(one.get("no_format", [])) - set(FORMATS) or not all(type(one.get(k, 0)) is int and one.get(k, 0) >= 0 for k in ("max_chars", "max_lines")):
            raise ValueError("draft_limits")
    return next((one for one in rules["draft_limits"] if any(fnmatch.fnmatchcase(tool, p) for p in one["tools"])), None)


def drafts(data):
    """The texts of a message, each measured alone. The HTML of a mail counts only when it has no plain text."""
    plain = [data[k] for k in DRAFT_FIELDS if isinstance(data.get(k), str) and data[k].strip()]
    plain = [from_html(text) if IS_HTML.search(CODE.sub(" ", text)) else text for text in plain]
    return plain or [from_html(data[k]) for k in HTML_FIELDS if isinstance(data.get(k), str)]


def without(tag, text):
    """The text with no `<tag>...</tag>`. One that never closes stays, and ends the search: a hostile text is read once."""
    kept, at = [], 0
    opened, closed = re.compile(rf"<{tag}[\s>]", re.I), re.compile(f"</{tag}>", re.I)
    while (start := opened.search(text, at)) and (end := closed.search(text, start.end())):
        kept.append(text[at:start.start()])
        at = end.end()
    return "".join(kept) + text[at:]


def from_html(text):
    import html
    for tag in UNSEEN:
        text = without(tag, text)
    for rx, sign in HTML:
        text = rx.sub(sign, text)
    text = re.sub(r"&#x?[0-9a-f]{9,};?", "", re.sub(r"<[^<>]*>", "", text), flags=re.I)  # no character has so long a number
    return re.sub(r"\n\s*\n", "\n", html.unescape(text)).strip()


def off_limits(text, limits):
    """What the draft has outside the limits, each with its measure. A sign inside code is no format."""
    found, lines, words = [], len(text.strip().splitlines()), CODE.sub(" ", text)
    if limits.get("max_chars") and len(text) > limits["max_chars"]:
        found.append(f"{len(text)} characters, and the limit is {limits['max_chars']}")
    if limits.get("max_lines") and lines > limits["max_lines"]:
        found.append(f"{lines} lines, and the limit is {limits['max_lines']}")
    found += [f"format: {name}" for name in limits.get("no_format", []) if FORMATS[name].search(text if name == "code" else words)]
    flat = " ".join(text.split())
    found += [f'forbidden: "{word}"' for word in limits.get("forbidden", []) if re.search(rf"(?<![^\W_]){re.escape(word)}(?![^\W_])", flat, re.I)]
    return found


def unmeasured(event, rules, now):
    session, agent = state.who(event)
    limits = limits_of(event["tool_name"], rules)
    texts = drafts(event["tool_input"]) if limits else []
    found = list(dict.fromkeys(what for text in texts for what in off_limits(text, limits)))
    if not found:
        return ""
    held = [r for r in state.read(session, agent) if r["kind"] == "draft_asked" and r.get("at", 0) > now - DRAFT_SECONDS]
    key = hashlib.sha256("\0".join(texts).encode("utf-8", "replace")).hexdigest()[:16]
    if len(held) >= DRAFT_ROUNDS:
        return ""
    if not asked(session, agent, "draft_asked", now, 1, key=key):
        return ""
    return ("A person will read this, and it is outside the limits of the house: " + "; ".join(found) + ". Write it again inside them, then repeat "
            "the call. If the person asked for it this way, repeat the same text: it goes.")


# --- rounds -----------------------------------------------------------------------------------------
def origin(folder, hops=3):
    """owner/name of the repository that holds `folder`, "" when it has no such remote. A clone of a clone of this machine
    has a path as its origin: that one says the name."""
    from entry_gate import git_folder
    git = git_folder(os.path.realpath(folder)).split(os.sep + "worktrees" + os.sep)[0]
    config = os.path.join(git, "config")
    if not git or not os.path.isfile(config):  # a pipe would hold the agent
        return ""
    with open(config, encoding="utf-8", errors="replace") as fh:
        section = REMOTE.search(fh.read())
    found = section and REMOTE_URL.search(section.group(1))
    url = found.group(1).removeprefix("file://") if found else ""
    if os.path.isabs(url):
        return origin(url, hops - 1) if hops else ""
    name = ON_A_HOST.search(url)
    return name.group(1) if name else ""


def round_file(slug, number):
    """The state of a pull request, kept as an agent of its own: no name of a repository in it."""
    return "rounds", hashlib.sha256(f"{slug.lower()}#{number}".encode()).hexdigest()[:16]


def verdicts(text, cwd):
    """(owner/name, number, head) of each review with a verdict that a Bash line posts."""
    written = {}  # what this same line puts in a file: the hook runs before it, and the disk still has the old text
    for cmd in commands(text, cwd):
        words, folder = cmd.words, cmd.cwd or cwd
        for name in cmd.writes:
            written[os.path.join(folder, name)] = "\n".join([*words, *cmd.fed])
        if os.path.basename(words[0]) != "gh":
            continue
        names = {w.partition("=")[0] for w in words}
        if words[1:3] == ["pr", "review"] and names & REVIEW_TEXT:
            address = next(filter(None, map(PR_URL.search, words[3:])), None)
            slug, number = address.groups() if address else (
                option(words, "-R", "--repo") or origin(folder), next((w for w in words[3:] if w.isdigit()), ""))
        else:
            path = next(filter(None, map(PR_PATH.search, words)), None)
            if words[1:2] != ["api"] or not path or not names & API_WRITES:
                continue
            slug, number = path.groups()
        path = os.path.join(folder, re.sub(r"^(?:body=)?@?", "", option(words, *FILE_OPTIONS)))
        head = next(filter(None, map(VERDICT.search, ("\n".join([*words, *cmd.fed]), written.get(path, ""), text))), None)
        if not head and os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as fh:
                head = VERDICT.search(fh.read(4000))
        if slug and number and head:
            yield slug, number, head.group(1)


def record_verdicts(event, now):
    text = event["tool_input"]["command"]
    for slug, number, head in verdicts(text, event.get("cwd") or "/"):
        file = round_file(slug, number)
        if head[:12] not in {r.get("head") for r in state.read(*file)}:
            state.add(*file, "verdict", head=head[:12], at=now)
            state.add(event["session_id"], "main", "reviewed", number=int(number), key=file[1])


def extra_round(event, now):
    data = event["tool_input"]
    text = "\n".join(str(data.get(k) or "") for k in ("description", "prompt", "message"))
    numbers, urls = set(PR_NUMBER.findall(text)), set(PR_URL.findall(text))
    if len(numbers) != 1 or len({slug.lower() for slug, _ in urls}) > 1 or not ASKS_REVIEW.search(text):
        return ""
    number = numbers.pop()
    named = REPO_OPTION.search(text)
    slug = next(iter(urls))[0] if urls else named.group(1) if named else origin(event.get("cwd") or "/")
    if slug:
        file = round_file(slug, number)
    else:  # a conductor outside a repository: the one pull request of this number that its agents reviewed
        known = {r["key"] for r in state.read(event["session_id"], "main") if r["kind"] == "reviewed" and r["number"] == int(number)}
        if len(known) != 1:
            return ""
        file = "rounds", known.pop()
    heads = {r.get("head") for r in state.read(*file) if r["kind"] == "verdict"}
    if len(heads) < MAX_HEADS or all(s[:12] in heads for s in ASKED_HEAD.findall(text)) or REASON.search(text):
        return ""
    if not asked(*state.who(event), "round_asked", now, state.MAX_ROUNDS, key=f"{file[1]}.{len(heads)}"):
        return ""
    return (f"Pull request {number} already has {len(heads)} reviewed heads: two rounds and the confirmation are the limit of skill review. "
            "What is left goes in a follow-up with an owner, unless a Critical is open, the fix broke what worked, data is lost or exposed, "
            "or the owner asked. Then repeat this call with a line of its own: Round reason: <which of these, and the scenario, 15 characters or more>")


# --- the gate ---------------------------------------------------------------------------------------
def missed(event, rules, now):
    """The reason to hold the call, "" when it goes on."""
    from entry_gate import is_ignored
    tool = event["tool_name"]
    if tool == "Bash":
        if rules["rounds"] and "review" in event["tool_input"]["command"] and not is_ignored(event.get("cwd") or "/"):
            record_verdicts(event, now)
        if rules["publish"] and "ready.py" in event["tool_input"]["command"]:
            record_card(event, now)
        return unfinished(event, now) if rules["publish"] else ""
    if tool in ("Agent", "Task", "SendMessage"):
        why = extra_round(event, now) if rules["rounds"] else ""
    else:
        message = (rules["text"] or rules["draft"]) and is_message(tool, rules)
        why = unwritten(event, rules, now) if message and rules["text"] else ""
        why = why or (unmeasured(event, rules, now) if message and rules["draft"] else "")
    return "" if why and is_ignored(event.get("cwd") or "/") else why
