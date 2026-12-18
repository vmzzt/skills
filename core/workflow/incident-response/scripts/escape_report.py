#!/usr/bin/env python3
"""Defect escape report: production bugs traced to the PR that introduced them, joined with the wave
log, as an escape rate per risk level and review type (agent, human, both).

Inputs:
  --escapes FILE   JSON Lines, one production bug per line:
                   {"date": "YYYY-MM-DD", "bug": "<incident or ticket key>", "pr": "<URL or null>",
                    "origin_sha": "<commit or null>", "traced_by": "bisect|blame|revert|unknown",
                    "evidence": "<the bisect or blame line>"}
  --log FILE       the wave log of ship-wave (repeatable): merged PRs with level_final and review.type
  --since, --until YYYY-MM-DD   window of merges counted (default: everything in the log)
  --min-prs N      fewer merged PRs than N in a cell: "too few to decide" (default 10)
  --threshold X    escape rate above X: human review stays (or becomes) mandatory at that level (default 0.05)

An escape is joined to its PR by "pr" or, when "pr" is null, by "origin_sha" against merge_sha. An
escape whose PR is not in the log is listed apart (level and review type unknown), never dropped; one
with no origin is "origin unknown". A PR merged after the bug was seen is refused (impossible order).

Output: a Markdown table (level, review type, merged PRs, escapes, rate, decision) and the lists of
unmatched escapes. Exit 0 report written; 1 an input record is invalid; 2 usage error.
Standard library only. No network.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

LEVELS = ["R0", "R1", "R2", "R3"]
REVIEW_TYPES = ["agent", "both", "human"]
TRACED = {"bisect", "blame", "revert", "unknown"}
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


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
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)


def jsonl(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if line.strip():
                try:
                    out.append((n, json.loads(line)))
                except json.JSONDecodeError as e:
                    out.append((n, e))
    return out


def decide(n, escapes, min_prs, threshold, review):
    if n < min_prs:
        return "too few PRs to decide"
    rate = escapes / n
    if rate > threshold:
        return "human review mandatory at this level" if review == "agent" else "above threshold: find the missing check"
    return "agent review holds; keep measuring" if review == "agent" else "within threshold"


def main(argv=None):
    ap = OnceParser(description="Defect escape rate by risk level and review type.")
    ap.add_argument("--escapes", required=True)
    ap.add_argument("--log", action="append", required=True)
    ap.add_argument("--since")
    ap.add_argument("--until")
    ap.add_argument("--min-prs", type=int, default=10)
    ap.add_argument("--threshold", type=float, default=0.05)
    a = ap.parse_args(argv)
    for d in (a.since, a.until):
        if d and not DATE.fullmatch(d):
            ap.error(f"date '{d}' is not YYYY-MM-DD")
    if a.min_prs < 1 or not 0 <= a.threshold <= 1:
        ap.error("--min-prs must be 1 or more and --threshold between 0 and 1")
    for p in [a.escapes, *a.log]:
        if not os.path.isfile(p):
            print(f"escape_report.py: file not found: {p}", file=sys.stderr)
            return 2

    bad = []
    merged = {}  # pr -> (level, review type, date, merge_sha)
    for path in a.log:
        for n, rec in jsonl(path):
            if isinstance(rec, Exception) or not isinstance(rec, dict):
                bad.append(f"{path}:{n}: not a JSON object")
                continue
            if rec.get("result") != "merged" or not rec.get("pr"):
                continue
            date = str(rec.get("date", ""))
            if (a.since and date < a.since) or (a.until and date > a.until):
                continue
            level, review = rec.get("level_final"), (rec.get("review") or {}).get("type")
            if level not in LEVELS or review not in REVIEW_TYPES or not DATE.fullmatch(date):
                bad.append(f"{path}:{n}: merged line needs date, level_final R0..R3 and review.type agent|human|both")
                continue
            merged[rec["pr"]] = (level, review, date, rec.get("merge_sha"))
    by_sha = {v[3]: pr for pr, v in merged.items() if v[3]}

    counts = {}
    for level, review, _, _ in merged.values():
        counts.setdefault((level, review), [0, 0])[0] += 1
    not_in_log, unknown = [], []
    for n, esc in jsonl(a.escapes):
        where = f"{a.escapes}:{n}"
        if isinstance(esc, Exception) or not isinstance(esc, dict):
            bad.append(f"{where}: not a JSON object")
            continue
        if not DATE.fullmatch(str(esc.get("date", ""))) or not esc.get("bug"):
            bad.append(f"{where}: needs date YYYY-MM-DD and bug")
            continue
        if esc.get("traced_by") not in TRACED:
            bad.append(f"{where}: traced_by must be one of {sorted(TRACED)}")
            continue
        pr = esc.get("pr") or by_sha.get(esc.get("origin_sha"))
        if not pr and not esc.get("origin_sha"):
            unknown.append(esc["bug"])
            continue
        if esc["traced_by"] != "unknown" and not str(esc.get("evidence", "")).strip():
            bad.append(f"{where}: traced by {esc['traced_by']} needs the evidence line")
            continue
        if pr not in merged:
            not_in_log.append(f"{esc['bug']} -> {pr or esc.get('origin_sha')}")
            continue
        level, review, mdate, _ = merged[pr]
        if mdate > esc["date"]:
            bad.append(f"{where}: {pr} merged {mdate}, after the bug was seen {esc['date']}")
            continue
        counts[(level, review)][1] += 1

    if bad:
        for b in bad:
            print(f"FAIL {b}")
        print(f"escape_report: FAIL {len(bad)} invalid record(s); no rate printed")
        return 1
    window = f"{a.since or 'start'} to {a.until or 'end'}"
    print(f"# Defect escape report ({window})\n")
    print(f"Threshold {a.threshold:.0%} escapes per merged PR; a cell with fewer than {a.min_prs} PRs is not decided.\n")
    print("| Level | Review | Merged PRs | Escapes | Rate | Decision |")
    print("|---|---|---|---|---|---|")
    for level in LEVELS:
        for review in REVIEW_TYPES:
            if (level, review) not in counts:
                continue
            n, e = counts[(level, review)]
            print(f"| {level} | {review} | {n} | {e} | {e / n:.1%} | {decide(n, e, a.min_prs, a.threshold, review)} |")
    print(f"\nEscapes whose PR is not in the wave log (level and review unknown): {len(not_in_log)}")
    for line in not_in_log:
        print(f"- {line}")
    print(f"Escapes with origin unknown: {len(unknown)}")
    for line in unknown:
        print(f"- {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
