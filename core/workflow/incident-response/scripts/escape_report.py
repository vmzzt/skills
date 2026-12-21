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
  --threshold X    escape rate the owner accepts (default 0.05)
  --min-escapes N  fewer escaped PRs than N in a cell never decide anything (default 2)

An escape is a merged PR with one or more bugs: two bugs of the same PR count once.
Decision per cell: the 95 percent Wilson interval of escaped PRs / merged PRs. Only when its LOWER bound is
above the threshold, and the cell has at least --min-escapes escaped PRs and --min-prs PRs, the report
RECOMMENDS human review at that level. One escape among 10 PRs is noise, not evidence. The report
never changes a policy: the owner applies a recommendation with a reviewed change to the stage policy
(human-merge of that level, or a human review seat) or a house rule of the profile.

A line with result "reopened" and a merge_sha counts as merged: the PR reached the branch, and a bug
it caused is its escape. A PR with several lines counts once, at its earliest date (a later reopen
never moves the merge after the bug).

An escape is joined to its PR by "pr" or, when "pr" is null, by "origin_sha" against merge_sha (an
abbreviated sha of 7 or more characters joins when only one PR matches). An escape whose PR merged
outside the window is listed apart: it belongs to the report of the window of its merge. An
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
TRACED = ("bisect", "blame", "revert", "unknown")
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
    try:
        lines = open(path, encoding="utf-8").read().split("\n")
    except UnicodeDecodeError as e:
        raise SystemExit(f"escape_report.py: {path} is not UTF-8 text: {e}")
    for n, line in enumerate(lines, 1):
        if line.strip():
            try:
                out.append((n, json.loads(line)))
            except json.JSONDecodeError as e:
                out.append((n, e))
    return out


def wilson(k, n, z=1.96):
    """95 percent Wilson score interval of k successes in n trials."""
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return max(0.0, mid - half), min(1.0, mid + half)


def by_origin(by_sha, sha):
    """The PR whose merge commit is sha; an abbreviated sha joins only when one PR matches."""
    if not sha or sha in by_sha:
        return by_sha.get(sha)
    hits = {pr for full, pr in by_sha.items()
            if min(len(full), len(sha)) >= 7 and (full.startswith(sha) or sha.startswith(full))}
    return hits.pop() if len(hits) == 1 else None


def decide(n, escapes, min_prs, min_escapes, threshold, review):
    if n < min_prs:
        return "too few PRs to decide"
    low, high = wilson(escapes, n)
    if escapes >= min_escapes and low > threshold:
        return ("recommend to the owner: human review at this level" if review == "agent"
                else "recommend to the owner: find the missing check")
    if high <= threshold:
        return "agent review holds; keep measuring" if review == "agent" else "within threshold"
    return "not conclusive; keep measuring"


