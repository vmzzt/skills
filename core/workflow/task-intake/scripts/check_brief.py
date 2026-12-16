#!/usr/bin/env python3
"""Check the `## Brief` table of a task brief (task-intake/references/brief-template.md).

Usage:
  check_brief.py <brief.md> --stage draft      # READY (exit 0) or DISCOVER (exit 1) with the list
  check_brief.py <brief.md> --stage approved   # no unknown, no [assumption], approval line present
  check_brief.py <brief.md> --digest           # sha256:<12 hex> of the Brief table, for the approval line
Options:
  --approval-label TEXT   label of the approval line (default "Brief approved by owner at")

Rules:
  draft:    every one of the 10 fields is a row; a value that is not `unknown` carries a source tag
            ([src N], [repo path:line], [PR #N], [owner dd/mm], [assumption]). DISCOVER when Objective,
            Expected, Scope or Proof is unknown, or when more than 2 fields are unknown.
  approved: the draft rules, plus zero unknown, zero [assumption], and an own line (not quoted, not in
            a table) "<label>: dd/mm hh:mm sha256:<12 hex>" whose digest equals --digest now: an
            edit of the brief after the OK makes the approval stale.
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
TAG = re.compile(r"\[(src \d+|repo [^\]]+|PR #\d+|owner \d{2}/\d{2}|assumption)\]")
DEFAULT_LABEL = "Brief approved by owner at"


def brief_rows(text):
    """Rows of the first table after the '## Brief' heading, keyed by the Field column."""
    m = re.search(r"^##\s+Brief\s*$", text, re.M)
    if not m:
        return None
    rows = {}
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
        if not cells or cells[0] in ("Field", "") or set(cells[0]) <= set("-: "):
            continue
        value = cells[1] if len(cells) > 1 else ""
        source = cells[2] if len(cells) > 2 else ""
        rows[cells[0]] = (value, source)
    return rows


def digest(rows):
    body = "\n".join(f"{f}\t{rows.get(f, ('', ''))[0]}\t{rows.get(f, ('', ''))[1]}" for f in FIELDS)
    return "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]


def approval(text, label):
    """(time, digest, count) of the approval line: its own line, not quoted, not a table row, not inside
    a fenced or indented code block (4 spaces or a tab) or an HTML comment. count > 1 is an error of the caller (which OK counts?)."""
    rx = re.compile(r"^ {0,3}" + re.escape(label) + r"[ \t]*:?[ \t]*(\d{2}/\d{2}[ \t]+\d{2}:\d{2})\b([^\n]*)$")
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
    if not found:
        return None, None, 0
    m = found[0]
    d = re.search(r"sha256:[0-9a-f]{12}\b", m.group(2))
    return m.group(1), d.group(0) if d else None, len(found)


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("brief")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--stage", choices=["draft", "approved"], action=Once)
    g.add_argument("--digest", action="store_true")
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
            errors.append(f"{f}: value without a source tag ([src N], [repo path:line], [PR #N], [owner dd/mm], [assumption])")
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
    now = digest(rows)
    if not when:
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
    print(f"brief ready for stage 'approved': {len(FIELDS)} fields with sources")
    return 0


if __name__ == "__main__":
    sys.exit(main())
