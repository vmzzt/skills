#!/usr/bin/env python3
"""Group a friction log (JSON Lines) by key and print the repeats, worst first.

Usage: friction_candidates.py LOG [--since YYYY-MM-DD] [--min N] [--json]

Each line: {"date": "YYYY-MM-DD", "key": "short-name", "cost_min": 25, "ref": "url or path"}.
`cost_min` and `ref` are optional. Two lines with the same non-empty `ref` and `key` count once.
Exit 0 with the table (or "no repeat"); exit 2 on a usage error or a bad line (message on stderr).
"""
import argparse
import datetime as dt
import json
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


def fail(msg):
    print(f"friction_candidates: {msg}", file=sys.stderr)
    sys.exit(2)


def parse_date(s, where):
    try:
        return dt.date.fromisoformat(s)
    except (TypeError, ValueError):
        fail(f"{where}: date must be YYYY-MM-DD, got {s!r}")


def load(path, since):
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError as e:
        fail(f"cannot read {path}: {e.strerror}")
    except UnicodeDecodeError:
        fail(f"cannot read {path}: not UTF-8")
    seen, rows = set(), []
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            o = json.loads(line)
        except ValueError:
            fail(f"{path}:{n}: not valid JSON")
        if not isinstance(o, dict) or not isinstance(o.get("key"), str) or not o["key"].strip():
            fail(f"{path}:{n}: needs a non-empty string `key`")
        day = parse_date(o.get("date"), f"{path}:{n}")
        cost = o.get("cost_min", 0)
        if isinstance(cost, bool) or not isinstance(cost, (int, float)) or cost < 0 or cost != cost:
            fail(f"{path}:{n}: cost_min must be a number >= 0")
        ref = o.get("ref")
        key = o["key"].strip()
        if isinstance(ref, str) and ref:
            if (key, ref) in seen:
                continue
            seen.add((key, ref))
        if since and day < since:
            continue
        rows.append((key, day, cost, ref if isinstance(ref, str) else ""))
    return rows


def main():
    ap = OnceParser(description=__doc__.splitlines()[0])
    ap.add_argument("log")
    ap.add_argument("--since")
    ap.add_argument("--min", type=int, default=2)
    ap.add_argument("--json", action="store_true")
    try:
        a = ap.parse_args()
    except SystemExit as e:
        sys.exit(2 if e.code else 0)
    if a.min < 1:
        fail("--min must be 1 or more")
    since = parse_date(a.since, "--since") if a.since else None
    groups = {}
    for key, day, cost, ref in load(a.log, since):
        g = groups.setdefault(key, {"key": key, "count": 0, "cost_min": 0, "weeks": set(), "last": day, "refs": []})
        g["count"] += 1
        g["cost_min"] += cost
        g["weeks"].add(day.isocalendar()[:2])
        g["last"] = max(g["last"], day)
        if ref:
            g["refs"].append(ref)
    out = [g for g in groups.values() if g["count"] >= a.min]
    out.sort(key=lambda g: (-g["count"], -g["cost_min"], g["key"]))
    if a.json:
        print(json.dumps([{**g, "weeks": len(g["weeks"]), "last": g["last"].isoformat()} for g in out], indent=2))
    elif not out:
        print(f"no repeat: no key with {a.min} or more occurrences")
    else:
        print("key | count | weeks | cost_min | last")
        for g in out:
            print(f"{g['key']} | {g['count']} | {len(g['weeks'])} | {g['cost_min']:g} | {g['last'].isoformat()}")


if __name__ == "__main__":
    main()
