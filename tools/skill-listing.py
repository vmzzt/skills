#!/usr/bin/env python3
"""Skill listing of a session: does every core skill reach the agent with its description?

An agent tool lists the name of every installed skill, but fits the descriptions in a budget. When the
list is longer than the budget it drops or cuts the descriptions of the skills used least. A new skill has
no use, so it arrives as a bare name, is never chosen, and stays the least used. Rules of the vendor:
https://code.claude.com/docs/en/skills (skill descriptions are cut short, override skill visibility).

Usage:
  skill-listing.py check [--format md|json] [--save FILE] TRANSCRIPT [TRANSCRIPT ...]
  skill-listing.py check --run [--subagent] [--settings FILE | --full] [--model ID] [--timeout S] [--save FILE]
  skill-listing.py plan --tiers FILE --listing FILE [--listing FILE ...] [--margin PERCENT]
  skill-listing.py apply --settings FILE --tiers FILE --listing FILE [...] [--margin PERCENT] [--follow-link]
                         [--confirm]

  check    reads session transcripts (JSON Lines) or a saved listing and prints, for each: names in the
           listing, names with description, core skills with description, with a cut description, with
           name only, absent, and the size in characters. "With description" means the whole text: the
           shortened form of the list keeps a few words and an ellipsis, which is a cut description.
           The last state of the session counts (a full listing replaces the one before it).
  --save   writes the listing text of one transcript (mode 600): a transcript holds the whole
           conversation, the listing does not
  --run    starts one short session in the current folder with `claude -p` (one model call, two with
           --subagent; your hooks run) and checks its transcript, which stays in the folder of the agent
           tool. --settings adds a settings file, so a plan is proven before it is applied, and names
           its overrides that had no effect; --model picks a smaller window; --subagent checks a subagent
           of that session; --full raises the budget for that run only, so the listing holds every
           description (the input of `plan`). Skills of MCP servers are listed only in an interactive
           session: check its transcript too

  plan     prints, as JSON that `--settings` accepts, the two settings that keep the core whole: the
           `skillOverrides` of the tier file, and in `env` the smallest character budget that holds every
           description of the `on` tier plus the margin (default 15 percent). A number and not a share of
           the window, because a share shrinks with the model. The vendor keeps this variable as a legacy
           name: run `check --run` again after an update. The summary goes to standard error.
  --tiers  YAML; one line per skill inside the block `skills:`, the value in JSON form:
             skills:
               docs-helper: {"tier": "name-only", "reason": "called by name"}
           on = name and description; name-only = name; user-invocable-only = only typed by a person;
           off = hidden. Other keys of a line and other blocks are notes of the owner. The core is always
           on. A listed skill with no line counts as on and is reported. The overrides reach the skills of
           MCP servers but not those of a marketplace plugin: keep these `on` here, or turn the plugin off.
  --listing  a listing with every description (`check --run --full --save`, or the transcript of an
           interactive session started with a high budget, which also lists the skills of MCP servers)

  apply    writes the plan into a settings file: the value of `skillOverrides` and of
           `env.SLASH_COMMAND_TOOL_CHAR_BUDGET` change, every other character stays. An override the tier file
           does not name is kept; one on a skill that is `on` is removed. A copy named
           <file>.bak-<date>-<time> is left first, next to the file. Without --confirm it only says what would
           change: it names every skill, and warns when an agent definition next to the file (agents/**/*.md,
           `skills:`) preloads one that goes away. No other key and no other value of the file is printed: it
           can hold private values. The file has to exist ({} is enough), to belong to the user who runs this
           and to be writable. A change that another program makes meanwhile is found up to the last step; one
           in the instant of the rename is lost. A hard link stops following the file.
  --follow-link  a settings file that is a link is refused without this option; with it the output shows the
           target, the target changes and the link stays

Common options:
  --root REPO    repository that defines the core (core/<family>/<skill>/SKILL.md); default: this one
  --prefix P     the core was installed as P<name> (install.sh --prefix)

Privacy: a transcript holds prompts, commands and private skill names. `check` prints only the names of the
core skills, counts and the file name of the transcript; with --settings, also names from that file.
Exit 0 when every core skill has its whole description in every transcript (`check`), the plan is printed
or the settings hold it; 1 when a core skill is cut, listed by name only or absent, or a transcript shows
no listing; 2 on a usage error, a failed session or an `apply` without --confirm.
Standard library only.
"""
import glob
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import uuid
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eval_support as support  # noqa: E402

