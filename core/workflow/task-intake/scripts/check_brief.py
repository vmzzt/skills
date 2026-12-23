#!/usr/bin/env python3
"""Check the `## Brief` table of a task brief (task-intake/references/brief-template.md).

Usage:
  check_brief.py <brief.md> --stage draft      # READY (exit 0) or DISCOVER (exit 1) with the list
  check_brief.py <brief.md> --stage approved   # no unknown, no [assumption], approval line present
  check_brief.py <brief.md> --digest           # sha256:<12 hex> of the Brief table, for the approval line
  check_brief.py <brief.md> --request-digest N # sha256:<12 hex> of the text quoted as source N
Options:
  --approval-label TEXT   label of the approval line (default "Brief approved by owner at")

Rules:
  draft:    every one of the 10 fields is a row; a value that is not `unknown` carries a source tag
            ([src N], [request N], [repo path:line], [PR #N], [owner dd/mm], [assumption]). DISCOVER when
            Objective, Expected, Scope or Proof is unknown, or when more than 2 fields are unknown.
  approved: the draft rules, plus zero unknown, zero [assumption], and an own line (not quoted, not in
            a table) "<label>: dd/mm hh:mm sha256:<12 hex>" whose digest equals --digest now: an
            edit of the brief after the OK makes the approval stale.
            A written request of the owner is that OK when it is complete: an own line "Request is the spec:
            src N sha256:<12 hex>" (--request-digest N), where source N is quoted verbatim, has a link and the
            author role owner; every numbered item of the text has its row in `## Request items` (# | Rule |
            Value | Proof), filled with words of the text; each proof says how it is checked (a value, a quoted text,
            a path, a state, a command or a measure) and is not a piece of the rule or of the value; and Objective,
            Expected, Scope, Out of scope and Proof come from [request <item>] or [owner dd/mm]. Anything vague
            asks for the OK of the owner, as above.
Exit 0 ready, 1 not ready, 2 usage error.
"""
import argparse
import hashlib
import re
import sys


class Once(argparse.Action):
    """An option given twice is a usage error, never a silent "the last one wins"."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, "_seen_" + self.dest, False):
            parser.error(f"{option_string} given more than once; pass one value")
        if isinstance(values, float) and (values != values or values in (float("inf"), float("-inf"))):
            parser.error(f"{option_string} must be a finite number, got {values}")
        setattr(namespace, "_seen_" + self.dest, True)
        setattr(namespace, self.dest, values)


class OnceParser(argparse.ArgumentParser):
    """ArgumentParser whose value options (action store) each accept one occurrence."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)

FIELDS = ["Objective", "Why", "Today", "Expected", "Scope", "Out of scope", "Consumers",
          "Contract and data", "Proof", "Rollout and rollback"]
CRITICAL = {"Objective", "Expected", "Scope", "Proof"}
DECISIONS = ["Objective", "Expected", "Scope", "Out of scope", "Proof"]  # what only the owner settles
TAG = re.compile(r"\[(src \d+|request \d+|repo [^\]]+|PR #\d+|owner \d{2}/\d{2}|assumption)\]")
DEFAULT_LABEL = "Brief approved by owner at"
REQUEST_LINE = re.compile(r"^ {0,3}Request is the spec:[ \t]*src (\d+)[ \t]+(sha256:[0-9a-f]{12})[ \t]*$")
VAGUE = re.compile(r"(unknown|\?+|-+|<[^>]*>)?", re.I)
# how a proof says it is checked: a value, a quoted text, a path, then a command, a state and a measure in words
CHECKED = re.compile(
    r"""\d|"[^"]+"|`[^`]+`|\u201c[^\u201d]+\u201d|\w/\w|\w\.[a-z]\w{0,4}\b|\b(?:run|runs|roda[r]?|test\w*|exit|"""
    r"""green|red|verde|vermelh[oa]|pass(?:es|a)?|fails?|falha|opens?|abre|closed|fechad[oa]|shows?|mostra|appears?|aparece|"""
    r"""returns?|devolve|prints?|imprime|says|diz|equals?|igual|match(?:es)?|bate|empty|vazi[oa]|"""
    r"""(?:second|minute|hour|segundo|minuto|hora|line|linha|row|page)s?|p[a\u00e1]ginas?)\b""", re.I)


