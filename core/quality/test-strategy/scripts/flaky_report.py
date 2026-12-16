#!/usr/bin/env python3
"""Find flaky tests across reruns of one suite and check the quarantine file (deterministic, offline).

Subcommands:
  analyze --runs RUNS.json [--min-runs 5] [--propose --owner ID --tracker ITEM --today YYYY-MM-DD --days 14] [--json]
      RUNS.json: {"commit": "<sha>", "runs": [{"id": "<run id the executor gave>", "commit": "<sha>",
      "report": "run-1.xml"}, ...]}, report paths relative to RUNS.json. Reads the JUnit XML reports of
      N reruns of that commit: a run id or a report listed twice, or a run of another commit, is
      refused (one run is not two); identical bytes of two runs count as two. Test id = classname::name
      (file::name when classname is empty). Per test: runs, passed, failed (failure or error), skipped.
      flaky          passed at least once and failed at least once
      always-failing failed in every run where it ran: a defect, not a quarantine case
      inconclusive   ran (not skipped) in fewer than --min-runs reports: no evidence, never stable
      Exit 1 when a flaky, always-failing or inconclusive test exists, 0 when every test is stable.
      --propose prints quarantine entries for the flaky tests (JSON, stdout), expiry = today + days.
  check QUARANTINE.json --today YYYY-MM-DD (--previous OLD.json | --first) [--max-days 14] [--reports REPORT.xml ...] [--json]
      Each entry needs test, owner, tracker, cause, added, expires (YYYY-MM-DD). Findings:
      invalid (missing or empty field, bad date, added after today), too-long (expires more than
      --max-days after added, or before it), expired (today after expires), duplicate (same test
      twice), renewed (--previous, the file of the target branch: the same test with another added or
      expires date; an expiry is never moved). --previous is required (an entry of it without test,
      added and expires, with a date that is not YYYY-MM-DD, or a test listed twice is exit 2);
      --first only in the change that adds the quarantine file.
      With --reports: entries whose test passed in every report are listed as release candidates.
      Exit 1 on any finding, 0 otherwise.

A report with a DOCTYPE is refused: entities are never resolved. Exit 2: usage error (missing file,
not XML, not JSON, bad date, fewer reports than --min-runs).

Usage: flaky_report.py analyze --runs runs.json [--min-runs N] [--propose ...] [--json]
       flaky_report.py check quarantine.json --today YYYY-MM-DD (--previous OLD.json | --first) [--max-days N] [--reports run-*.xml]
"""
import argparse
import datetime as dt
import os
import json
import re
import sys
import xml.etree.ElementTree as ET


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

FIELDS = ("test", "owner", "tracker", "cause", "added", "expires")


def die(msg):
    print(f"flaky_report.py: {msg}", file=sys.stderr)
    sys.exit(2)


def parse_date(text, what):
    try:
        return dt.date.fromisoformat(text)
    except (TypeError, ValueError):
        die(f"{what}: expected a date YYYY-MM-DD, got {text!r}")


def read_report(path):
    """Return {test_id: 'pass'|'fail'|'skip'} for one JUnit XML file."""
    try:
        raw = open(path, "rb").read()
    except OSError as e:
        die(f"cannot read {path}: {e.strerror}")
    if b"<!DOCTYPE" in raw[:4096].upper() or b"<!ENTITY" in raw.upper():
        die(f"{path}: DOCTYPE or ENTITY found; refused (entities are never resolved)")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        die(f"{path} is not XML: {e}")
    out = {}
    cases = root.iter("testcase")
    for tc in cases:
        name = tc.get("name") or ""
        cls = tc.get("classname") or tc.get("file") or ""
        tid = f"{cls}::{name}" if cls else name
        if not tid:
            continue
        tags = {child.tag for child in tc}
        if "failure" in tags or "error" in tags:
            status = "fail"
        elif "skipped" in tags:
            status = "skip"
        else:
            status = "pass"
        prev = out.get(tid)
        out[tid] = "fail" if "fail" in (prev, status) else status
    return out