HEADER = "The following skills are available for use with the Skill tool:"
SERVERS = "skills below are served by MCP servers"
SERVERS_END = "End of the skills that MCP servers serve"
# `- name`, `- name: description` or `- name (second name): description`; a name may hold a colon
ENTRY = re.compile(r"- ((\S+?)(?: \([^()]*\))?)(?:: (.*))?")
ELLIPSIS = "\u2026"
WHOLE, CUT, NAME_ONLY, ABSENT = "whole", "cut", "name only", "absent"
BUDGET = "SLASH_COMMAND_TOOL_CHAR_BUDGET"
NO_LIMIT = "1000000"
MAX_DESCRIPTION = 1536  # default of `skillListingMaxDescChars`: one description is cut here, whatever the budget
HIDDEN = ("user-invocable-only", "off")
TIERS = ("on", "name-only", *HIDDEN)
TIER_LINE = re.compile(r'  ("?)([^\s"#-][^\s"]*)\1: (\{.*)')
OK = "Reply with the single word ok. Use no tool."
ASK_SUBAGENT = ("Use the Agent tool exactly once: start one general-purpose subagent in the foreground with the "
                f'prompt "{OK}" After it returns, reply with the single word ok.')


class Entry(NamedTuple):
    label: str        # the name as listed, with the second name in parentheses when there is one
    description: str  # empty when the list shows the name only


class Listing(NamedTuple):
    text: str
    entries: dict     # name -> Entry, in the order of the list


def parse(text, names=None):
    """Entries of a listing. A line that opens no entry continues the description above it. `names`, when the
    transcript gives them, tells an entry from a bullet inside a description."""
    entries, last = {}, None
    for line in text.split("\n"):
        m = ENTRY.fullmatch(line)
        if m and (names is None or m[2] in names):
            last = m[2]
            entries[last] = Entry(m[1], m[3] or "")
        elif not line.strip() or SERVERS_END in line:
            last = None
        elif last and entries[last].description:
            entries[last] = Entry(entries[last].label, entries[last].description + "\n" + line)
    return entries


def list_only(text):
    """The listing without the notes that follow it: its entries, then the part of the MCP servers."""
    first, *rest = re.split(r"\n[ \t]*\n", text.strip("\n"))
    return "\n\n".join([first] + [p for p in rest[:1] if SERVERS in p.split("\n", 1)[0]])


def from_attachment(a):
    text = a.get("content") if isinstance(a.get("content"), str) else ""
    names = set(a["names"]) if isinstance(a.get("names"), list) else None
    listing = Listing(list_only(text), parse(list_only(text), names))
    if names and len(listing.entries) != len(names):  # a blank line inside a description
        listing = Listing(text, parse(text, names))
    return listing


def from_message(message):
    """Listing written as text: in a system message, or in a system reminder of a user message. The same
    sentence in a tool result, in an answer or typed by a person is a quote."""
    content = message.get("content")
    texts = [content] if isinstance(content, str) else [
        b.get("text") for b in content or [] if isinstance(b, dict) and b.get("type") == "text"]
    head = HEADER if message.get("role") == "system" else "<system-reminder>\n" + HEADER
    for t in texts:
        if isinstance(t, str) and head in t:
            text = list_only(t.split(head, 1)[1].split("</system-reminder>")[0])
            return Listing(text, parse(text))
    return None


def merge(old, new):
    return new if old is None else Listing(old.text + "\n" + new.text, {**old.entries, **new.entries})


def read_transcript(lines):
    """(last listing of the session or None, whether it is a subagent). The attachment wins over the text of
    the request, which repeats it."""
    attached = written = None
    subagent = False
    for line in lines:
        if '"skill_listing"' not in line and HEADER not in line:
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if not isinstance(o, dict):
            continue
        a, message = o.get("attachment"), o.get("message")
        found = None
        if o.get("type") == "attachment" and isinstance(a, dict) and a.get("type") == "skill_listing":
            found = from_attachment(a)
            attached = merge(attached if a.get("isInitial") is False else None, found)
        elif isinstance(message, dict):
            found = from_message(message)
            written = merge(written, found) if found else written
        subagent = subagent or bool(found and (o.get("isSidechain") or o.get("agentId")))
    return attached or written, subagent


