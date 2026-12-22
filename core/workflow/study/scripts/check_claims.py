#!/usr/bin/env python3
"""Check a claim table (study/references/verify-text.md) and, optionally, the text it verifies.

Usage: check_claims.py <claims.md> --text <file> [--forbid WORD ...]
       check_claims.py --digest <file>      # prints sha256:<12 hex> of the text, for the claims file

Table: the first markdown table whose header has the columns `#`, `Verdict` and `Evidence`.
Verdicts: SUPPORTED, CONTRADICTED, UNSUPPORTED, RULE.
A table of the text with a source column (Source, Sources, Fonte, Fontes, Origem, Evidence, Evidência) is a table of claims: each data row
is one claim, its source is in the row and is a place someone opens: a link, a path, a command in backticks, a hash or a PR or issue
number (anything else, "no source" or "pending" included, fails). A group title or a total is listed under `## Not claims`, and the claims file states
`Table rows verified: N of N SUPPORTED` with N the rows counted in the text; no row per sentence is needed for them.
Fails (exit 1) when: there is no row; a row has no verdict or an unknown one; a SUPPORTED or
CONTRADICTED row has no evidence; a non-SUPPORTED row has no correction; any row is not SUPPORTED
(the text is not ready to go out); the claims file has no line `Text sha256:<12 hex>` or it is not
the digest of --text now (the text changed after the check: stale); a quoted sentence of the table
is not in the text; a row or a 'Not claims' item quotes more than one sentence (one sentence each); a
sentence of the text (outside code blocks and tables) is neither quoted whole by a row (a fragment of it
covers nothing) nor
listed as `- "<sentence>"` under a `## Not claims` heading of the claims file; a data row of a table of the
text is not listed as `- <the row>: <evidence>` under a `## Table rows checked` heading. A pipe inside a
cell is written `\\|`. Also fails on an em dash or a forbidden word (case-insensitive, whole word) in
the text. Exit 0 ready, 2 usage error (also without --text).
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

VERDICTS = {"SUPPORTED", "CONTRADICTED", "UNSUPPORTED", "RULE"}


def split_row(line):
    """Cells of a table row; an escaped pipe (\\|) is text of the cell, as GitHub renders it."""
    line = re.sub(r"^\||(?<!\\)\|$", "", line.strip())
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)]


def claim_table(text):
    lines = text.splitlines()
    for i, line in enumerate(lines):
        cells = split_row(line)
        if line.strip().startswith("|") and cells and cells[0] == "#" and "Verdict" in cells and "Evidence" in cells:
            rows = []
            for nxt in lines[i + 2:]:
                if not nxt.strip().startswith("|"):
                    break
                rows.append(split_row(nxt))
            return cells, rows
    return None, []


def digest(body):
    return "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]


def squash(t):
    return re.sub(r"\s+", " ", t).strip()


def sentences(body):
    """Sentences of the text: prose lines outside code fences, without table rows and list markers."""
    keep, fence = [], False
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            fence = not fence
            continue
        if fence or s.startswith("|") or not s:
            keep.append("\n")
            continue
        keep.append(re.sub(r"^(#+|[-*+]|\d+[.)])\s+", "", s))
    out = []
    for para in " ".join(keep).split("\n"):
        out += [x.strip() for x in re.split(r"(?<=[.!?])\s+", squash(para)) if x.strip()]
    return out


SOURCE_COLUMNS = {"source", "sources", "fonte", "fontes", "origem", "evidence", "evidências", "evidencias", "evidência", "evidencia"}
# A source is a place someone opens: a link, a path, a command in backticks, a hash, or the number of a PR or an issue.
# No word list: "no source", "to confirm" and "pending" fail because none of these shapes is in them.
PLACE = [
    re.compile(r"https?://\S+|\bwww\.\S+"),
    re.compile(r"`[^`]*[A-Za-z0-9][^`]*`"),   # a command in backticks, even one word (`uptime`); a dash in backticks is none
    # a path needs a letter (a date is not a path) and a real extension of 2 to 6 letters ("n.a." is not a file)
    re.compile(r"(?<![\w/])(?=[\w./~-]*[A-Za-z])(?:(?:\.{0,2}/|~/)?[\w.-]+(?:/[\w.-]+){2,}|[\w.-]*[\w-]\.[A-Za-z]{2,6}(?::\d+)?(?![\w/])"
               r"|[\w.-]+(?:/[\w.-]+)*/[\w-]+\.[A-Za-z]{2,6}(?::\d+)?(?![\w/])|(?:\.{1,2}|~)?/[\w.-]+)"),
    re.compile(r"(?<![\w])(?=[0-9a-f]*[0-9])(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}(?![\w])"),   # a hash
    re.compile(r"(?<![\w])#\d+\b|\b(?:PR|MR|issue|pull)\s*#?\d+\b", re.I),
]


def has_place(cell):
    return any(p.search(cell) for p in PLACE)


def text_tables(body):
    """Tables of the text outside code fences, as lists of squashed lines (header, separator, data rows)."""
    tables, cur, fence = [], [], False
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            fence = not fence
        if s.startswith("|") and not fence:
            cur.append(squash(s))
        elif cur:
            tables.append(cur)
            cur = []
    if cur:
        tables.append(cur)
    return tables


def source_column(header_line):
    cells = [c.strip("*_` ").lower() for c in split_row(header_line)]
    return next((n for n, c in enumerate(cells) if c in SOURCE_COLUMNS), None)


def sourced_rows(body, table=""):
    """Data rows of the tables of the text that have a source column: (row, source cell). Each row is one claim
    and its source is in its own line."""
    out = []
    skipped = set(not_claims(table))
    for item in rows_checked(table):
        for t in text_tables(body):
            skipped.update(r for r in t if item.startswith(r) and re.match(r"`?\s*:\s*\S", item[len(r):]))
    for t in text_tables(body):
        col = source_column(t[0])
        if col is None:
            continue
        data = t[2:] if len(t) > 1 and re.fullmatch(r"\|[-:| ]*-[-:| ]*", t[1]) else t[1:]
        for row in data:
            if row in skipped:   # a group title or a total: listed by the verifier as no claim
                continue
            cells = split_row(row)
            out.append((row, cells[col] if col < len(cells) else ""))
    return out


def table_rows(body):
    """Data rows of the tables of the text with no source column, outside code fences: not the separator,
    not the header above it. They are listed under 'Table rows checked'."""
    rows = []
    for t in text_tables(body):
        if source_column(t[0]) is not None:
            continue
        rule = [bool(re.fullmatch(r"\|[-:| ]*-[-:| ]*", s)) for s in t] + [False]
        rows += [s for n, s in enumerate(t) if not rule[n] and not rule[n + 1]]
    return rows


def rows_checked(table):
    """Lines `- <row>: <evidence>` under a '## Table rows checked' heading, without marker and backquotes."""
    m = re.search(r"^##\s+Table rows checked\s*$(.*?)(?=^#|\Z)", table, re.M | re.S)
    return [squash(x).lstrip("`") for x in re.findall(r"^\s*[-*]\s+(.+)$", m.group(1), re.M)] if m else []


def not_claims(table):
    """Quoted sentences listed under a '## Not claims' heading (opinion, intent)."""
    m = re.search(r"^##\s+Not claims\s*$(.*?)(?=^#|\Z)", table, re.M | re.S)
    return [squash(q) for q in re.findall(r"^\s*[-*]\s+\"(.+)\"\s*$", m.group(1), re.M)] if m else []


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("claims", nargs="?")
    p.add_argument("--text")
    p.add_argument("--digest", metavar="TEXT")
    p.add_argument("--forbid", action="append", default=[])
    a = p.parse_args(argv)
    if a.digest:
        try:
            print(digest(open(a.digest, encoding="utf-8").read()))
        except (OSError, UnicodeDecodeError) as e:
            print(f"check_claims: cannot read: {getattr(e, 'strerror', None) or e}", file=sys.stderr)
            return 2
        return 0
    if not a.claims or not a.text:
        p.print_usage(sys.stderr)
        print("check_claims: <claims.md> and --text <file> are required; a table checked against no text proves nothing",
              file=sys.stderr)
        return 2
    try:
        table = open(a.claims, encoding="utf-8").read()
        body = open(a.text, encoding="utf-8").read() if a.text else None
    except (OSError, UnicodeDecodeError) as e:
        print(f"check_claims: cannot read: {getattr(e, 'strerror', None) or e}", file=sys.stderr)
        return 2
    header, rows = claim_table(table)
    errors, counts = [], {v: 0 for v in VERDICTS}
    sourced = sourced_rows(body, table) if body is not None else []
    if (header is None or not rows) and sourced:
        pass   # a text that is a sourced table: its claims are the rows, counted below
    elif header is None or not rows:
        errors.append("no claim table with columns '#', 'Verdict', 'Evidence' and at least one row")
    else:
        idx = {name: n for n, name in enumerate(header)}

        def cell(r, name):
            n = idx.get(name)
            return r[n] if n is not None and n < len(r) else ""
        for r in rows:
            num, verdict = r[0], cell(r, "Verdict").upper()
            if verdict not in VERDICTS:
                errors.append(f"row {num}: verdict '{cell(r, 'Verdict')}' is not one of {sorted(VERDICTS)}")
                continue
            counts[verdict] += 1
            if verdict in ("SUPPORTED", "CONTRADICTED") and not cell(r, "Evidence"):
                errors.append(f"row {num}: {verdict} without evidence")
            if verdict != "SUPPORTED":
                if "Correction" in idx and not cell(r, "Correction"):
                    errors.append(f"row {num}: {verdict} without a correction (rewrite or 'remove')")
                errors.append(f"row {num}: {verdict}; fix the text before it goes out")
    if body is not None:
        m = re.search(r"^Text\s+(sha256:[0-9a-f]{12})\b", table, re.M)
        now = digest(body)
        if not m:
            errors.append(f"claims file has no 'Text {now}' line (check_claims.py --digest <text>)")
        elif m.group(1) != now:
            errors.append(f"claims are stale: checked {m.group(1)}, text is now {now}; check the changed text again")
        col = next((c for c in ("Sentence", "Claim") if c in (header or [])), None)
        flat = squash(body)
        quotes = []
        for r in rows if col else []:
            quote = squash(r[header.index(col)] if header.index(col) < len(r) else "").strip("\"'`")
            quotes.append(quote)
            if quote and quote not in flat:
                errors.append(f"row {r[0]}: sentence not in the text: {quote[:60]}")
            if len(sentences(quote)) > 1:
                errors.append(f"row {r[0]}: quotes {len(sentences(quote))} sentences; one sentence per row, "
                              "each with its own evidence")
        for q in not_claims(table):
            if len(sentences(q)) > 1:
                errors.append(f"'Not claims' item quotes {len(sentences(q))} sentences; one sentence per item: {q[:60]}")
        covered = [q for q in quotes + not_claims(table) if q]
        for sent in sentences(body):
            if not any(sent in q for q in covered):   # the whole sentence, never a fragment of it
                errors.append(f"sentence not checked: \"{sent[:80]}\" (a row, or listed under '## Not claims')")
        listed = rows_checked(table)
        for row in table_rows(body):
            if not any(re.match(r"`?\s*:\s*\S", x[len(row):]) for x in listed if x.startswith(row)):
                errors.append(f"table row of the text not checked: {row[:80]} "
                              "(list it as '- <row>: <evidence>' under '## Table rows checked')")
        if sourced:
            m = re.search(r"^Table rows verified:\s*(\d+) of (\d+) (\w+)\s*$", table, re.M)
            if not m:
                errors.append(f"claims file has no 'Table rows verified: {len(sourced)} of {len(sourced)} SUPPORTED' line "
                              f"(the text has {len(sourced)} table rows with a source column)")
            elif int(m.group(1)) != len(sourced) or int(m.group(2)) != len(sourced):
                errors.append(f"table rows verified: the line says {m.group(1)} of {m.group(2)}, the text has {len(sourced)} rows")
            elif m.group(3).upper() != "SUPPORTED":
                errors.append(f"table rows verified: {m.group(3)}; every row must be SUPPORTED (fix the text before it goes out)")
            for row, src in sourced:
                if not has_place(src):
                    errors.append(f"table row has no source someone can open (a link, a path, a command in backticks, a hash, "
                                  f"or a PR or issue number) in its own line: {row[:80]}. UNSUPPORTED until it has one; a group "
                                  f"title or a total goes under '## Not claims' as - \"<row>\"")
        if "—" in body or "–" in body:
            errors.append("text: em dash or en dash")
        for w in a.forbid:
            if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", body, re.I):
                errors.append(f"text: forbidden word '{w}'")
    print("claims: " + "  ".join(f"{k.lower()}={counts[k]}" for k in sorted(VERDICTS)))
    if errors:
        print("text NOT ready:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("text ready: every claim supported")
    return 0


if __name__ == "__main__":
    sys.exit(main())
