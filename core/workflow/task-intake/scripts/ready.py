#!/usr/bin/env python3
"""Is this task clear enough to start? A doubt that changes the result is asked, never guessed.

Usage: ready.py check CARD     CARD is the JSON itself, on the command line, or a saved file. A small task is one command:

  ready.py check '{"request":"switch the label of button X to Y on screen Z","reader":["who uses screen Z","request"],
    "format":["label of button X","request"],"size":["one text","house"],"in":["X becomes Y","request"],
    "out":["everything else","house"],"done":["screen Z shows Y","request"]}'

The six fields:
  reader  who reads or uses the result        in    what goes in
  format  what it is made of (text in the     out   what stays out
          chat, a .docx, a pull request)      done  how to know it is finished
  size    how long or how much

A field is one of:
  known      [value, origin], or {"value": ..., "from": origin}. Origins: request, card, code, history,
             memory, house (the house standard), answer (of the owner to the question of this script)
  open, and it changes the result
             {"looked": [where you looked], "changes_result": true,
              "options": [2 or 3 closed answers, the recommended one first], "why": "what is in conflict"}
  open, and it does not change the result
             {"looked": [...], "changes_result": false, "default": "what you will do"}

"request" holds the words of the request. A card with a question must have it, and so must a value with that origin:
the value has a word of the request in it, and a document format its extension or its name (Word for .docx).
The format of a file, a report or a document is in the words of the request, in the card or in an answer. "The file of
the report" says none: leave the format open.
"decisions" is optional: an object with any other open point (a business rule nobody stated, two sources in conflict),
name -> field.

When exactly one option is already written in "request" or in a file named in "looked" (`card.md`, or one
line of it, `card.md:12`), the question is refused: read it, do not ask. Two written options are a conflict.
Exit 0 READY (prints the defaults taken), 3 ASK (prints one question with every open point; the answer goes
in the card with the origin "answer"), 2 malformed card or usage error.
Standard library only. No network.
"""
import json
import os
import re
import sys

FIELDS = ("reader", "format", "size", "in", "out", "done")
ORIGINS = {"request": "request", "pedido": "request", "card": "card", "code": "code", "código": "code",
           "history": "history", "histórico": "history", "memory": "memory", "memória": "memory", "house": "house",
           "padrão da casa": "house", "answer": "answer", "resposta": "answer"}
NOT_A_VALUE = re.compile(r"(unknown|not known|tbd|desconhecido|n[ãa]o sei|a definir|\?+|-+|<[^>]*>)?", re.I)
OPEN_KEYS = {"looked", "changes_result", "options", "default", "why"}
DOCUMENTS = {"csv", "docx", "odt", "pdf", "pptx", "xlsx"}
NAMED = {"word": "docx", "excel": "xlsx", "powerpoint": "pptx"}  # how a person asks for one
# words that are in any request, so they prove nothing about where a value came from
SMALL = set("a an the of in on to and or for with is it o os as um uma de do da dos das e em no na para por com que se".split())
# what a person calls a thing to be delivered: it says that there is one, and not in which format
DELIVERABLE = set("arquivo arquivos relatório relatorio planilha documento apresentação apresentacao file files report spreadsheet "
                  "document presentation slides".split())
# the words that do say a format, with DOCUMENTS and NAMED
FORMATS = DOCUMENTS | set("""texto text tabela table planilha spreadsheet slides apresentação apresentacao presentation chat mensagem message
                          linhas lines markdown md txt html json yaml xml python script imagem image png""".split())
TOO_COMMON = DELIVERABLE | {"yes", "sim", "não", "nao", "all", "none", "tudo"}  # an answer nobody finds by its word
MAX_POINTS = 7  # more than this is two tasks (SKILL.md Step 4)
MAX_FILE = 1_000_000


class CardError(Exception):
    """The card cannot be read, or is malformed."""


def is_text(x):
    return isinstance(x, str) and bool(x.strip())


def parse(text):
    try:
        card = json.loads(text)
    except (ValueError, RecursionError) as e:
        raise CardError(f"the card is not JSON: {e}") from None
    if not isinstance(card, dict):
        raise CardError("the card is not a JSON object with the six fields: " + ", ".join(FIELDS))
    return card


