#!/usr/bin/env python3
"""Check a claim table (study/references/verify-text.md) and, optionally, the text it verifies.

Usage: check_claims.py <claims.md> [--text <file>] [--forbid WORD ...]

Table: the first markdown table whose header has the columns `#`, `Verdict` and `Evidence`.
Verdicts: SUPPORTED, CONTRADICTED, UNSUPPORTED, RULE.
Fails (exit 1) when: there is no row; a row has no verdict or an unknown one; a SUPPORTED or
CONTRADICTED row has no evidence; a non-SUPPORTED row has no correction; any row is not SUPPORTED
(the text is not ready to go out). With --text, also fails on an em dash or a forbidden word
(case-insensitive, whole word) in the text. Exit 0 ready, 2 usage error.
"""
import argparse
import re
import sys

VERDICTS = {"SUPPORTED", "CONTRADICTED", "UNSUPPORTED", "RULE"}


def claim_table(text):
    lines = text.splitlines()
    for i, line in enumerate(lines):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.strip().startswith("|") and cells and cells[0] == "#" and "Verdict" in cells and "Evidence" in cells:
            rows = []
            for nxt in lines[i + 2:]:
                if not nxt.strip().startswith("|"):
                    break
                rows.append([c.strip() for c in nxt.strip().strip("|").split("|")])
            return cells, rows
    return None, []


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("claims")
    p.add_argument("--text")
    p.add_argument("--forbid", action="append", default=[])
    a = p.parse_args(argv)
    try:
        table = open(a.claims, encoding="utf-8").read()
        body = open(a.text, encoding="utf-8").read() if a.text else None
    except (OSError, UnicodeDecodeError) as e:
        print(f"check_claims: cannot read: {getattr(e, 'strerror', None) or e}", file=sys.stderr)
        return 2
    header, rows = claim_table(table)
    errors, counts = [], {v: 0 for v in VERDICTS}
    if header is None or not rows:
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