def load(path):
    """(Listing or None, whether it is a subagent) of a transcript or of a file written by --save."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            first = next((x for x in f if x.strip()), "")
            f.seek(0)
            if first.lstrip().startswith("{"):
                listing, subagent = read_transcript(f)
                return listing, subagent or "/subagents/" in os.path.abspath(path).replace(os.sep, "/")
            text = f.read().strip("\n")
    except OSError as e:
        raise support.InputError(f"cannot read {path}: {e.strerror}") from None
    entries = parse(text)
    if not entries:
        raise support.InputError(f"{path}: not a transcript (JSON Lines) and not a saved listing")
    return Listing(text, entries), False


def state(entry):
    if entry is None:
        return ABSENT
    if not entry.description:
        return NAME_ONLY
    return CUT if entry.description.endswith(ELLIPSIS) else WHOLE


def core_names(root, prefix=""):
    names = sorted(prefix + os.path.basename(os.path.dirname(p))
                   for p in glob.glob(os.path.join(glob.escape(root), "core", "*", "*", "SKILL.md")))
    if not names:
        raise support.InputError(f"no core skill under {root} (core/<family>/<skill>/SKILL.md)")
    return names


def measure(name, listing, subagent, core):
    entries = listing.entries if listing else {}
    states = [state(e) for e in entries.values()]
    by_core = {s: [n for n in core if state(entries.get(n)) == s] for s in (WHOLE, CUT, NAME_ONLY, ABSENT)}
    return {"transcript": name, "kind": "subagent" if subagent else "main", "listing": listing is not None,
            "names": len(entries), "with_description": states.count(WHOLE), "cut": states.count(CUT),
            "core": len(core), "core_with_description": len(by_core[WHOLE]), "core_cut": by_core[CUT],
            "core_name_only": by_core[NAME_ONLY], "core_absent": by_core[ABSENT],
            "characters": len(listing.text) if listing else 0}


def passed(row):
    return row["core_with_description"] == row["core"]


def named(names):
    return f"{len(names)} ({', '.join(names)})" if names else "0"


def render_one(r):
    out = [f"transcript: {r['transcript']} ({r['kind']})"]
    if not r["listing"]:
        return "\n".join(out + ["no listing: the session showed no skill list, or its format changed"]) + "\n"
    out += [f"names in the listing: {r['names']}", f"names with description: {r['with_description']}",
            f"names with a cut description: {r['cut']}",
            f"core with description: {r['core_with_description']} of {r['core']}",
            f"core with a cut description: {named(r['core_cut'])}",
            f"core with name only: {named(r['core_name_only'])}", f"core absent: {named(r['core_absent'])}",
            f"size: {r['characters']} characters",
            "verdict: " + ("ok" if passed(r) else "FAIL, the core does not arrive whole")]
    return "\n".join(out) + "\n"


def render_many(rows):
    out = ["| transcript | kind | names | with description | cut | core with description | core cut "
           "| core name only | core absent | characters |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        cells = [r["names"], r["with_description"], r["cut"], r["core_with_description"], len(r["core_cut"]),
                 len(r["core_name_only"]), len(r["core_absent"]), r["characters"]]
        out.append(f"| {r['transcript']} | {r['kind']} | "
                   + (" | ".join(map(str, cells)) if r["listing"] else "no listing" + " |" * 7) + " |")
    missing = {}
    for r in rows:
        for n in r["core_cut"] + r["core_name_only"] + r["core_absent"]:
            missing[n] = missing.get(n, 0) + 1
    out += ["", f"sessions with every core description: {sum(map(passed, rows))} of {len(rows)}"]
    if missing:
        out.append("sessions without the whole description, by core skill:")
        out += [f"  {n}: {c} of {len(rows)}" for n, c in sorted(missing.items(), key=lambda x: (-x[1], x[0]))]
    return "\n".join(out) + "\n"


def start_session(a, session):
    """Runs one short headless session under the id `session`; returns the environment it ran in."""
    exe = shutil.which("claude")
    if not exe:
        raise support.InputError("--run needs the `claude` CLI, and it is not installed or not on PATH")
    cmd = [exe, "-p", "--session-id", session]
    if a.model:
        cmd += ["--model", a.model]
    if a.settings or a.full:
        cmd += ["--settings", os.path.abspath(a.settings) if a.settings else json.dumps({"env": {BUDGET: NO_LIMIT}})]
    env = dict(os.environ)
    if env.get("CLAUDECODE") and env.pop(BUDGET, None):
        print(f"skill-listing: {BUDGET} of the calling agent session is not passed on; only settings count",
              file=sys.stderr)
    try:
        r = subprocess.run(cmd, input=ASK_SUBAGENT if a.subagent else OK, text=True, timeout=a.timeout, env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise support.InputError(f"the session did not end in {a.timeout} s") from None
    if r.returncode != 0:
        raise support.InputError(f"the session failed (claude exit {r.returncode}); run `claude -p ok` to see why")
    return env


def fresh_transcript(a):
    """Path of the transcript of a session started now, or of its subagent."""
    session = str(uuid.uuid4())
    env = start_session(a, session)
    projects = os.path.join(env.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "projects", "*")
    found = glob.glob(os.path.join(projects, session + ".jsonl"))
    if not found:
        raise support.InputError(f"the session left no transcript ({session})")
    if a.subagent:
        found = glob.glob(os.path.join(projects, session, "subagents", "agent-*.jsonl"))
        if not found:
            raise support.InputError(f"no subagent transcript in session {session}: the model did not start one")
    return found[0]


def without_effect(listing, overrides):
    """Names the overrides hide or shorten and the session still shows as before: the skills of a marketplace
    plugin ignore them, and a plan that counted only their names is too small."""
    shown = listing.entries if listing else {}
    return sorted(n for n, tier in overrides.items() if n in shown and (
        tier in HIDDEN or (tier == "name-only" and shown[n].description)))


def check(a):
    if a.run and (a.transcripts or (a.full and a.settings)):
        raise support.InputError("--run takes no transcript, and --full or --settings, not both")
    if not a.run and (a.settings or a.model or a.subagent or a.full):
        raise support.InputError("--settings, --model, --subagent and --full go with --run")
    if not a.run and not a.transcripts:
        raise support.InputError("check needs at least one transcript (.jsonl), or --run")
    if a.save and len(a.transcripts) > 1:
        raise support.InputError("--save keeps one listing: give one transcript")
    core = core_names(a.root, a.prefix)
    overrides = read_settings(a.settings)[1].get("skillOverrides", {}) if a.settings else {}
    rows = []
    for path in [fresh_transcript(a)] if a.run else a.transcripts:
        listing, subagent = load(path)
        rows.append(measure(os.path.basename(path), listing, subagent, core))
        if a.save and listing:
            support.write_output(a.save, listing.text + "\n")
    ignored = without_effect(listing, overrides)
    if a.format == "json":
        print(json.dumps({"sessions": rows, "overrides_with_no_effect": ignored}, indent=2))
    else:
        sys.stdout.write(render_one(rows[0]) if len(rows) == 1 else render_many(rows))
        if ignored:
            print(f"overrides with no effect: {named(ignored)}")
    return 0 if all(map(passed, rows)) else 1


def read_tiers(path):
    """name -> tier, from the block `skills:`. A line that does not fit stops with its number: a tier that
    is skipped in silence would show up only as a missing description."""
    try:
        lines = read_text(path).splitlines()
    except UnicodeDecodeError:
        raise support.InputError(f"{path}: not UTF-8 text") from None
    tiers, inside = {}, False
    for n, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" "):
            inside = line.split("#")[0].strip() == "skills:"
            continue
        if not inside:
            continue
        where = f"{path}:{n}"
        m = TIER_LINE.fullmatch(line)
        try:
            value, end = json.JSONDecoder(object_pairs_hook=support.unique_object).raw_decode(m[3] if m else "")
        except ValueError:
            m = None
        if not m or m[3][end:].strip()[:1] not in ("", "#"):
            raise support.InputError(f'{where}: expected `  name: {{"tier": "...", "reason": "..."}}`')
        name = m[2]
        if name in tiers:
            raise support.InputError(f"{where}: {name} has two lines")
        if value.get("tier") not in TIERS:
            raise support.InputError(f"{where}: the tier of {name} is one of {', '.join(TIERS)}")
        if not isinstance(value.get("reason"), str) or not value["reason"].strip():
            raise support.InputError(f"{where}: {name} has no reason")
        tiers[name] = value["tier"]
    if not tiers:
        raise support.InputError(f"{path}: no tier line inside a `skills:` block")
    return tiers


def longest_entries(paths):
    """name -> entry over several listings, each with the longest description any of them shows."""
    listed = {}
    for path in paths:
        listing, _ = load(path)
        for name, entry in (listing.entries if listing else {}).items():
            if name not in listed or len(entry.description) > len(listed[name].description):
                listed[name] = entry
    return listed


def planned_size(listed, tiers, core):
    """Characters of the list under the tiers. A description that the listings do not show whole cannot be
    counted, so it stops here."""
    tier = {n: tiers.get(n, "on") for n in listed}
    unseen = [n for n in core if n not in listed] + [
        n for n, e in listed.items()
        if tier[n] == "on" and state(e) != WHOLE and len(e.description) < MAX_DESCRIPTION]
    if unseen:
        raise support.InputError(f"the listing does not hold the whole description of {', '.join(unseen)}; "
                                 "take one with `check --run --full --save FILE`")
    return len("\n".join(f"- {e.label}: {e.description}" if tier[n] == "on" else f"- {e.label}"
                         for n, e in listed.items() if tier[n] not in HIDDEN))


class Plan(NamedTuple):
    overrides: dict  # skill -> tier, without the `on` ones
    freed: set       # skills that are `on`: an override on them goes away
    budget: str
    summary: str


def make_plan(a):
    if not 0 <= a.margin <= 100:
        raise support.InputError("--margin is a percentage from 0 to 100")
    tiers, core = read_tiers(a.tiers), core_names(a.root, a.prefix)
    lowered = [n for n in core if tiers.get(n, "on") != "on"]
    if lowered:
        raise support.InputError(f"{a.tiers}: the core is always on; remove the line of {', '.join(lowered)}")
    listed = longest_entries(a.listing)
    size = planned_size(listed, tiers, core)
    budget = -(-size * (100 + a.margin) // 100)  # rounded up
    kept = [tiers.get(n, "on") for n in listed]
    summary = "\n".join([
        f"{len(listed) - sum(map(kept.count, HIDDEN))} names in {size} characters, {kept.count('on')} with "
        f"description ({len(core)} core); budget {budget} (margin {a.margin} percent)",
        f"without a tier line, counted as on: {named([n for n in listed if n not in tiers and n not in core])}",
        f"in the tier file and not listed: {named([n for n in tiers if n not in listed])}"])
    return Plan({n: t for n, t in sorted(tiers.items()) if t != "on"},
                set(core) | {n for n, t in tiers.items() if t == "on"}, str(budget), summary)


def plan(a):
    p = make_plan(a)
    print(p.summary, file=sys.stderr)
    print(json.dumps({"env": {BUDGET: p.budget}, "skillOverrides": p.overrides}, indent=2, ensure_ascii=False))
    return 0


SPACE = re.compile(r"[ \t\r\n]*")
VALUE = json.JSONDecoder()


def members(text, start):
    """[(key, value start, value end)] of the JSON object that opens at `start` of a valid document."""
    found, i = [], SPACE.match(text, start + 1).end()
    while text[i] != "}":
        key, i = VALUE.raw_decode(text, i)
        begin = SPACE.match(text, SPACE.match(text, i).end() + 1).end()  # after the colon
        _, end = VALUE.raw_decode(text, begin)
        found.append((key, begin, end))
        i = SPACE.match(text, end).end()
        if text[i] == ",":
            i = SPACE.match(text, i + 1).end()
    return found


def with_member(text, start, key, value):
    """`text` with `key` of the object at `start` set to `value`, in the indentation of that object. The
    member keeps its place, a new one goes last, and no other character changes."""
    lead = SPACE.match(text, start + 1).group()  # between the brace and the first key
    line = ("\r\n" if "\r\n" in lead else "\n") + lead.rpartition("\n")[2] if "\n" in lead else ""
    top = SPACE.match(text, SPACE.match(text).end() + 1).group().rpartition("\n")[2]
    body = json.dumps(value, ensure_ascii=False, indent=top if line and value else None).replace("\n", line)
    found = members(text, start)
    for k, begin, end in found:
        if k == key:
            return text[:begin] + body + text[end:]
    at = found[-1][2] if found else start + 1
    return text[:at] + ("," + (line or " ") if found else line) + f"{json.dumps(key)}: {body}" + text[at:]


def edited(text, overrides, budget):
    start = SPACE.match(text).end()
    text = with_member(text, start, "skillOverrides", overrides)
    env = next((begin for k, begin, _ in members(text, start) if k == "env"), None)
    return with_member(text, start, "env", {BUDGET: budget}) if env is None else with_member(text, env, BUDGET, budget)


def create(path, text, like):
    """A new file, private until it is complete, then with the group and the mode of the file it stands for
    (`like`, its os.stat). A name that is taken, by a link too, is refused; a file that cannot be completed
    goes away."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8"))
            f.flush()
            if os.fstat(fd).st_gid != like.st_gid:
                os.fchown(fd, -1, like.st_gid)
            os.fchmod(fd, stat.S_IMODE(like.st_mode))
            os.fsync(fd)
    except BaseException as e:
        os.unlink(path)
        if isinstance(e, OSError):
            e.filename = path
        raise
    return path


