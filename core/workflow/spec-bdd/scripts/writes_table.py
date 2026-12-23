#!/usr/bin/env python3
"""The external effect of a spec and its writes table (spec-bdd Step 3); check_spec.py reads this module.

Every field is closed: the script compares names and forms, and never guesses what a sentence means. The
forms and an example to copy: references/writes-table.md.

check(spec, matrix, decisions) returns (errors, question, note):
  errors    what keeps the spec from the owner
  question  the lines of one question, when the spec has no `External effect:` line
  note      one line on what was read, "" when the flow has no external effect
"""
import importlib.util
import os
import re
import sys
import unicodedata
from types import SimpleNamespace

PATHS = ["Crash before", "Crash after", "Late answer", "Same request again", "Opposite request midway",
         "Opposite request twice", "Read midway"]
COPY = "copy the example of references/writes-table.md (spec-bdd)"
LABEL = r"^[ \t>*+-]*%s\**[ \t]*:\**[ \t]*(.*?)[ \t]*$"
NONE = re.compile(r"none\b[\s:.]*(.*)", re.I)
BLANK = re.compile(r"<.*>|tbd|todo|[-?.\s]*", re.I | re.S)
TEST = re.compile(r"([\w@./\\-]+\.\w+)::\s*([^\s;|][^;|]*)")
FILE = r"[\w./-]+\.\w+(?::\d+)?"
NAME = r"(?=[\w.-]*(?:[_.\d-]|[a-z][A-Z]))[\w.-]+"      # `payment_job`, `payments.key`, never a plain word (`lock screen`)
IMPOSSIBLE = re.compile(rf"impossible: (?:constraint|lock|transaction|idempotency key)(?: {NAME})? \({FILE}\)")
GUARANTEE = "`impossible: <constraint | lock | transaction | idempotency key> (<file:line>)`"
READER = re.compile(r"[\w-]+/[\w./-]*\.\w+|[\w-]+\.\w+:\d+|https?://\S+")
FIELD = r"[\w-]+(?:\[\])?(?:\.[\w-]+(?:\[\])?)*"
NEW_FIELD = re.compile(r"\b(?:new|another|separate) (?:field|column)|\b(?:novo|outro) campo|\bcampo novo|\bnova coluna")


def plain(text):
    """Lower case and no accent."""
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))


def label(text, name):
    """The values written after `name:` at the start of a line, in a bullet, a quote or bold too."""
    return re.findall(LABEL % name, text, re.M | re.I)


def row_cells(line):
    """The cells of a table line, without backticks and bold: a closed value is the same with them. An escaped pipe
    stays inside its cell."""
    body = re.sub(r"(?<!\\)\|$", "", line.strip()[1:])
    return [c.replace("`", "").replace("**", "").strip() for c in re.split(r"(?<!\\)\|", body)]


def tables(text):
    """Every table of the text: a list of rows, the header first, without the separator line."""
    found, rows = [], []
    for line in text.splitlines() + [""]:
        if line.strip().startswith("|"):
            cells = row_cells(line)
            if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                rows.append(cells)
        elif rows:
            found.append(rows)
            rows = []
    return found


def section(text, name):
    m = re.search(rf"^##[ \t]+{re.escape(name)}[ \t]*\n(.*?)(?=^##[ \t]|\Z)", text, re.M | re.S)
    return m.group(1) if m else None


def names(value):
    """The names of a closed list, compared without case, accent or backticks."""
    return [n for n in (plain(v).strip(" `*.") for v in re.split(r"[;,]", value)) if n]


# ---- who declares the effect

def declared(text):
    """(effects, errors) of the `External effect:` line under the title; effects is None with no line, [] for none."""
    head = re.split(r"^## ", text, maxsplit=1, flags=re.M)[0]
    lines = [x for x in head.splitlines() if re.match(r"[ \t>*+-]*external effect", x, re.I)]
    values = label(head, "External effects?")
    if not lines:
        return None, []
    if len(lines) > 1 or len(values) != 1:
        return [], ["write one line `External effect: none`, or `External effect: <name>, <name>`, under the title"]
    if re.fullmatch(r"none\W*", values[0], re.I):
        return [], []
    effects = names(values[0])
    bad = not effects or BLANK.fullmatch(values[0]) or any(n == "none" or ":" in n or BLANK.fullmatch(n) for n in effects)
    return effects, [f"`External effect: {values[0]}`: write only `none`, or the name of each effect, with commas between"] if bad else []