def read_runs(path):
    """Report paths of runs.json: one entry per rerun, each with the id its executor gave it and the
    commit it ran. A run id or a report listed twice is one run counted twice; a run of another commit
    is not a rerun of this one. Identical bytes of two runs are allowed (a JUnit without a clock)."""
    try:
        data = json.load(open(path, encoding="utf-8"))
    except OSError as e:
        die(f"cannot read {path}: {e.strerror}")
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        die(f"{path} is not JSON: {e}")
    commit = data.get("commit") if isinstance(data, dict) else None
    entries = data.get("runs") if isinstance(data, dict) else None
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{7,40}", commit) or not isinstance(entries, list):
        die(f"{path}: expected {{\"commit\": \"<sha>\", \"runs\": [{{\"id\", \"commit\", \"report\"}}, ...]}}")
    base, ids, reports, out = os.path.dirname(os.path.abspath(path)), {}, {}, []
    for i, e in enumerate(entries):
        if not isinstance(e, dict) or not all(isinstance(e.get(k), str) and e[k].strip() for k in ("id", "commit", "report")):
            die(f"{path}: runs[{i}] needs non-empty id, commit and report")
        if e["commit"] != commit:
            die(f"{path}: runs[{i}] ran commit {e['commit']}, not {commit}; reruns are of one commit")
        if e["id"] in ids:
            die(f"{path}: runs[{i}] repeats the run id {e['id']} of runs[{ids[e['id']]}]; one run counted twice")
        report = os.path.realpath(os.path.join(base, e["report"]))
        if report in reports:
            die(f"{path}: runs[{i}] is the same report as runs[{reports[report]}]; each rerun writes its own report")
        ids[e["id"]], reports[report] = i, i
        out.append(report)
    return out


def analyze(a):
    a.reports = read_runs(a.runs)
    if len(a.reports) < a.min_runs:
        die(f"{len(a.reports)} report(s) given; at least --min-runs {a.min_runs} reruns of the same commit are needed")
    stats = {}
    for path in a.reports:
        for tid, st in read_report(path).items():
            s = stats.setdefault(tid, {"runs": 0, "passed": 0, "failed": 0, "skipped": 0})
            if st == "skip":
                s["skipped"] += 1
                continue
            s["runs"] += 1
            s["passed" if st == "pass" else "failed"] += 1
    if not stats:
        die("no testcase element in the reports")
    rows = []
    for tid, s in sorted(stats.items()):
        if s["passed"] and s["failed"]:
            kind = "flaky"
        elif s["failed"]:
            kind = "always-failing"
        elif s["runs"] < a.min_runs:
            kind = "inconclusive"  # skipped or absent in too many reports: no evidence, never stable
        else:
            continue
        rows.append(dict(test=tid, kind=kind, fail_rate=round(s["failed"] / s["runs"], 3) if s["runs"] else 0.0, **s))
    order = {"flaky": 0, "always-failing": 1, "inconclusive": 2}
    rows.sort(key=lambda r: (order[r["kind"]], -r["fail_rate"], r["test"]))
    if a.propose:
        if not (a.owner and a.tracker and a.today):
            die("--propose needs --owner, --tracker and --today")
        today = parse_date(a.today, "--today")
        entries = [{"test": r["test"], "owner": a.owner, "tracker": a.tracker,
                    "cause": "unknown: hypothesis to write before merge", "added": today.isoformat(),
                    "expires": (today + dt.timedelta(days=a.days)).isoformat()}
                   for r in rows if r["kind"] == "flaky"]
        print(json.dumps({"entries": entries}, indent=2))
    elif a.json:
        print(json.dumps({"reports": len(a.reports), "tests": len(stats), "findings": rows}, indent=2))
    else:
        print(f"{len(a.reports)} reports, {len(stats)} tests, {sum(r['kind'] == 'flaky' for r in rows)} flaky, "
              f"{sum(r['kind'] == 'always-failing' for r in rows)} always-failing, "
              f"{sum(r['kind'] == 'inconclusive' for r in rows)} inconclusive")
        for r in rows:
            if r["kind"] == "inconclusive":
                print(f"{r['kind']:<15} ran in {r['runs']} of {len(a.reports)} reports (minimum {a.min_runs})  {r['test']}")
            else:
                print(f"{r['kind']:<15} {r['failed']}/{r['runs']} failed ({r['fail_rate']:.0%})  {r['test']}")
    return 1 if rows else 0


def read_entries(path):
    try:
        data = json.load(open(path, encoding="utf-8"))
    except OSError as e:
        die(f"cannot read {path}: {e.strerror}")
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        die(f"{path} is not JSON: {e}")
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        die(f"{path}: expected an object with a list 'entries'")
    return entries


