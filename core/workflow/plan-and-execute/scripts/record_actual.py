#!/usr/bin/env python3
"""Append estimated against real of one closed delivery to the estimate history of the profile.

Usage:
  record_actual.py --history H --id ID --class CLASS --risk R1 --agent-h 2.5 [--clock-h 6]
                   [--human-wait-h 1] [--review-wait-h 2] [--estimate-h 4] [--p50 2 --p80 3.5 --p90 5]
                   [--files 4 --lines 120] [--factors "human_wait;flaky_area"] [--closed 2026-12-09]
                   [--replace]
  record_actual.py --history H --id ID ... --transcripts a.jsonl b.jsonl [--idle-min 15] [--tool-cap-min 60]
                   [--since ISO] [--until ISO]
                   (active and agent hours measured from the agent transcripts instead of --agent-h)
  record_actual.py --check --history H --id ID
                   (exit 1, with the line that solves it, while the delivery has no measured active_h)

Three times, never mixed: active_h, the hours in which at least one agent worked (the union of their intervals;
only transcripts give it, nobody types it, and quote.py dates come from it); agent_h, the sum of the agents;
clock_h, from the request to the merge, nights and waits included.

Agent hours from transcripts: every event with an ISO `timestamp` field; a gap counts when it is shorter
than --idle-min, or shorter than --tool-cap-min when the event before it started a tool call (a build
or a test run is work, a wait for a person is not). Each transcript is summed apart, so parallel
agents add up. active_h uses the same gaps, merged over every transcript, without the ones that wait for a person:
from the last words of the agent to a typed message, short ones too, and a question asked by a tool. A permission
prompt leaves no mark in the transcript, so its wait counts as the tool that ran. The subagents of a session
(<session>/subagents/*.jsonl) are read with it. --since and --until cut a session that made two deliveries. The
history columns are documented in estimate.py.

--p50, --p80 and --p90 are the forecast of the active hours (quote.py) when they are measured, else of the agent hours.
Prints one line: real against P80 (inside or outside) and real/estimate. Exit 0 ok, 1 --check
found no measured delivery, 2 usage error.
"""
import argparse
import csv
import datetime as dt
import glob
import json
import math
import os
import shlex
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

COLUMNS = ["id", "closed", "class", "risk", "estimate_h", "active_h", "agent_h", "clock_h",
           "human_wait_h", "review_wait_h", "ci_wait_h", "files", "lines", "factors", "p50_h", "p80_h", "p90_h"]
CLASSES = ["ui-tweak", "ui-flow", "backend-feature", "security-boundary", "bugfix", "release",
           "test-proof", "integration", "review-round", "study"]


def die(msg):
    print(f"record_actual.py: {msg}", file=sys.stderr)
    sys.exit(2)


ASKS = ("AskUserQuestion", "ExitPlanMode", "request_user_input")  # tools whose answer is typed by a person


def instant(text):
    """Seconds of an ISO date and hour; ValueError when it is none. No zone: the one of this machine."""
    return dt.datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()


def kind(m):
    """What an event of a transcript is: `ask` (a tool that asks a person), `tool` (a tool call starts), `said` (the agent speaks), `human` (a person
    typed), `work` (a tool answers) or `other`. Reads types only, in the two formats of agent transcripts."""
    payload = m.get("payload") if isinstance(m.get("payload"), dict) else None
    if payload is not None:
        what, role = str(payload.get("type", "")), payload.get("role")
        if what.endswith("_call"):
            return "ask" if payload.get("name") in ASKS else "tool"
        if what.endswith("_output"):
            return "work"
        return {"assistant": "said", "user": "human"}.get(role, "other") if what == "message" else "other"
    message = m.get("message") if isinstance(m.get("message"), dict) else {}
    content = message.get("content")
    parts = {str(c.get("type")) for c in content if isinstance(c, dict)} if isinstance(content, list) else set()
    if "tool_use" in parts:
        return "ask" if any(isinstance(c, dict) and c.get("name") in ASKS for c in content) else "tool"
    if m.get("type") == "assistant":
        return "said"
    if m.get("type") != "user":
        return "other"
    if "tool_result" in parts:
        return "work"
    origin = m.get("origin").get("kind") if isinstance(m.get("origin"), dict) else m.get("origin")
    machine = m.get("isMeta") or origin not in (None, "human") or str(content).startswith("<task-notification")
    return "other" if machine else "human"


def events(path):
    """[(second, kind)] of a transcript, in order."""
    if not os.path.isfile(path):
        die(f"transcript not found: {path}")
    found = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                m = json.loads(line)
                if isinstance(m, dict) and m.get("timestamp"):
                    found.append((instant(m["timestamp"]), kind(m)))
            except ValueError:
                continue
    return sorted(found, key=lambda e: e[0])


def waits(ev):
    """Index of each event whose gap to the next one waits for a person: from the last words of the agent to the
    typed message, or from a question asked by a tool to its answer."""
    found = set()
    for j, (_, what) in enumerate(ev):
        if what == "ask":
            end = next((k for k in range(j + 1, len(ev)) if ev[k][1] in ("work", "human", "said")), j)
            found.update(range(j, end))
        if what != "human":
            continue
        i = j - 1
        while i >= 0 and ev[i][1] == "other":
            i -= 1
        if i >= 0 and ev[i][1] == "said":
            found.update(range(i, j))
    return found