def matrix_money(matrix):
    """What in the matrix says that money moves, or "". A `pure logic` change calculates and moves nothing
    (deliver-task, references/gate-selection.md). A negation counts only next to the word: `no money`."""
    lines = plain(matrix).splitlines()
    for row in lines:
        m = re.match(r"\|\s*req-(\d+)\s*\|", row)
        if m and re.search(r"double[- ]spend|parallel spends?\b|gasto duplo", row) and not re.search(
                r"out[- ]of[- ]scope|not applicable|fora do escopo|nao se aplica", row):
            return f"REQ-{m.group(1)} is a double spend row"
    gates = [re.sub(r"\b(?:no|not|without|sem|nao) (?:money|dinheiro)\b", "", x) for x in lines if re.search(r"\bgates\W*:", x)]
    named = any(re.search(r"\b(?:money|dinheiro)\b", x) for x in gates)
    return "the `Gates:` line has the money row" if named and "pure logic" not in plain(matrix) else ""


def approved(text, matrix, base):
    """(True when the matrix holds the approval of this spec and these requirements, why it could not be read). The label,
    the form of the line and the digest have one owner: check_matrix.py of the sibling `deliver-task`."""
    if not matrix:
        return False, " A spec already approved: run again with --matrix <matrix>."
    skill = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(os.path.dirname(skill), os.path.basename(skill).replace("spec-bdd", "deliver-task"), "scripts", "check_matrix.py")
    if not os.path.isfile(path):
        return False, " An approval in the matrix was not read: `deliver-task` is not installed beside this skill."
    spec = importlib.util.spec_from_file_location("check_matrix", path)
    cm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cm)
    label, _source = cm.approval_label(SimpleNamespace(approval_label=None, base=base, profile=None))
    header, rows = cm.table_rows(matrix, "ID")
    digest = cm.spec_digest(header, [r for r in rows if re.fullmatch(r"REQ-\d+", r[0])], text)
    ok = cm.approval(matrix, label.rstrip(" \t:"))[1:] == (digest, 1)
    hint = not ok and base is None and digest in matrix
    return ok, " The matrix signs this spec under another label: run again with --base <base>, which reads the profile." if hint else ""


def other_system(matrix):
    """The answer of D3 of the matrix, or "" when it names no system."""
    answer = next((r[2] for t in tables(matrix) for r in t if r[0] == "D3" and len(r) > 2), "")
    no = re.fullmatch(r"(?:none|nenhum|n/a|not applicable|nao se aplica)\s*(?:[:;,.(].*)?", plain(answer))
    return "" if no or BLANK.fullmatch(answer) else f"D3 names `{answer}`"


# ---- the table

def read_act(cell, effects):
    """(effect or "", fields it writes, what is wrong or "") of the second column: `call <effect> with key <field>`,
    `write <field> = <value>, <field>`, or `write <effect>: <field>` when the write is the effect itself."""
    call = re.fullmatch(rf"call (.+?)(?: with key {FIELD})?", cell)
    if call:
        effect = names(call.group(1))
        if len(effect) == 1 and effect[0] in effects:
            return effect[0], [], ""
        return "", [], (f"`{cell}` is not `call <effect> with key <field>` with a name of the `External effect:` line; "
                        "what it saves is a `write` row of its own")
    write = re.fullmatch(r"write (?:([^:=]+): *)?(.+)", cell)
    if not write:
        return "", [], "open the second column with `write` or `call`"
    effect = plain(write.group(1) or "").strip()
    items = [re.fullmatch(rf"({FIELD})(?:\s*=.*)?", i.strip()) for i in write.group(2).split(",")]
    if not all(items) or (effect and effect not in effects):
        return "", [], f"`{cell}` is not `write <field> = <value>, <field>`: only the fields, no other text"
    return effect, [i.group(1).lower() for i in items], ""