def table(text, heading, first):
    """Cells of each row of the first table after '## <heading>', without the header (its first cell is
    `first`); None without the heading."""
    m = re.search(r"^##\s+" + heading + r"\s*$", text, re.M)
    if not m:
        return None
    rows = []
    started = False
    for line in text[m.end():].splitlines():
        s = line.strip()
        if s.startswith("## "):
            break
        if not s.startswith("|"):
            if started:
                break
            continue
        started = True
        cells = [c.strip() for c in s.strip("|").split("|")]
        if cells[0] not in (first, "") and not set(cells[0]) <= set("-: "):
            rows.append(cells + [""] * (5 - len(cells)))
    return rows


def brief_rows(text):
    """Rows of the first table after the '## Brief' heading, keyed by the Field column."""
    rows = table(text, "Brief", "Field")
    return None if rows is None else {r[0]: (r[1], r[2]) for r in rows}


def digest(rows):
    body = "\n".join(f"{f}\t{rows.get(f, ('', ''))[0]}\t{rows.get(f, ('', ''))[1]}" for f in FIELDS)
    return "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]


def own_lines(text, rx):
    """Matches of `rx` in the lines of the document itself, not inside a fenced code block or an HTML comment.
    The expression starts the line with up to 3 spaces, which leaves out a quote, a table row and an indented block."""
    found, fence, comment = [], None, False
    for line in text.splitlines():
        s = line.strip()
        if comment:
            comment = "-->" not in s
            continue
        if fence:
            fence = None if s.startswith(fence) else fence
            continue
        if s.startswith("```") or s.startswith("~~~"):
            fence = s[:3]
            continue
        if s.startswith("<!--"):
            comment = "-->" not in s[4:]
            continue
        m = rx.match(line)
        if m:
            found.append(m)
    return found


def approval(text, label):
    """(time, digest, count) of the approval line. count > 1 is an error of the caller (which OK counts?)."""
    found = own_lines(text, re.compile(
        r"^ {0,3}" + re.escape(label) + r"[ \t]*:?[ \t]*(\d{2}/\d{2}[ \t]+\d{2}:\d{2})\b([^\n]*)$"))
    if not found:
        return None, None, 0
    m = found[0]
    d = re.search(r"sha256:[0-9a-f]{12}\b", m.group(2))
    return m.group(1), d.group(0) if d else None, len(found)


def quoted(text, n):
    """The words of source `n`, quoted in the brief after `> src N, verbatim:`; "" when it is not."""
    m = re.search(r"^>[ \t]*src " + str(n) + r"\b[^\n]*verbatim[^\n]*\n((?:>[^\n]*(?:\n|\Z))+)", text, re.M | re.I)
    return "\n".join(re.sub(r"^> ?", "", l).rstrip() for l in m.group(1).splitlines()).strip() if m else ""


def text_digest(words):
    return "sha256:" + hashlib.sha256(words.encode("utf-8")).hexdigest()[:12]


def plain(words):
    return " ".join(re.sub(r"[`*\"\u201c\u201d]", "", words).lower().split())


def cell_errors(item, words):
    """What one row of '## Request items' lacks: a rule, a value and a proof in the words of the request, and a proof
    that says how it is checked. check_matrix.py of deliver-task holds the same function (tools/check-twins.py)."""
    errors = []
    for name, cell in zip(("rule", "value", "proof"), item[1:]):
        if VAGUE.fullmatch(cell):
            errors.append(f"item {item[0]} has no {name}")
        elif plain(cell) not in plain(words):
            errors.append(f"item {item[0]}: the request does not say this {name}: {cell}")
        elif name == "proof" and (not CHECKED.search(cell) or any(plain(cell) in plain(other) for other in item[1:3])):
            errors.append(f"item {item[0]}: the proof does not say how it is checked: {cell} (a value, a quoted text, a path, a "
                          "state, a command or a measure, and not a piece of the rule or of the value)")
    return errors