def main(argv=None):
    ap = OnceParser(description="Defect escape rate by risk level and review type.")
    ap.add_argument("--escapes", required=True)
    ap.add_argument("--log", action="append", required=True)
    ap.add_argument("--since")
    ap.add_argument("--until")
    ap.add_argument("--min-prs", type=int, default=10)
    ap.add_argument("--threshold", type=float, default=0.05)
    ap.add_argument("--min-escapes", type=int, default=2)
    a = ap.parse_args(argv)
    for d in (a.since, a.until):
        if d and not DATE.fullmatch(d):
            ap.error(f"date '{d}' is not YYYY-MM-DD")
    if a.min_prs < 1 or a.min_escapes < 1 or not 0 <= a.threshold <= 1:
        ap.error("--min-prs and --min-escapes must be 1 or more and --threshold between 0 and 1")
    for p in [a.escapes, *a.log]:
        if not os.path.isfile(p):
            print(f"escape_report.py: file not found: {p}", file=sys.stderr)
            return 2

    def in_window(date):
        return (not a.since or date >= a.since) and (not a.until or date <= a.until)

    def texts(rec, *keys):  # the keys that name or join a PR are text or null
        return all(rec.get(k) is None or isinstance(rec[k], str) for k in keys)

    bad = []
    merged = {}  # pr -> (level, review type, date, merge_sha)
    for path in a.log:
        for n, rec in jsonl(path):
            if isinstance(rec, Exception) or not isinstance(rec, dict):
                bad.append(f"{path}:{n}: not a JSON object")
                continue
            reached = rec.get("result") == "merged" or (rec.get("result") == "reopened" and rec.get("merge_sha"))
            if not reached or not rec.get("pr"):
                continue
            date, review = str(rec.get("date", "")), rec.get("review")
            level, review = rec.get("level_final"), review.get("type") if isinstance(review, dict) else None
            valid = level in LEVELS and review in REVIEW_TYPES
            if not DATE.fullmatch(date) or not texts(rec, "pr", "merge_sha") or (in_window(date) and not valid):
                bad.append(f"{path}:{n}: merged line needs date, level_final R0..R3 and review.type agent|human|both")
                continue
            prev = merged.get(rec["pr"])
            if prev is None or date < prev[2]:  # the first time the PR reached the branch is its merge date
                merged[rec["pr"]] = (level, review, date, rec.get("merge_sha") or (prev[3] if prev else None))
    by_sha = {v[3]: pr for pr, v in merged.items() if v[3]}

    counts = {}
    for level, review, date, _ in merged.values():
        if in_window(date):
            counts.setdefault((level, review), [0, set()])[0] += 1
    not_in_log, outside, unknown = [], [], []
    for n, esc in jsonl(a.escapes):
        where = f"{a.escapes}:{n}"
        if isinstance(esc, Exception) or not isinstance(esc, dict):
            bad.append(f"{where}: not a JSON object")
            continue
        if not DATE.fullmatch(str(esc.get("date", ""))) or not esc.get("bug") \
                or not texts(esc, "pr", "origin_sha"):
            bad.append(f"{where}: needs date YYYY-MM-DD and bug, with pr and origin_sha as text or null")
            continue
        if esc.get("traced_by") not in TRACED:
            bad.append(f"{where}: traced_by must be one of {sorted(TRACED)}")
            continue
        pr = esc.get("pr") or by_origin(by_sha, esc.get("origin_sha"))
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
        if not in_window(mdate):
            outside.append(f"{esc['bug']} -> {pr} (merged {mdate})")
            continue
        counts[(level, review)][1].add(pr)

    if bad:
        for b in bad:
            print(f"FAIL {b}")
        print(f"escape_report: FAIL {len(bad)} invalid record(s); no rate printed")
        return 1
    window = f"{a.since or 'start'} to {a.until or 'end'}"
    print(f"# Defect escape report ({window})\n")
    print(f"Threshold {a.threshold:.0%} escapes per merged PR. A cell is decided only with {a.min_prs} PRs and "
          f"{a.min_escapes} escaped PRs or more, on the 95% Wilson interval. A decision is a recommendation to the owner; "
          "the owner applies it with a reviewed change to the stage policy or a house rule.\n")
    print("| Level | Review | Merged PRs | Escaped PRs | Rate | 95% interval | Decision |")
    print("|---|---|---|---|---|---|---|")
    for level in LEVELS:
        for review in REVIEW_TYPES:
            if (level, review) not in counts:
                continue
            n, e = counts[(level, review)][0], len(counts[(level, review)][1])
            low, high = wilson(e, n)
            print(f"| {level} | {review} | {n} | {e} | {e / n:.1%} | {low:.1%} to {high:.1%} | "
                  f"{decide(n, e, a.min_prs, a.min_escapes, a.threshold, review)} |")
    print(f"\nEscapes whose PR is not in the wave log (level and review unknown): {len(not_in_log)}")
    for line in not_in_log:
        print(f"- {line}")
    print(f"Escapes whose PR merged outside the window: {len(outside)}")
    for line in outside:
        print(f"- {line}")
    print(f"Escapes with origin unknown: {len(unknown)}")
    for line in unknown:
        print(f"- {line}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            sys.exit(2)
        raise
