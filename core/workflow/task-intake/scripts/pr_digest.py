#!/usr/bin/env python3
"""Digest of recent PRs of an area: how long they waited, how many review rounds, what reviewers asked,
which files conflict. Input is the JSON of `gh pr list`, so the script never touches the network.

Usage:
  gh pr list --state all --limit 100 \\
     --json number,title,state,createdAt,mergedAt,mergeable,files,comments,reviews > prs.json
  pr_digest.py prs.json [--paths DIR_OR_FILE ...] [--now YYYY-MM-DD]

--paths keeps only PRs that touched a file under one of the paths (prefix match); without it, every PR.
--now fixes "today" for open PRs (tests); default is the current UTC date.
Prints a table per PR, the files most changed across them, and the first line of every review comment
on those PRs (author names are never printed). Exit 0 with a digest, 1 when no PR matches, 2 usage.
"""
import argparse
import collections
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


def day(s):
    return dt.datetime.strptime(s[:10], "%Y-%m-%d").date() if s else None


def first_line(text, width=140):
    for line in (text or "").splitlines():
        line = line.strip()
        if line:
            return line[:width] + ("..." if len(line) > width else "")
    return ""


def shape_error(pr):
    """Why this item is not a PR object of `gh pr list --json ...`, or "" when it is."""
    if not isinstance(pr, dict):
        return "not an object"
    for key in ("title", "state", "mergeable", "createdAt", "mergedAt"):
        if not isinstance(pr.get(key), (str, type(None))):
            return f"{key} is not text"
    for key in ("createdAt", "mergedAt"):
        try:
            day(pr.get(key))
        except ValueError:
            return f"{key} is not a date"
    for key, text in (("files", "path"), ("comments", "body"), ("reviews", "body")):
        items = pr.get(key) or []
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            return f"{key} is not a list of objects"
        empty = (type(None),) if text == "body" else ()
        if not all(isinstance(i.get(text, ""), (str, *empty)) for i in items):
            return f"{key}.{text} is not text"
    return ""


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("prs_json")
    p.add_argument("--paths", action="append", default=[])
    p.add_argument("--now")
    a = p.parse_args(argv)
    try:
        data = json.load(open(a.prs_json, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"pr_digest: cannot read {a.prs_json}: {getattr(e, 'strerror', None) or e}", file=sys.stderr)
        return 2
    if not isinstance(data, list):
        print("pr_digest: expected the JSON list printed by `gh pr list --json ...`", file=sys.stderr)
        return 2
    for n, pr in enumerate(data, 1):
        why = shape_error(pr)
        if why:
            print(f"pr_digest: item {n} is not a PR of `gh pr list --json ...`: {why}", file=sys.stderr)
            return 2
    try:
        today = day(a.now) if a.now else dt.datetime.now(dt.timezone.utc).date()
    except ValueError:
        print("pr_digest: --now needs YYYY-MM-DD", file=sys.stderr)
        return 2
    prefixes = [x.rstrip("/") for x in a.paths]

    def in_area(path):
        return not prefixes or any(path == x or path.startswith(x + "/") for x in prefixes)

    rows, hot, asks = [], collections.Counter(), []
    for pr in data:
        files = [f.get("path", "") for f in pr.get("files") or []]
        area = [f for f in files if in_area(f)]
        if prefixes and not area:
            continue
        hot.update(area)
        reviews = pr.get("reviews") or []
        comments = pr.get("comments") or []
        rounds = sum(1 for r in reviews if r.get("state") in ("CHANGES_REQUESTED", "COMMENTED", "APPROVED"))
        changes = sum(1 for r in reviews if r.get("state") == "CHANGES_REQUESTED")
        end = day(pr.get("mergedAt")) or today
        start = day(pr.get("createdAt"))
        days = (end - start).days if start else -1
        rows.append((pr.get("number"), pr.get("state", "?"), days, len(area), rounds, changes,
                     pr.get("mergeable", "?"), (pr.get("title") or "")[:60]))
        for item in reviews + comments:
            line = first_line(item.get("body"))
            if line:
                asks.append((pr.get("number"), line))
    if not rows:
        print("no PR touched the given paths")
        return 1
    print("| PR | state | days open | files in area | review rounds | changes requested | mergeable | title |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rows:
        print("| #%s | %s | %s | %s | %s | %s | %s | %s |" % r)
    conflicting = [r for r in rows if r[6] == "CONFLICTING"]
    waited = sorted(r[2] for r in rows if r[2] >= 0)
    median = waited[len(waited) // 2] if waited else -1
    print(f"\nprs={len(rows)} conflicting={len(conflicting)} median_days_open={median} "
          f"with_changes_requested={sum(1 for r in rows if r[5])}")
    print("\nFiles most changed in the area:")
    for path, n in hot.most_common(10):
        print(f"  {n:3d}  {path}")
    print("\nWhat reviewers wrote (first line of each review or comment):")
    for num, line in asks:
        print(f"  #{num}: {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