def with_subagents(paths):
    """The transcripts, plus those of the subagents each session keeps beside it, each once."""
    found = {}
    for p in paths:
        root = p[:-len(".jsonl")] if p.endswith(".jsonl") else p
        for f in (p, *sorted(glob.glob(os.path.join(glob.escape(root), "subagents", "**", "*.jsonl"), recursive=True))):
            found.setdefault(os.path.realpath(f), f)
    return list(found.values())


def union(spans):
    """Seconds covered by at least one of the (start, end) spans."""
    total, end = 0.0, float("-inf")
    for a, b in sorted(spans):
        total += max(0.0, b - max(a, end))
        end = max(end, b)
    return total


def transcript_hours(paths, idle_min, tool_cap_min, since=float("-inf"), until=float("inf")):
    """(active, agent) hours: the union and the sum of the intervals of work of every agent."""
    total, active = 0.0, []
    for p in with_subagents(paths):
        ev = events(p)
        waiting = waits(ev)
        for i, ((a, what), (b, _)) in enumerate(zip(ev, ev[1:])):
            gap = b - a
            if gap < idle_min * 60 or (what == "tool" and gap < tool_cap_min * 60):
                a, b = max(a, since), min(b, until)
                if b > a:
                    total += b - a
                    if i not in waiting:
                        active.append((a, b))
    return union(active) / 3600, total / 3600


def check(a):
    """0 when the history holds a measured row of the delivery (its id, or `<id>#<PR>`), else 1 and what to run."""
    rows = []
    if os.path.isfile(a.history):
        with open(a.history, newline="", encoding="utf-8") as f:
            try:
                rows = list(csv.DictReader(f))
            except (UnicodeDecodeError, csv.Error) as e:
                die(f"{a.history} is not a UTF-8 CSV: {e}")
    for x in rows:
        rid = (x.get("id") or "").strip()
        try:
            measured = 0 < float(x.get("active_h") or 0) < math.inf
        except ValueError:
            measured = False
        if measured and (rid == a.id or rid.startswith(a.id + "#")):
            print(f"{rid}: active {x['active_h']} h in the history")
            return 0
    print(f"{a.id}: no measured active_h in {a.history}, so the next estimate learns nothing from it; run: "
          f"{shlex.quote(os.path.abspath(__file__))} --history {shlex.quote(a.history)} --id {shlex.quote(a.id)} "
          "--class <class> --risk <R> --transcripts <transcript of the session> --clock-h <h> --human-wait-h <h> "
          "--review-wait-h <h> [--replace]")
    return 1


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
    p.add_argument("--ci-wait-h", type=float)
    p.add_argument("--since")
    p.add_argument("--until")
    p.add_argument("--check", action="store_true")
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
    for need in ("history", "id") if a.check else ("history", "id", "cls", "risk"):
        if not getattr(a, need):
            die(f"missing --{need.replace('cls', 'class')}")
    a.history = os.path.expanduser(a.history)
    if a.check:
        return check(a)
    if a.cls not in CLASSES:
        die(f"unknown class {a.cls!r} (classes: {', '.join(CLASSES)})")
    if a.risk not in ("R0", "R1", "R2", "R3"):
        die("risk must be R0, R1, R2 or R3")
    if (a.agent_h is None) == (not a.transcripts):
        die("give exactly one of --agent-h or --transcripts")
    if (a.since or a.until) and not a.transcripts:
        die("--since and --until cut the --transcripts")
    try:
        cut = [instant(x) if x else y for x, y in ((a.since, float("-inf")), (a.until, float("inf")))]
    except ValueError:
        die("--since and --until need an ISO date and hour (2026-03-06T16:00)")
    active, agent = (None, a.agent_h) if a.agent_h is not None else transcript_hours(
        a.transcripts, a.idle_min, a.tool_cap_min, *cut)
    if agent <= 0:
        die("agent hours must be above 0")
    for name in ("clock_h", "human_wait_h", "review_wait_h", "ci_wait_h", "estimate_h", "p50", "p80", "p90"):
        v = getattr(a, name)
        if v is not None and v < 0:
            die(f"--{name.replace('_', '-')} must not be negative")
    closed = a.closed or dt.date.today().isoformat()
    try:
        dt.date.fromisoformat(closed)
    except ValueError:
        die(f"--closed is not an ISO date: {closed}")
    row = {"id": a.id, "closed": closed, "class": a.cls, "risk": a.risk, "estimate_h": fmt(a.estimate_h),
           "active_h": fmt(round(active, 2) or None) if active else "", "agent_h": fmt(round(agent, 2)), "clock_h": fmt(a.clock_h), "human_wait_h": fmt(a.human_wait_h),
           "review_wait_h": fmt(a.review_wait_h), "ci_wait_h": fmt(a.ci_wait_h), "files": fmt(a.files), "lines": fmt(a.lines),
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
    parts = [f"recorded {a.id}: " + (f"active {active:.2f} h (an agent at work), " if active else "")
             + f"agent {agent:.2f} h (their sum)" + (f", clock {a.clock_h:.2f} h (waits included)" if a.clock_h else "")]
    if not active:
        parts.append("no active_h without --transcripts, so quote.py does not use this row")
    if a.p80 is not None:
        name, real = ("active", active) if active else ("agent", agent)
        parts.append(f"{name} inside P80" if real <= a.p80 else f"{name} OUTSIDE P80 ({a.p80:g} h)")
    if a.estimate_h:
        parts.append(f"real/estimate {agent / a.estimate_h:.2f}")
    print("; ".join(parts) + f"; history has {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