def read_card(arg):
    if arg.lstrip().startswith("{"):
        return parse(arg)
    try:
        with open(arg, encoding="utf-8") as fh:
            return parse(fh.read())
    except (OSError, UnicodeDecodeError) as e:
        raise CardError(f"cannot read {arg}: {getattr(e, 'strerror', None) or e}. The card goes on the command line or in a "
                        "saved file") from None


def points(card):
    """{name: field} of the six fields and the decisions, in the order of the question."""
    return {**{f: card[f] for f in FIELDS if f in card}, **card.get("decisions", {})}


def known(field):
    """(value, origin) of a known field, None of an open or malformed one."""
    if isinstance(field, dict) and "value" in field:
        field = [field["value"], field.get("from")]
    if not isinstance(field, list) or len(field) != 2:
        return None
    return field[0], ORIGINS.get(field[1].strip().lower()) if isinstance(field[1], str) else None


def words(text):
    return " ".join(text.lower().split())


def in_request(value, request):
    """True when the request has a word of the value; for a document format, its extension or its name."""
    has, asks = ({NAMED.get(w, w) for w in re.findall(r"\w+", t.lower())} - SMALL for t in (request, value))
    documents = asks & DOCUMENTS
    return documents <= has if documents else bool(asks & has)


def nobody_said(value, request):
    """True for the format of something to deliver that the words of the request do not say. "The file of the report"
    asks for a file, and leaves the format open."""
    has, asks = ({NAMED.get(w, w) for w in re.findall(r"\w+", t.lower())} for t in (request, value))
    delivers = asks & (DELIVERABLE | DOCUMENTS) or has & DELIVERABLE and asks & FORMATS
    return bool(delivers) and not (asks & FORMATS & has and asks & DOCUMENTS <= has)


def sources(card, field, base):
    """[(where, line)] of the texts the agent says it read: the request and each file (or line) in `looked`."""
    lines = [("request", words(card.get("request", "")))]
    for place in field["looked"]:
        path, _, only = place.strip().partition(":")
        file = os.path.join(base, os.path.expanduser(path))
        if os.path.isfile(file):
            with open(file, encoding="utf-8", errors="replace") as fh:
                lines += [(f"{path}:{n}", words(line)) for n, line in enumerate(fh.read(MAX_FILE).splitlines(), 1)
                          if only in ("", str(n))]
    return lines


def already_said(card, field, base):
    """Where the one option that is written already is, "" when none or several are. `Word (.docx)` is looked
    up as `word` and as `docx`."""
    lines, found = sources(card, field, base), []
    for option in field["options"]:
        parts = [p.strip(" .") for p in re.split(r"[(),;/|]", words(option))]
        wanted = [re.escape(p) for p in parts if len(p) > 2 and p not in TOO_COMMON]
        rx = re.compile(r"(?<!\w)(" + "|".join(wanted) + r")(?!\w)") if wanted else None
        hit = rx and next(((m.group(1), where) for where, line in lines for m in [rx.search(line)] if m), None)
        found += [hit] if hit else []
    return '"%s" is in %s' % found[0] if len(found) == 1 else ""


def open_problem(card, field, base):
    """What is wrong with a field that says it is not known, "" when nothing is."""
    if set(field) - OPEN_KEYS:
        return "unknown key " + ", ".join(sorted(set(field) - OPEN_KEYS))
    looked, options = field.get("looked"), field.get("options")
    if not isinstance(looked, list) or not looked or not all(map(is_text, looked)):
        return 'not known, and "looked" does not say where you looked: search first, then ask'
    if field.get("changes_result") is False:
        return "" if is_text(field.get("default")) else 'goes on with a default, and "default" does not say which'
    if field.get("changes_result") is not True:
        return '"changes_result" is true (ask) or false (go on with "default")'
    if not isinstance(options, list) or len(options) not in (2, 3) or not all(map(is_text, options)):
        return '"options" has 2 or 3 closed answers, the recommended one first'
    if len(set(map(words, options))) < len(options):
        return '"options" repeats an answer'
    said = already_said(card, field, base)
    return said and f"do not ask what is written: {said}. Take it as the value, or write the option in other words"


