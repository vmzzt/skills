#!/usr/bin/env python3
"""Check a spec written with spec-bdd/references/spec-template.md.

Checks: every scenario has Given/When/Then/Test with a layer; every requirement of the matrix
(REQ-1, REQ-2, ...) is covered by at least one scenario; required sections exist; the error-state table
only calls network/408/429/5xx transient; no em dash.

Usage: check_spec.py spec.md [--matrix requirements.md] [--sections "A,B,..."]
Exit 0 when ready for owner approval, 1 otherwise.
"""
import argparse
import re
import sys

SECTIONS = ["Scenarios", "Error states", "Changes per file", "Tests that are born", "Contract",
            "Env per environment", "Migration and data", "Rollout and rollback", "Observability",
            "Out of scope", "Decisions to confirm"]
TRANSIENT_OK = re.compile(r"\b(network|timeout de rede|408|429|5\d\d|5xx)\b", re.I)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("spec")
    p.add_argument("--matrix")
    p.add_argument("--sections", help="comma separated section names, in order")
    a = p.parse_args(argv)
    try:
        text = open(a.spec, encoding="utf-8").read()
        mt = open(a.matrix, encoding="utf-8").read() if a.matrix else None
    except OSError as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2
    errors = []

    if "\u2014" in text:
        errors.append("em dash found")

    sections = [s.strip() for s in a.sections.split(",")] if a.sections else SECTIONS
    heads = [h.strip() for h in re.findall(r"^##\s+(.+)$", text, re.M)]
    for s in sections:
        if s not in heads:
            errors.append(f"section missing: ## {s}")

    blocks = re.split(r"^###\s+", text, flags=re.M)[1:]
    scen = {}
    for b in blocks:
        title = b.splitlines()[0]
        m = re.match(r"(S\d+)\b.*?\(([^)]*)\)\s*$", title)
        if not m:
            continue
        sid, reqs = m.group(1), re.findall(r"REQ-\d+", m.group(2))
        scen[sid] = reqs
        body = b
        for kw in ("Given", "When", "Then"):
            if not re.search(rf"^\s*{kw}\s+[^<\s]", body, re.M):
                errors.append(f"{sid}: missing '{kw}'")
        t = re.search(r"^\s*Test:\s*(.+)$", body, re.M)
        if not t or re.fullmatch(r"<[^>]*>.*", t.group(1).strip()):
            errors.append(f"{sid}: missing 'Test:' with path and name")
        elif not re.search(r"layer:\s*(unit|integration|e2e)", t.group(1)):
            errors.append(f"{sid}: test without layer (unit | integration | e2e)")
        elif re.search(r"works correctly|should work", t.group(1), re.I):
            errors.append(f"{sid}: test name does not state the behavior")
        if not reqs:
            errors.append(f"{sid}: no requirement id in the title, e.g. (REQ-1)")
    if not scen:
        errors.append("no scenarios found (### S1: title (REQ-1))")

    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.strip().startswith("|") and cells and cells[0].lower().startswith("transient"):
            if not TRANSIENT_OK.search(cells[0] + " " + (cells[1] if len(cells) > 1 else "")):
                errors.append(f"transient row not network/408/429/5xx: {cells[0]}")

    # prose too: "a 400 is transient" is the same mistake as a wrong table row
    for n, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("|"):
            continue
        if re.search(r"definitive|(not|never) transient|n[aã]o (é )?transit", line, re.I):
            continue
        if re.search(r"\btransient\b", line, re.I) and re.search(r"\b4(0[0-79]|1\d|2[0-8]|[3-9]\d)\b|\b4xx\b", line):
            errors.append(f"line {n}: a 4xx other than 408 or 429 called transient: {line.strip()[:80]}")

    if mt is not None:
        req_ids = sorted(set(re.findall(r"^\|\s*(REQ-\d+)\s*\|", mt, re.M)), key=lambda x: int(x[4:]))
        covered = {r for rs in scen.values() for r in rs}
        for r in req_ids:
            if r not in covered:
                errors.append(f"{r}: requirement without scenario")

    if errors:
        print("spec NOT ready:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"spec ready: {len(scen)} scenarios, all sections present")
    return 0


if __name__ == "__main__":
    sys.exit(main())