def leave_copy(path, text, like):
    return create(f"{path}.bak-{time.strftime('%Y%m%d-%H%M%S')}", text, like)


def read_text(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def read_settings(path):
    try:
        text = read_text(path)
        data = json.loads(text, object_pairs_hook=support.unique_object)
    except ValueError as e:
        line = f", line {e.lineno}" if isinstance(e, json.JSONDecodeError) else ""
        raise support.InputError(f"{path}: not valid JSON ({getattr(e, 'msg', e)}{line})") from None
    if not isinstance(data, dict) or not all(isinstance(data.get(k, {}), dict) for k in ("env", "skillOverrides")):
        raise support.InputError(f"{path}: the file, its `env` and its `skillOverrides` must be JSON objects")
    return text, data


def write_settings(path, old, new):
    """Leaves a copy, then replaces the file in one step. A change made by another program meanwhile wins, and
    a failure at any step leaves the folder as it was."""
    like = os.stat(path)
    made = []
    try:
        made.append(create(os.path.join(os.path.dirname(path), f".{uuid.uuid4().hex}"), new, like))
        made.append(leave_copy(path, old, like))
        if read_text(path) != old:
            raise support.InputError(f"{path} changed while this ran; nothing was written, run it again")
        os.replace(made[0], path)
    except BaseException:
        for p in made:
            os.unlink(p)
        raise
    return made[1]


def settings_target(given, follow_link):
    """The file to change. A link, a file of another user and a read-only file are how an owner says hands off,
    so all stop here: the write makes a new file, and that one belongs to whoever runs this."""
    target = os.path.realpath(given)
    if os.path.basename(given) in ("", "."):  # `link/` and `link/.` hide a link from `islink`
        raise support.InputError(f"{given} is not the path of a file")
    if os.path.islink(given) and not follow_link:
        raise support.InputError(f"{given} is a link to {target}; give that path, or add --follow-link")
    info = os.stat(target)
    if hasattr(os, "geteuid") and info.st_uid != os.geteuid():
        raise support.InputError(f"{target} belongs to another user; run this as its owner. Nothing was written")
    if not (info.st_mode & 0o222 and os.access(target, os.W_OK)):
        raise support.InputError(f"{target} is read-only; nothing was written")
    return target


def moves(before, after):
    """One line per kind of change, with the name of every skill in it."""
    kinds = {}
    for n in sorted(before.keys() | after.keys()):
        if before.get(n) != after.get(n):
            kinds.setdefault(f"{before.get(n, 'unset')} -> {after.get(n, 'unset')}", []).append(n)
    return "".join(f"  {kind}: {named(names)}\n" for kind, names in sorted(kinds.items()))


def preloads(folder):
    """[(skill, agent definition)] of the definitions under `folder` that list skills in their frontmatter."""
    found = []
    paths = glob.glob(os.path.join(glob.escape(folder), "agents", "**", "*.md"), recursive=True)
    for path in sorted(filter(os.path.isfile, paths)):
        with open(path, encoding="utf-8", errors="replace") as f:
            head = re.match(r"---\n(.*?)\n---", f.read(), re.S)
        block = re.search(r"^skills:(.*(?:\n[ \t-].*)*)", head[1], re.M) if head else None
        found += [(skill, os.path.basename(path)) for skill in re.findall(r"[^\s,\[\]\"']+", block[1] if block else "")]
    return found


def preload_warning(folders, hidden):
    users = {}
    for skill, agent in [x for folder in sorted(folders) for x in preloads(folder)]:
        if skill in hidden and agent not in users.setdefault(skill, []):
            users[skill].append(agent)
    text = "; ".join(f"{skill} in {', '.join(agents)}" for skill, agents in sorted(users.items()))
    return f"warning: hidden, and preloaded by an agent definition: {len(users)} ({text})\n" if users else ""


def apply(a):
    p, path = make_plan(a), settings_target(a.settings, a.follow_link)
    old, data = read_settings(path)
    before, was = data.get("skillOverrides", {}), data.get("env", {}).get(BUDGET, "unset")
    after = {n: p.overrides.get(n, t) for n, t in before.items() if n not in p.freed}
    after.update({n: t for n, t in p.overrides.items() if n not in after})
    if (before, was) == (after, p.budget):
        print(f"{path}: nothing to change")
        return 0
    new = edited(old, after, p.budget)
    want = {**data, "skillOverrides": after, "env": {**data.get("env", {}), BUDGET: p.budget}}
    if json.loads(new) != want:
        raise support.InputError(f"{path}: cannot change only the two keys; nothing was written")
    changed = sum(before[n] != after[n] for n in before.keys() & after.keys())
    through = f" (the target of the link {a.settings})" if os.path.islink(a.settings) else ""
    print(f"settings: {path}{through}\n{p.summary}\n"
          f"skillOverrides: {len(after.keys() - before.keys())} added, {changed} changed, "
          f"{len(before.keys() - after.keys())} removed, "
          f"{len(after.keys() - p.overrides.keys())} kept that the tier file does not name\n"
          f"{moves(before, after)}"
          f"env.{BUDGET}: {was} -> {p.budget}\n"
          + preload_warning({os.path.dirname(path), os.path.dirname(os.path.abspath(a.settings))},
                            {n for n, tier in p.overrides.items() if tier in HIDDEN}), end="")
    if not a.confirm:
        raise support.InputError("refused: apply writes only with --confirm (OK of the owner); nothing was written")
    print(f"copy: {write_settings(path, old, new)}\napplied; prove it with `check --run`")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if {"-h", "--help"} & set(argv):  # the same text for every command
        print(__doc__.strip())
        return 0
    ap = support.OnceParser()
    sub = ap.add_subparsers(dest="command", required=True, parser_class=support.OnceParser)
    c = sub.add_parser("check")
    c.add_argument("transcripts", nargs="*", metavar="TRANSCRIPT")
    c.add_argument("--format", choices=["md", "json"], default="md")
    c.add_argument("--save", metavar="FILE")
    c.add_argument("--run", action="store_true")
    c.add_argument("--subagent", action="store_true")
    c.add_argument("--full", action="store_true")
    c.add_argument("--settings", metavar="FILE")
    c.add_argument("--model", metavar="ID")
    c.add_argument("--timeout", type=int, default=300, metavar="S")
    c.set_defaults(run_command=check)
    d = sub.add_parser("plan")
    d.set_defaults(run_command=plan)
    e = sub.add_parser("apply")
    e.add_argument("--settings", required=True, metavar="FILE")
    e.add_argument("--follow-link", action="store_true")
    e.add_argument("--confirm", action="store_true")
    e.set_defaults(run_command=apply)
    for p in (d, e):
        p.add_argument("--tiers", required=True, metavar="FILE")
        p.add_argument("--listing", required=True, action="append", metavar="FILE")
        p.add_argument("--margin", type=int, default=15, metavar="PERCENT")
    for p in (c, d, e):
        p.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        p.add_argument("--prefix", default="")
    a = ap.parse_args(argv)
    try:
        return a.run_command(a)
    except support.InputError as e:
        print(f"skill-listing: {e}", file=sys.stderr)
    except OSError as e:
        print(f"skill-listing: cannot read or write {e.filename}: {e.strerror}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