def check(a):
    today = parse_date(a.today, "--today")
    entries = read_entries(a.quarantine)
    previous = {}
    if bool(a.previous) == a.first:
        die("check needs --previous <quarantine file of the target branch>, or --first in the change that adds it")
    if a.previous:
        for i, e in enumerate(read_entries(a.previous)):
            if not isinstance(e, dict) or not all(isinstance(e.get(k), str) and e[k].strip()
                                                  for k in ("test", "added", "expires")):
                die(f"{a.previous}: entries[{i}] has no test, added and expires; a renewal cannot be judged")
            try:
                dt.date.fromisoformat(e["added"]), dt.date.fromisoformat(e["expires"])
            except ValueError:
                die(f"{a.previous}: entries[{i}] added or expires is not YYYY-MM-DD; a renewal cannot be judged")
            if e["test"] in previous:
                die(f"{a.previous}: {e['test']} is listed twice with its own dates; which one the target holds "
                    "is unknown: fix the target file first")
            previous[e["test"]] = (e.get("added"), e.get("expires"))
    findings, seen = [], set()
    for i, e in enumerate(entries):
        where = f"entries[{i}]"
        if not isinstance(e, dict):
            findings.append((where, "invalid", "entry is not an object"))
            continue
        test = e.get("test") if isinstance(e.get("test"), str) else ""
        label = test or where
        missing = [k for k in FIELDS if not isinstance(e.get(k), str) or not e.get(k).strip()]
        if missing:
            findings.append((label, "invalid", "missing or empty: " + ", ".join(missing)))
        if test in seen and test:
            findings.append((label, "duplicate", "same test listed twice"))
        seen.add(test)
        try:
            added = dt.date.fromisoformat(e.get("added", ""))
            expires = dt.date.fromisoformat(e.get("expires", ""))
        except (TypeError, ValueError):
            if "added" not in missing and "expires" not in missing:
                findings.append((label, "invalid", "added or expires is not YYYY-MM-DD"))
            continue
        if added > today:
            findings.append((label, "invalid", f"added {added.isoformat()} is in the future (today {today.isoformat()})"))
        if test in previous and previous[test] != (e.get("added"), e.get("expires")):
            findings.append((label, "renewed", f"was added {previous[test][0]}, expires {previous[test][1]}; "
                                               "an expiry is never moved: fix the cause or delete with the owner OK"))
        span = (expires - added).days
        if span < 0 or span > a.max_days:
            findings.append((label, "too-long", f"expires {span} days after added (maximum {a.max_days})"))
        if today > expires:
            findings.append((label, "expired", f"expired on {expires.isoformat()}; fix now or delete with the owner OK"))
    candidates = []
    if a.reports:
        status = {}
        for path in a.reports:
            for tid, st in read_report(path).items():
                status.setdefault(tid, []).append(st)
        for test in sorted(seen):
            runs = [s for s in status.get(test, []) if s != "skip"]
            if runs and len(runs) == len(a.reports) and all(s == "pass" for s in runs):
                candidates.append(test)
    if a.json:
        print(json.dumps({"entries": len(entries), "findings": [dict(zip(("test", "kind", "detail"), f)) for f in findings],
                          "release_candidates": candidates}, indent=2))
    else:
        print(f"quarantine: {len(entries)} entries, {len(findings)} findings, today {today.isoformat()}")
        for f in findings:
            print(f"{f[1]:<10} {f[0]}: {f[2]}")
        for c in candidates:
            print(f"release-candidate {c}: passed in every report (leave quarantine only with the cause fixed)")
    return 1 if findings else 0


def main(argv=None):
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                 usage="flaky_report.py {analyze,check} ... (see --help)")
    sub = ap.add_subparsers(dest="cmd")
    an = sub.add_parser("analyze", usage="flaky_report.py analyze --runs RUNS.json [--min-runs N] [--propose] [--json]")
    an.add_argument("--runs", required=True)
    an.add_argument("--min-runs", type=int, default=5)
    an.add_argument("--propose", action="store_true")
    an.add_argument("--owner")
    an.add_argument("--tracker")
    an.add_argument("--today")
    an.add_argument("--days", type=int, default=14)
    an.add_argument("--json", action="store_true")
    ck = sub.add_parser("check", usage="flaky_report.py check QUARANTINE.json --today YYYY-MM-DD (--previous OLD.json | --first) [--max-days N] [--reports ...]")
    ck.add_argument("quarantine")
    ck.add_argument("--today", required=True)
    ck.add_argument("--max-days", type=int, default=14)
    ck.add_argument("--previous")
    ck.add_argument("--first", action="store_true")
    ck.add_argument("--reports", nargs="*", default=[])
    ck.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "analyze":
        if a.min_runs < 2 or a.days < 1:
            die("--min-runs must be at least 2 and --days at least 1")
        return analyze(a)
    if a.cmd == "check":
        if a.max_days < 1:
            die("--max-days must be at least 1")
        return check(a)
    ap.print_usage(sys.stderr)
    print("flaky_report.py: choose a subcommand: analyze or check", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
