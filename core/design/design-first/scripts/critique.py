#!/usr/bin/env python3
"""Design critique of built screens (design-first Step 8): coverage of a critique and recurring corrections.

A critique trace is JSON, one file per critique (default folder design/<screen>/critique/):
  {"screen": "orders", "head": "<sha>", "verdict": "PASS" | "FIX",
   "shots": [{"state": "long-text", "viewport": 390, "file": "orders-long-text-390.png"}],
   "cannot_judge": [{"state": "slow-network", "viewport": 1440, "why": "no throttling in this runner"}],
   "findings": [{"key": "price-wraps-on-mobile", "rule": "<rule id of the design document or none>",
                 "state": "many-items", "viewport": 390, "evidence": "<file:line, measure or shot>",
                 "fix": "<the concrete change>"}]}

check      the trace judges --head (the commit under review); every required state x viewport has a
           screenshot that exists next to the trace, or a cannot_judge entry with the reason (never a
           silent gap); cannot_judge on more than a quarter of the pairs fails unless the trace holds
           owner_ok {date, text}; each finding has key, evidence and fix; a PASS verdict carries no
           finding bound to a rule
recurring  a correction (finding key) seen in --min distinct traces (default 3) must be written back
           to the design document as a rule: a list item or table row with the rule text and the marker
           `critique:<key>` (a marker alone, or in a comment line, is not a rule). One not
           written back fails, so the same correction never comes back a fourth time unnoticed

Usage:
  critique.py check --trace TRACE.json --head SHA [--states a,b,...] [--viewports 1440,390]
  critique.py recurring --traces DIR --design DESIGN.md [--min 3]
Exit 0 ok, 1 a gap or a correction not written back, 2 usage error. Standard library only. No network.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

WORST_CASE = ["default", "empty", "loading", "error", "one-item", "many-items", "long-text",
              "missing-optional", "no-permission", "slow-network"]
VIEWPORTS = [1440, 390]
KEY = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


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


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise SystemExit(f"critique.py: cannot read {path}: {e}")
    if not isinstance(data, dict):
        raise SystemExit(f"critique.py: {path} is not a JSON object")
    return data


def check(trace_path, states, viewports, head):
    t = load(trace_path)
    base = os.path.dirname(os.path.abspath(trace_path))
    out = []
    if str(t.get("head", "")) != head:
        out.append(f"trace judged head {t.get('head')!r}, not {head!r}: critique the commit under review")
    if t.get("verdict") not in ("PASS", "FIX"):
        out.append("verdict must be PASS or FIX")
    shots = {(s.get("state"), s.get("viewport")): s.get("file") for s in t.get("shots", []) if isinstance(s, dict)}
    unsure = {(c.get("state"), c.get("viewport")): c.get("why") for c in t.get("cannot_judge", []) if isinstance(c, dict)}
    for st in states:
        for vp in viewports:
            f = shots.get((st, vp))
            if f:
                if not os.path.isfile(os.path.join(base, f)):
                    out.append(f"{st} at {vp}: screenshot {f} does not exist")
            elif not str(unsure.get((st, vp)) or "").strip():
                out.append(f"{st} at {vp}: no screenshot and no cannot_judge reason")
    pairs = len(states) * len(viewports)
    unsure_used = sum(1 for st in states for vp in viewports
                      if not shots.get((st, vp)) and str(unsure.get((st, vp)) or "").strip())
    ok = t.get("owner_ok") if isinstance(t.get("owner_ok"), dict) else {}
    if unsure_used * 4 > pairs and not (ok.get("date") and str(ok.get("text", "")).strip()):
        out.append(f"cannot_judge on {unsure_used} of {pairs} pairs (more than a quarter): render the states, "
                   "or record owner_ok {date, text} accepting the gap")
    for i, fd in enumerate(t.get("findings", []), 1):
        if not isinstance(fd, dict):
            out.append(f"finding {i}: not an object")
            continue
        if not KEY.fullmatch(str(fd.get("key", ""))):
            out.append(f"finding {i}: key must be kebab-case (the same correction keeps the same key)")
        for k in ("evidence", "fix"):
            if not str(fd.get(k, "")).strip():
                out.append(f"finding {i} ({fd.get('key')}): {k} missing")
        if t.get("verdict") == "PASS" and str(fd.get("rule", "none")) != "none":
            out.append(f"finding {i} ({fd.get('key')}) breaks rule {fd.get('rule')} under a PASS verdict")
    return out


def recurring(folder, design, minimum):
    if not os.path.isfile(design):
        raise SystemExit(f"critique.py: design document not found: {design}")
    text = open(design, encoding="utf-8").read()
    seen = {}
    for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
        keys = {str(f.get("key")) for f in load(path).get("findings", []) if isinstance(f, dict) and f.get("key")}
        for k in keys:
            seen.setdefault(k, []).append(os.path.basename(path))
    out, ok = [], []
    for k, traces in sorted(seen.items()):
        if len(traces) < minimum:
            continue
        marker = re.compile(r"critique:" + re.escape(k) + r"(?![a-z0-9-])")
        rule_lines = [line for line in text.splitlines() if marker.search(line)
                      and re.match(r"\s*(?:[-*+]|\d+\.|\|)\s", line)
                      and len(re.sub(r"<!--.*?-->|critique:[a-z0-9-]+|[|*+\-\s\d.]", "", line)) >= 10]
        if rule_lines:
            ok.append(f"{k}: written back ({len(traces)} traces)")
        else:
            out.append(f"{k}: seen in {len(traces)} critiques ({', '.join(traces)}) and not written back to {os.path.basename(design)}")
    return out, ok


def main(argv=None):
    ap = OnceParser(description="Coverage of a design critique and recurring corrections.")
    ap.add_argument("command", choices=["check", "recurring"])
    ap.add_argument("--trace")
    ap.add_argument("--head")
    ap.add_argument("--states")
    ap.add_argument("--viewports")
    ap.add_argument("--traces")
    ap.add_argument("--design")
    ap.add_argument("--min", type=int, default=3)
    a = ap.parse_args(argv)
    if a.command == "check":
        if not a.trace or not a.head or a.traces or a.design:
            ap.error("check takes --trace and --head (and optional --states, --viewports)")
        if not os.path.isfile(a.trace):
            print(f"critique.py: trace not found: {a.trace}", file=sys.stderr)
            return 2
        states = [s for s in (a.states.split(",") if a.states else WORST_CASE) if s]
        try:
            viewports = [int(v) for v in a.viewports.split(",")] if a.viewports else VIEWPORTS
        except ValueError:
            ap.error("--viewports takes widths in px, for example 1440,390")
        bad = check(a.trace, states, viewports, a.head)
        for b in bad:
            print(f"FAIL {b}")
        print("critique: ok" if not bad else f"critique: FAIL {len(bad)}")
        return 1 if bad else 0
    if not a.traces or not a.design or a.trace:
        ap.error("recurring takes --traces DIR and --design FILE")
    if not os.path.isdir(a.traces) or a.min < 2:
        ap.error("--traces must be a folder and --min at least 2")
    bad, ok = recurring(a.traces, a.design, a.min)
    for line in ok:
        print(f"ok   {line}")
    for b in bad:
        print(f"FAIL {b}")
    print("recurring: ok" if not bad else f"recurring: FAIL {len(bad)} correction(s) to write back")
    return 1 if bad else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            sys.exit(2)
        raise