def problem(card, field, base):
    """What is wrong with one field, "" when nothing is."""
    pair = known(field)
    if pair is None:
        return open_problem(card, field, base) if isinstance(field, dict) else "is [value, origin], or an open point (--help)"
    if isinstance(field, dict) and set(field) - {"value", "from"}:
        return f"has a value (from {pair[1]}) and a question at the same time: keep one"
    if not is_text(pair[0]) or NOT_A_VALUE.fullmatch(pair[0].strip()):
        return "has no value: say where you looked and whether it changes the result"
    if pair[1] == "request" and not card.get("request"):
        return 'says it came from the request, and the card has no "request" with its words'
    if pair[1] == "request" and not in_request(pair[0], card["request"]):
        return "says it came from the request, and is not in its words: repeat them, or say the real origin"
    return "" if pair[1] else "does not say where it came from: " + ", ".join(sorted(set(ORIGINS.values())))


def format_problem(card):
    """The format of a file comes from who will read it, never from the agent: its request, its card or its answer."""
    field, request = card.get("format"), card.get("request", "")
    value, origin = known(field) or (field.get("default") if isinstance(field, dict) and field.get("changes_result") is False else None, None)
    if origin in ("card", "answer") or not is_text(value) or not nobody_said(value, request):
        return ""
    return ('the words of the request do not say it (a file or a report is no format): ask, with "looked", "changes_result": true and "options", '
            "for example a text in the chat, a .docx, a .xlsx")


def problems(card, base):
    """Every problem of a card, one line each."""
    out = [f"{name}: nobody reads this name" for name in card if name not in (*FIELDS, "request", "decisions")]
    out += [f"{name}: missing" for name in FIELDS if name not in card]
    if "request" in card and not is_text(card["request"]):
        out.append("request: the words of the request, or leave it out")
        card = {**card, "request": ""}
    if not isinstance(card.get("decisions", {}), dict):
        return out + ["decisions: an object, name -> field"]
    out += [f"decisions: {name} is one of the six fields, write it there" for name in FIELDS if name in card.get("decisions", {})]
    out += [f"{name}: {p}" for name, field in points(card).items() for p in [problem(card, field, base)] if p]
    if format_problem(card):
        out = [line for line in out if not line.startswith("format: ")] + ["format: " + format_problem(card)]
    count = len(asked(card))
    if count and "request" not in card:
        out.append("request: a question quotes the words of the request it is about")
    if not out and count > MAX_POINTS:
        out.append(f"{count} open points: this is two tasks. Propose the split, then one card for each")
    return out


def asked(card):
    """The open points that change the result."""
    return {n: f for n, f in points(card).items() if isinstance(f, dict) and f.get("changes_result") is True and "value" not in f}


def question(card):
    lines = ["ASK. Send this as one message, in the language of the owner, and wait for the answer:", "",
             f'Before I start "{" ".join(card["request"].split())}", choose one option per line:']
    looked = []
    for n, (name, field) in enumerate(asked(card).items(), 1):
        first, *others = [f"{letter}) {option.strip()}" for letter, option in zip("abc", field["options"])]
        why = f" ({field['why'].strip()})" if is_text(field.get("why")) else ""
        lines.append(f"{n}. {name}{why}: " + "  ".join([first + " (recommended)", *others]))
        looked += [p.strip() for p in field["looked"] if p.strip() not in looked]
    return "\n".join(lines + ["I looked in: " + "; ".join(looked) + ".", "",
                              'Then write each answer in the card as ["<answer>", "answer"] and check it again.'])


def ready(card):
    taken = [f'default taken: {n} = {f["default"].strip()} (not known, does not change the result; say it in the report)'
             for n, f in points(card).items() if isinstance(f, dict) and f.get("changes_result") is False]
    return "\n".join(["READY", *taken])


def main(argv):
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    if len(argv) != 2 or argv[0] != "check":
        print("usage: ready.py check CARD   (the JSON itself or a saved file; see --help)", file=sys.stderr)
        return 2
    try:
        card = read_card(argv[1])
    except CardError as e:
        print(f"ready: {e}", file=sys.stderr)
        return 2
    wrong = problems(card, os.getcwd())
    if wrong:
        print("ready: the card is malformed:\n" + "\n".join("  - " + w for w in wrong), file=sys.stderr)
        return 2
    print(question(card) if asked(card) else ready(card))
    return 3 if asked(card) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
