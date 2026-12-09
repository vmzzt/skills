#!/usr/bin/env python3
"""Check the response table of a review round (review, mode "answering review").

Usage: review_response.py <response.md>

Table: the first markdown table whose header starts with `Finding` and has a `Decision` column.
Columns: Finding | Where | Decision | Commit | Test | Reply
Decisions:
  fixed          needs Commit and Test (the regression test that fails without the fix)
  already-fixed  needs Commit (the earlier commit that fixed it)
  refused        needs a Reply with the technical reason and its evidence (path:line, output, link)
  asked          needs a Reply with the question; the round is not closed while one is open
  owner          a conflict with an owner decision: needs a Reply naming the decision; waits the owner
Exit 0 when every row is complete and no row is `asked` or `owner`; 1 otherwise; 2 usage error.
"""
import re
import sys

DECISIONS = {"fixed", "already-fixed", "refused", "asked", "owner"}


def main(argv):
    if len(argv) != 1 or argv[0].startswith("-"):
        print(__doc__ if argv[:1] in (["-h"], ["--help"]) else "usage: review_response.py <response.md>",
              file=sys.stdout if argv[:1] in (["-h"], ["--help"]) else sys.stderr)
        return 0 if argv[:1] in (["-h"], ["--help"]) else 2
    try:
        text = open(argv[0], encoding="utf-8").read()
    except (OSError, UnicodeDecodeError) as e:
        print(f"review_response: cannot read {argv[0]}: {getattr(e, 'strerror', None) or e}", file=sys.stderr)
        return 2
    lines = text.splitlines()
    header, rows = None, []
    for i, line in enumerate(lines):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.strip().startswith("|") and cells[0] == "Finding" and "Decision" in cells:
            header = cells
            for nxt in lines[i + 2:]:
                if not nxt.strip().startswith("|"):
                    break
                rows.append([c.strip() for c in nxt.strip().strip("|").split("|")])
            break
    if not header or not rows:
        print("response NOT ready: no table with 'Finding' and 'Decision' columns and at least one row")
        return 1
    idx = {n: k for k, n in enumerate(header)}

    def cell(r, name):
        k = idx.get(name)
        return r[k] if k is not None and k < len(r) else ""
    errors, counts = [], {d: 0 for d in sorted(DECISIONS)}
    for r in rows:
        f, d = r[0] or "?", cell(r, "Decision").lower()
        if d not in DECISIONS:
            errors.append(f"{f}: decision '{cell(r, 'Decision')}' is not one of {sorted(DECISIONS)}")
            continue
        counts[d] += 1
        if d in ("fixed", "already-fixed") and not re.search(r"[0-9a-f]{7,40}", cell(r, "Commit")):
            errors.append(f"{f}: {d} without a commit SHA")
        if d == "fixed" and not cell(r, "Test"):
            errors.append(f"{f}: fixed without the regression test")
        if d in ("refused", "asked", "owner") and not cell(r, "Reply"):
            errors.append(f"{f}: {d} without a reply")
        if d == "refused" and not re.search(r"\S+:\d+|https?://|exit \d", cell(r, "Reply")):
            errors.append(f"{f}: refused without evidence (path:line, link or command exit)")
        if d in ("asked", "owner"):
            errors.append(f"{f}: still open ({d}); the round closes after the answer")
    print("decisions: " + "  ".join(f"{k}={v}" for k, v in counts.items()))
    if errors:
        print("response NOT ready:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"response ready: {len(rows)} findings answered")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
