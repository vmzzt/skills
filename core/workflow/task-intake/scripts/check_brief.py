#!/usr/bin/env python3
"""Check the `## Brief` table of a task brief (task-intake/references/brief-template.md).

Usage:
  check_brief.py <brief.md> --stage draft      # READY (exit 0) or DISCOVER (exit 1) with the list
  check_brief.py <brief.md> --stage approved   # no unknown, no [assumption], approval line present
Options:
  --approval-label TEXT   label of the approval line (default "Brief approved by owner at")

Rules:
  draft:    every one of the 10 fields is a row; a value that is not `unknown` carries a source tag
            ([src N], [repo path:line], [PR #N], [owner dd/mm], [assumption]). DISCOVER when Objective,
            Expected, Scope or Proof is unknown, or when more than 2 fields are unknown.
  approved: the draft rules, plus zero unknown, zero [assumption], and "<label>: dd/mm hh:mm".
Exit 0 ready, 1 not ready, 2 usage error.
"""
import argparse
import re
import sys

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


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("brief")
    p.add_argument("--stage", choices=["draft", "approved"], required=True)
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
    m = re.search(re.escape(label) + r"\s*:?[ \t]*(\S[^\n]*)", text)
    if not m or not re.search(r"\d{2}/\d{2}\s+\d{2}:\d{2}", m.group(1)):
        errors.append(f"'{label}: dd/mm hh:mm' missing")
    if errors:
        print("brief NOT ready for stage 'approved':")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"brief ready for stage 'approved': {len(FIELDS)} fields with sources")
    return 0


if __name__ == "__main__":
    sys.exit(main())