def request_errors(text, rows, line):
    """(what keeps the written request from being the approval, its link)."""
    n, signed = line.group(1), line.group(2)
    source = next((r for r in table(text, "Sources", "#") or [] if r[0] == n), [""] * 5)
    words, items, errors = quoted(text, n), table(text, "Request items", "#") or [], []
    if not words:
        return [f"src {n} is not quoted in the brief ('> src {n}, verbatim:')"], ""
    if text_digest(words) != signed:
        errors.append(f"the request is stale: signed {signed}, the quoted text is now {text_digest(words)}")
    if "/" not in source[2] or VAGUE.fullmatch(source[2]):
        errors.append(f"src {n} has no link in the Where column of Sources")
    if not re.search(r"\b(owner|dono|dona)\b", source[4], re.I):
        errors.append(f"src {n} is not of the owner (Author role: {source[4] or 'empty'})")
    if not items:
        errors.append("no item in '## Request items' (# | Rule | Value | Proof)")
    for item in items:
        errors += cell_errors(item, words)
    known = {item[0] for item in items}
    errors += [f"item {i} of the request has no row in '## Request items'" for i in re.findall(r"^(\d+)[.)]\s", words, re.M) if i not in known]
    for f, (value, src) in rows.items():
        tags = TAG.findall(value + " " + src)
        errors += [f"{f}: item {t[8:]} is not in '## Request items'" for t in tags if t.startswith("request ") and t[8:] not in known]
        others = [t for t in tags if t.startswith("src ") and t != f"src {n}"]
        if f in DECISIONS and (others or not any(t.startswith(("request ", "owner ")) for t in tags)):
            errors.append(f"{f}: a decision that the request does not state")
    return errors, source[2]


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("brief")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--stage", choices=["draft", "approved"], action=Once)
    g.add_argument("--digest", action="store_true")
    g.add_argument("--request-digest", type=int, metavar="N", action=Once)
    p.add_argument("--approval-label", default=DEFAULT_LABEL)
    a = p.parse_args(argv)
    try:
        text = open(a.brief, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError) as e:
        print(f"check_brief: cannot read {a.brief}: {getattr(e, 'strerror', None) or e}", file=sys.stderr)
        return 2
    rows = brief_rows(text)
    if rows is None:
        print("brief NOT ready: no '## Brief' section")
        return 1
    if a.digest:
        print(digest(rows))
        return 0
    if a.request_digest is not None:
        words = quoted(text, a.request_digest)
        print(text_digest(words) if words else f"no text quoted as '> src {a.request_digest}, verbatim:'")
        return 0 if words else 1
    errors, unknown, assumed = [], [], []
    for f in FIELDS:
        if f not in rows:
            errors.append(f"{f}: row missing")
            unknown.append(f)
            continue
        value, source = rows[f]
        placeholder = not value or re.fullmatch(r"<[^>]*>", value)
        if placeholder or value.lower() == "unknown":
            unknown.append(f)
            continue
        if value.lower().startswith("not applicable") and ":" not in value:
            errors.append(f"{f}: 'not applicable' without a reason")
        if not TAG.search(source + " " + value):
            errors.append(f"{f}: value without a source tag ([src N], [request N], [repo path:line], [PR #N], [owner dd/mm], "
                          "[assumption])")
        if "[assumption]" in source + value:
            assumed.append(f)
    if a.stage == "draft":
        bad = sorted(set(unknown) & CRITICAL)
        verdict = "DISCOVER" if bad or len(unknown) > 2 else "READY"
        print(f"fields: {len(FIELDS)}  unknown: {len(unknown)}  assumed: {len(assumed)}")
        for f in unknown:
            print(f"  unknown: {f}" + ("  (critical)" if f in CRITICAL else ""))
        for f in assumed:
            print(f"  assumed: {f}  (ask the owner in Step 4)")
        for e in errors:
            print(f"  - {e}")
        if errors:
            verdict = "DISCOVER"
        print(f"verdict={verdict}")
        return 0 if verdict == "READY" else 1
    for f in unknown:
        errors.append(f"{f}: unknown")
    for f in assumed:
        errors.append(f"{f}: still an [assumption]; confirm with the owner")
    label = a.approval_label.rstrip().rstrip(":").rstrip()
    when, signed, count = approval(text, label)
    now, link = digest(rows), ""
    asked = own_lines(text, REQUEST_LINE)
    if not when and len(asked) > 1:
        errors.append(f"'Request is the spec' appears {len(asked)} times; keep one")
    elif not when and asked:
        vague, link = request_errors(text, rows, asked[0])
        errors += vague
        if vague:
            errors.append(f"the request is not the spec as it is: ask the owner for the OK and write '{label}: dd/mm hh:mm {now}'")
    elif not when:
        errors.append(f"'{label}: dd/mm hh:mm {now}' missing (an own line, not a quote, a table or a code block)")
    elif count > 1:
        errors.append(f"'{label}' appears {count} times; keep one approval line (the one of the current OK)")
    elif not signed:
        errors.append(f"'{label}' has no digest; after the OK write '{label}: {when} {now}' (--digest)")
    elif signed != now:
        errors.append(f"approval is stale: approved {signed}, brief is now {now}; show the change to the owner again")
    if errors:
        print("brief NOT ready for stage 'approved':")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"brief ready for stage 'approved': {len(FIELDS)} fields with sources" + (f"; the OK is the request at {link}" if link else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