def cell_gap(cell, states, waivable):
    """What is missing in one cell, or ""."""
    if BLANK.fullmatch(cell):
        return "empty; write `<final state>: <how>; <path::name>`"
    if cell.lower().startswith("impossible"):
        if not waivable:
            return "never impossible: a process can die at any point and an answer can always be late; give the final state and its test"
        return "" if IMPOSSIBLE.fullmatch(cell) else f"the only accepted form is {GUARANTEE}, with nothing else; a name of one plain word (`lock orders`) stays out"
    if states and plain(re.split(r"[:;,(]", cell, maxsplit=1)[0]).strip() not in states:
        return f"opens with no final state ({', '.join(states)}); the only other form is {GUARANTEE}"
    return "" if TEST.search(cell) else "no test (path::name)"


def row_gaps(where, row, columns, states, used, is_call):
    """Gaps of the seven cells of one row. A test proves one cell of the whole section: `used` holds who has it."""
    gaps = []
    for path, i in columns.items():
        gap = cell_gap(row[i], states, not (path.startswith("Crash") or (path == "Late answer" and is_call)))
        tests = [] if gap or row[i].lower().startswith("impossible") else TEST.findall(row[i])
        if tests:
            test = os.path.normpath(tests[-1][0]).lower(), tests[-1][1].strip(" .\"'`").lower()
            first = used.setdefault(test, f"{where}, {path}")
            gap = "" if first == f"{where}, {path}" else f"same test as {first}; each cell has its own answer and its own test"
        if gap:
            gaps.append(f"{where}, {path}: {gap}")
    return gaps


def writes_gaps(rows, states, effects, used, name):
    """(errors, effects that have a row, {field: row where it is written}) of one writes table."""
    header, seen, fields = rows[0], set(), {}
    columns = {p: header.index(p) for p in PATHS if header.count(p) == 1}
    errors = [f"{name}{p}: no column of that name, or more than one" for p in PATHS if p not in columns]
    for n, row in enumerate(rows[1:], 1):
        where = f"{name}row {row[0] or n}"
        if len(row) != len(header):
            errors.append(f"{where}: {len(row)} cells, the header has {len(header)} (a pipe inside a cell is written \\|)")
            continue
        if row[0] != str(n):
            errors.append(f"{where}: number the rows 1, 2, 3 in the order they happen (here: {n})")
        effect, written, wrong = read_act(row[1], effects)
        if wrong:
            errors.append(f"{where}: {wrong}")
        seen.add(effect)
        for f in written:
            fields.setdefault(f, where)
        errors += row_gaps(where, row, columns, states, used, row[1].startswith("call"))
    if len(rows) == 1:
        errors.append(f"{name}the writes table has no row")
    return errors, seen, fields


def last(field):
    return field.rsplit(".", 1)[-1]


def field_gaps(rows, written, decisions, decisions_name):
    """Every written field says who else reads it and whether its meaning changes; a change is a decision. A field is
    the same with or without its table in front, unless two tables have that name."""
    errors, listed = [], []
    for row in rows:
        field, readers, meaning = (row + ["", "", ""])[:3]
        field = field.lower()
        listed.append(field)
        none = NONE.match(readers)
        if BLANK.fullmatch(readers) or not (none.group(1) if none else READER.search(readers)):
            errors.append(f"{field}: say who else reads it, each with its file (`impact-map` step 2), or `none: <reason>`")
        if meaning in ("new", "same"):
            continue
        n = re.fullmatch(r"changed: decision (\d+)", meaning)
        if not n:
            errors.append(f"{field}: the meaning is `new`, `same` or `changed: decision N`, found `{meaning}`")
            continue
        decision = next((" | ".join(d) for t in tables(decisions) for d in t[1:] if d[0] == n.group(1)), "")
        if not re.search(rf"(?<!\w){re.escape(last(field))}(?!\w)", decision.lower()):
            errors.append(f"{field}: decision {n.group(1)} of `## {decisions_name}` does not name it; a changed meaning is a decision row")
        elif not NEW_FIELD.search(plain(decision)):
            errors.append(f"{field}: decision {n.group(1)} does not say why not a new field")
    everyone = set(listed) | set(written)
    for f, where in written.items():
        twins = sorted(x for x in everyone if "." in x and last(x) == last(f))
        if len(twins) > 1 and last(f) in everyone:
            errors.append(f"{last(f)}: the name is in {', '.join(twins)}; write the table in front of it")
        elif f not in listed and not any(last(x) == f or x == last(f) for x in listed):
            errors.append(f"{f}: written by {where} and absent from the fields table")
    return errors


