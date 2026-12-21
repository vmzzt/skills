#!/usr/bin/env python3
"""Append estimated against real of one closed delivery to the estimate history of the profile.

Usage:
  record_actual.py --history H --id ID --class CLASS --risk R1 --agent-h 2.5 [--clock-h 6]
                   [--human-wait-h 1] [--review-wait-h 2] [--estimate-h 4] [--p50 2 --p80 3.5 --p90 5]
                   [--files 4 --lines 120] [--factors "human_wait;flaky_area"] [--closed 2026-12-09]
                   [--replace]
  record_actual.py --history H --id ID ... --transcripts a.jsonl b.jsonl [--idle-min 15] [--tool-cap-min 60]
                   (agent hours measured from the agent transcripts instead of --agent-h)

Agent hours from transcripts: every event with an ISO `timestamp` field; a gap counts when it is shorter
than --idle-min, or shorter than --tool-cap-min when the event before it started a tool call (a build
or a test run is work, a wait for a person is not). Each transcript is summed apart, so parallel
agents add up. The history columns are documented in estimate.py.

Prints one line: real against P80 (inside or outside) and real/estimate. Exit 0 ok, 2 usage error.
"""
import argparse
import csv
import datetime as dt
import json
import os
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

COLUMNS = ["id", "closed", "class", "risk", "estimate_h", "agent_h", "clock_h", "human_wait_h",
           "review_wait_h", "files", "lines", "factors", "p50_h", "p80_h", "p90_h"]
CLASSES = ["ui-tweak", "ui-flow", "backend-feature", "security-boundary", "bugfix", "release",
           "test-proof", "integration", "review-round", "study"]


def die(msg):
    print(f"record_actual.py: {msg}", file=sys.stderr)
    sys.exit(2)


def transcript_hours(paths, idle_min, tool_cap_min):
    total = 0.0
    for p in paths:
        if not os.path.isfile(p):
            die(f"transcript not found: {p}")
        ev = []
        with open(p, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                ts = m.get("timestamp") if isinstance(m, dict) else None
                if not ts:
                    continue
                try:
                    t = dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
                except ValueError:
                    continue
                content = (m.get("message") or {}).get("content") if isinstance(m.get("message"), dict) else None
                tool = isinstance(content, list) and any(
                    isinstance(c, dict) and c.get("type") == "tool_use" for c in content)
                ev.append((t, tool))
        ev.sort()
        for (a, tool), (b, _) in zip(ev, ev[1:]):
            gap = b - a
            if gap < idle_min * 60 or (tool and gap < tool_cap_min * 60):
                total += gap
    return total / 3600


def fmt(x):
    return "" if x is None else (f"{x:.2f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x))


def main():
    p = OnceParser(description=__doc__.split("\n")[0])
    p.add_argument("--history", required=False)
    p.add_argument("--id")
    p.add_argument("--class", dest="cls")
    p.add_argument("--risk")
    p.add_argument("--agent-h", type=float)
    p.add_argument("--transcripts", nargs="+")
    p.add_argument("--idle-min", type=float, default=15)
    p.add_argument("--tool-cap-min", type=float, default=60)
    p.add_argument("--clock-h", type=float)
    p.add_argument("--human-wait-h", type=float)
    p.add_argument("--review-wait-h", type=float)
    p.add_argument("--estimate-h", type=float)
    p.add_argument("--p50", type=float)
    p.add_argument("--p80", type=float)
    p.add_argument("--p90", type=float)
    p.add_argument("--files", type=int)
    p.add_argument("--lines", type=int)
    p.add_argument("--factors", default="")
    p.add_argument("--closed")
    p.add_argument("--replace", action="store_true")
    try:
        a = p.parse_args()
    except SystemExit as e:
        sys.exit(2 if e.code else 0)
    for need in ("history", "id", "cls", "risk"):
        if not getattr(a, need):
            die(f"missing --{need.replace('cls', 'class')}")
    if a.cls not in CLASSES:
        die(f"unknown class {a.cls!r} (classes: {', '.join(CLASSES)})")
    if a.risk not in ("R0", "R1", "R2", "R3"):
        die("risk must be R0, R1, R2 or R3")
    if (a.agent_h is None) == (not a.transcripts):
        die("give exactly one of --agent-h or --transcripts")
    agent = a.agent_h if a.agent_h is not None else transcript_hours(a.transcripts, a.idle_min, a.tool_cap_min)
    if agent <= 0:
        die("agent hours must be above 0")
    for name in ("clock_h", "human_wait_h", "review_wait_h", "estimate_h", "p50", "p80", "p90"):
        v = getattr(a, name)
        if v is not None and v < 0:
            die(f"--{name.replace('_', '-')} must not be negative")
    a.history = os.path.expanduser(a.history)
    closed = a.closed or dt.date.today().isoformat()
    try:
        dt.date.fromisoformat(closed)
    except ValueError:
        die(f"--closed is not an ISO date: {closed}")
    row = {"id": a.id, "closed": closed, "class": a.cls, "risk": a.risk, "estimate_h": fmt(a.estimate_h),
           "agent_h": fmt(round(agent, 2)), "clock_h": fmt(a.clock_h), "human_wait_h": fmt(a.human_wait_h),
           "review_wait_h": fmt(a.review_wait_h), "files": fmt(a.files), "lines": fmt(a.lines),
           "factors": ";".join(x.strip() for x in a.factors.split(";") if x.strip()),
           "p50_h": fmt(a.p50), "p80_h": fmt(a.p80), "p90_h": fmt(a.p90)}
    rows, cols = [], list(COLUMNS)
    if os.path.isfile(a.history):
        with open(a.history, newline="", encoding="utf-8") as f:
            try:
                r = csv.DictReader(f)
                cols = list(r.fieldnames or COLUMNS)
                rows = list(r)
            except (UnicodeDecodeError, csv.Error) as e:
                die(f"{a.history} is not a UTF-8 CSV: {e}")
        missing = [c for c in COLUMNS if c not in cols]
        cols += missing
    if any(x.get("id") == a.id for x in rows):
        if not a.replace:
            die(f"id {a.id} is already in the history (use --replace to overwrite it)")
        rows = [x for x in rows if x.get("id") != a.id]
    rows.append(row)
    d = os.path.dirname(os.path.abspath(a.history))
    if not os.path.isdir(d):
        die(f"folder not found: {d}")
    tmp = a.history + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, a.history)
    parts = [f"recorded {a.id}: agent {agent:.2f} h"]
    if a.p80 is not None:
        parts.append("inside P80" if agent <= a.p80 else f"OUTSIDE P80 ({a.p80:g} h)")
    if a.estimate_h:
        parts.append(f"real/estimate {agent / a.estimate_h:.2f}")
    print("; ".join(parts) + f"; history has {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