def table_gaps(body, effects, decisions, decisions_name):
    """(errors, note) of the `## Writes` section."""
    states = names(re.sub(r"\([^()]*\)", "", " ".join(label(body, "Final states")[:1])))
    errors = [] if states else [f"`Final states:` needs, on its own line, the closed list of states the flow may stop in; {COPY}"]
    all_tables = tables(body)
    writes = [t for t in all_tables if t[0][0] == "#"]
    opposite = " ".join(label(body, "Opposite flow"))
    n = re.fullmatch(r"table (\d+)", opposite)
    if not (1 < int(n.group(1)) <= len(writes) if n else re.fullmatch(r"none|task [\w#-]+", opposite)):
        errors.append("`Opposite flow:` says where the cancel or refund has its rows: `table N` of this section, `task <id>`, or `none`")
    if not writes:
        return errors + [f"`## Writes` has no table that opens with `| # | Write or call |`; {COPY}"], ""
    written, seen, used = {}, set(), {}
    for k, t in enumerate(writes, 1):
        gaps, done, fields = writes_gaps(t, states, effects, used, f"table {k}, " if len(writes) > 1 else "")
        errors += gaps
        seen |= done
        written = {**fields, **written}
    errors += [f"`{e}` is an external effect and has no row: `call {e} with key <field>`, in its place in the order" for e in effects if e not in seen]
    field_rows = [r for t in all_tables if t[0][0] == "Field" for r in t[1:]]
    if written and not field_rows:
        errors.append(f"no fields table (`| Field | Who else reads it | Meaning |`) for {', '.join(written)}")
    else:
        errors += field_gaps(field_rows, written, decisions, decisions_name)
    rows = sum(len(t) - 1 for t in writes)
    return errors, f"writes table: {len(effects)} effects, {rows} rows, {len(PATHS)} paths each, {len(field_rows)} fields"


def check(text, matrix, decisions_name="Decisions to confirm", base=None):
    effects, errors = declared(text)
    money = matrix_money(matrix or "")
    body = section(text, "Writes")
    if effects is None:
        ok, why = approved(text, matrix, base)
        other = money or other_system(matrix or "")
        if ok:
            return [], [], ("no `External effect:` line: do not edit the approved spec; the next delta adds the line"
                            + (f"\nWARNING: close `## Writes` in the next delta: {other}" if other else ""))
        return [], ["Does this flow have an external effect: money that moves, a document with legal value, a message out, a write "
                    "in a system that is not ours?" + (f" The matrix says that money moves ({money})." if money else "") + why,
                    f"a) yes: under the title write `External effect: <name>, <name>`, and close `## Writes`: {COPY}",
                    "b) no: under the title write `External effect: none`"], ""
    if errors:
        return errors, [], ""
    if not effects:
        if money:
            errors.append(f"the spec says `External effect: none` and the matrix says that money moves ({money}); correct one of them "
                          "(the matrix denies it with `no money`)")
        if body is not None:
            errors.append("the spec says `External effect: none` and has a `## Writes` section; correct one of them")
        return errors, [], ""
    if body is None:
        return [f"section missing: ## Writes, for {', '.join(effects)}: one row per write or call, seven paths each; {COPY}"], [], ""
    gaps, note = table_gaps(body, effects, section(text, decisions_name) or "", decisions_name)
    return gaps, [], note


if __name__ == "__main__":
    print("writes_table.py is read by check_spec.py; run check_spec.py spec.md --matrix <matrix>", file=sys.stderr)
    sys.exit(2)
