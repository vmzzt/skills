#!/usr/bin/env python3
"""Check a time log draft against its evidence before anyone posts it.

Input: a Markdown table (or CSV) with the columns start, end, activity, card, evidence. Times are
HH:MM (24 h) of one day. The first row with those names is the header; other columns are ignored.

  | start | end   | activity                                     | card    | evidence             |
  |-------|-------|----------------------------------------------|---------|----------------------|
  | 09:00 | 10:30 | Fix of the expired-token check in repo api   | TRK-12  | commit 3f2a1c0 10:24 |

Checks (each row is one delivered activity the client can audit):
  missing-card   no card id (error; --allow-no-card turns it into a warning)
  no-evidence    no evidence (commit, PR, log, file with a time) (error)
  evidence-time  the evidence has no HH:MM time, or none inside the row: no duration beyond its evidence (error)
  evidence-missing  the evidence names a file (a path or a name with an extension) that does not
                 exist under --root (default: the folder of the log, or the current folder for stdin),
                 or a commit that no --repo has (error). A commit is read in any form: after "commit",
                 inside any punctuation, in a .../commit/<sha> URL, or alone when it mixes letters
                 and digits; an id that is not a commit is named ("build 3f2a1c0")
  evidence-time  also: a named file whose last change or a commit whose committer time (with --repo)
                 falls outside the row or on another day than --day (without --day neither can be
                 read: error); the typed time is never the proof (error); a commit without --repo is
                 a warning (evidence-unverified)
What it proves: one event inside each row (the work existed by then). The start of a row, and so its
duration, stays the author's word; the report says so ("proves:").
  bad-time       time is not HH:MM, or end is not after start (error)
  overlap        two rows share minutes (error)
  internal       the activity names internal work: our own planning, own tooling, environment
                 trouble, waiting, an audit of our own work (error; list extended by --forbid FILE)
  thin           activity under 4 words: it does not say what was delivered and where (warning)
  gap            minutes between rows at or above --gap-min (default 15): never filled, the owner
                 decides (warning, printed as "ASK OWNER")

With no error, prints each row in --format (fields {start} {end} {activity} {card} {duration}),
then the total. Never rounds a duration up.

Usage: time_log.py <file|-> [--format "{activity} ({card}) {duration}"] [--gap-min 15]
                   [--allow-no-card] [--forbid FILE] [--root DIR] [--day YYYY-MM-DD] [--repo DIR]... [--json]
Exit: 0 no error; 1 errors; 2 usage error (missing file, no table with the five columns).
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import subprocess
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

COLUMNS = ("start", "end", "activity", "card", "evidence")
INTERNAL = [
    # English
    "internal planning", "own planning", "plan for tomorrow", "plan of tomorrow", "our tool", "own tool",
    "own tooling", "environment setup", "local environment", "disk cleanup",
    "cleanup of the machine", "self audit", "audit of own work", "token limit",
    # Portuguese
    "planejamento interno", "plano de amanhã", "plano do dia seguinte", "nossa ferramenta",
    "ferramenta interna", "ambiente local", "configuração do ambiente",
    "limpeza do disco", "auditoria do próprio trabalho", "levantamento interno",
]
# waiting is internal only when it is what the row did (it opens the row or a clause of it): "waiting room",
# "tempo de espera da fila" and "pedidos aguardando pagamento" are things the client received
WAITING = (r"(?:^|[,;:.+/]\s*|\b(?:and|then|e|depois)\s+)"
           r"(waiting (?:for|on)|idle time|aguardando|(?:em|à) espera|(?:tempo de )?espera(?= (?:(?:pel[ao]s?|por)\b|d[aeo]s? (?:deploy|build|ci|pipeline|pr|review|revis|aprova|merge|time|cliente|ambiente))))(?!\w)")
# a SHA in any punctuation; not a piece of a word, of a file name (app-3f2a1c0.js) or of a UUID
COMMIT = re.compile(r"(?<![0-9a-z/\-])(?<!\w\.)([0-9a-f]{7,40})(?![0-9a-z/\-])(?!\.\w)", re.I)
COMMIT_URL = re.compile(r"\S*\bcommits?/([0-9a-f]{7,40})\b\S*", re.I)
COMMIT_WORD = re.compile(r"commits?|sha", re.I)
OTHER_ID = re.compile(r"build|image|imagem|digest|trace|span|run|job|line|linha|deploy|request|id", re.I)


def commits_of(evidence):
    """Every commit an evidence names: the id after "commit", or alone when it mixes letters and digits."""
    text = re.sub(r"\S*://\S*", " ", COMMIT_URL.sub(r" commit \1 ", evidence))
    out = []
    for m in COMMIT.finditer(text):
        word = (re.findall(r"[^\W_]+", text[:m.start()]) or [""])[-1]
        mixed = re.search(r"[a-f]", m[1], re.I) and re.search(r"\d", m[1])
        if COMMIT_WORD.fullmatch(word) or (mixed and not OTHER_ID.fullmatch(word)):
            out.append(m[1])
    return out


TIME = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
EVIDENCE_TIME = re.compile(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])")
FILE_LIKE = re.compile(r"^[\w.\-/]*[\w\-]\.[A-Za-z][A-Za-z0-9]{0,5}$|^[\w.\-]+/[\w.\-/]+$")


def fail(msg):
    print(f"time_log: {msg}", file=sys.stderr)
    sys.exit(2)


def minutes(s):
    m = TIME.match(s.strip())
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def hm(n):
    return f"{n // 60}h{n % 60:02d}" if n % 60 else f"{n // 60}h"


def parse(text):
    rows = []
    if "|" in text:
        lines = [l.strip() for l in text.splitlines() if l.strip().startswith("|")]
        table = [[c.strip() for c in l.strip("|").split("|")] for l in lines]
        table = [r for r in table if not all(re.fullmatch(r":?-{2,}:?", c or "--") for c in r)]
    else:
        table = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text)) if r]
    for i, r in enumerate(table):
        low = [c.lower() for c in r]
        if all(c in low for c in COLUMNS):
            idx = {c: low.index(c) for c in COLUMNS}
            for r2 in table[i + 1:]:
                if len(r2) < len(r):
                    r2 = r2 + [""] * (len(r) - len(r2))
                rows.append({c: r2[idx[c]] for c in COLUMNS})
            return rows
    fail("no table with the columns start, end, activity, card, evidence")


def file_time(path, day):
    """(on the day, minute of the day, text) of the last change of a file; None without --day."""
    if not day:
        return None
    t = dt.datetime.fromtimestamp(os.path.getmtime(path))
    return t.date().isoformat() == day, t.hour * 60 + t.minute, t.strftime("%Y-%m-%d %H:%M")


def commit_time(repo, sha, day):
    """(on the day, minute of the day, text) of the committer time of a commit, local clock; None if absent."""
    r = subprocess.run(["git", "-C", repo, "show", "-s", "--date=format-local:%Y-%m-%d %H:%M", "--format=%cd",
                        sha + "^{commit}"], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        return None
    text = r.stdout.strip()
    date, hm_ = text.split()
    h, m = hm_.split(":")
    return (not day or date == day), int(h) * 60 + int(m), text


def main(argv=None):
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help="Markdown table or CSV; '-' reads stdin")
    ap.add_argument("--format", default="{activity} ({card}) {duration}")
    ap.add_argument("--gap-min", type=int, default=15)
    ap.add_argument("--allow-no-card", action="store_true")
    ap.add_argument("--forbid", help="file with one extra forbidden word or phrase per line")
    ap.add_argument("--root", help="folder where evidence files are looked up")
    ap.add_argument("--day", help="YYYY-MM-DD of the log: file and commit times are checked against it")
    ap.add_argument("--repo", action="append", default=[],
                    help="repository where the commits of the evidence are read; repeat it for a day over several")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.day:
        try:
            dt.date.fromisoformat(a.day)
        except ValueError:
            fail(f"--day {a.day} is not YYYY-MM-DD")
    root = a.root or (os.path.dirname(os.path.abspath(a.file)) if a.file != "-" else os.getcwd())
    if not os.path.isdir(root):
        fail(f"--root {root} is not a folder")
    if a.gap_min < 1:
        fail("--gap-min must be 1 or more")
    try:
        text = sys.stdin.read() if a.file == "-" else open(a.file, encoding="utf-8").read()
    except OSError as e:
        fail(f"cannot read {a.file}: {e.strerror}")
    except UnicodeDecodeError:
        fail(f"{a.file} is not UTF-8 text")
    words = list(INTERNAL)
    if a.forbid:
        try:
            words += [w.strip() for w in open(a.forbid, encoding="utf-8") if w.strip() and not w.startswith("#")]
        except OSError as e:
            fail(f"cannot read {a.forbid}: {e.strerror}")
        except UnicodeDecodeError:
            fail(f"{a.forbid} is not UTF-8 text")
    try:
        blank = a.format.format(start="", end="", activity="", card="", duration="")
    except (KeyError, IndexError, ValueError, AttributeError, TypeError) as e:
        fail(f"bad --format: {e}")
    if blank == a.format:
        fail("bad --format: it has no field; use {start} {end} {activity} {card} {duration}")
    forbid = re.compile(r"(?<![\w])(" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + r")(?![\w])", re.I)
    waiting = re.compile(WAITING, re.I)
    rows = parse(text)
    if not rows:
        fail("the table has no rows")
    findings = []

    def add(n, sev, rule, msg):
        findings.append({"row": n, "severity": sev, "rule": rule, "message": msg})
    spans = []
    for n, r in enumerate(rows, 1):
        s, e = minutes(r["start"]), minutes(r["end"])
        if s is None or e is None or e <= s:
            add(n, "error", "bad-time", f"'{r['start']}' to '{r['end']}': use HH:MM and end after start")
        else:
            spans.append((s, e, n))
            r["minutes"] = e - s
        if not r["card"]:
            add(n, "warn" if a.allow_no_card else "error", "missing-card", "no card id; the client cannot trace this time")
        if not r["evidence"]:
            add(n, "error", "no-evidence", "no evidence; name the commit, PR, log or file with its time")
        else:
            times = [int(h) * 60 + int(m) for h, m in EVIDENCE_TIME.findall(r["evidence"])]
            if s is not None and e is not None and e > s and not any(s <= t <= e for t in times):
                add(n, "error", "evidence-time", "the evidence has no time inside the row; name the time of the "
                                                 "commit, PR event, log line or file, and end the row there")
            toks = [t.rstrip(".:!?") for t in re.sub(r"[`,;()\[\]\"'<>*]", " ", r["evidence"]).split()]
            for tok in toks:
                if "://" not in tok and FILE_LIKE.match(tok) and not COMMIT_URL.fullmatch(tok):
                    path = os.path.join(root, tok)
                    if not os.path.exists(path):
                        add(n, "error", "evidence-missing", f"{tok} does not exist under {root}; attach it or name another evidence")
                    elif s is not None and e is not None:
                        when = file_time(path, a.day)
                        if when is None:
                            add(n, "error", "evidence-time", f"{tok}: pass --day YYYY-MM-DD so its file time is checked")
                        elif not when[0] or not s <= when[1] <= e:
                            add(n, "error", "evidence-time", f"{tok} was last changed at {when[2]}, outside the row")
            for tok in commits_of(r["evidence"]):
                if s is not None and e is not None:
                    if not a.repo:
                        add(n, "warn", "evidence-unverified", f"commit {tok}: pass --repo to check its time")
                        continue
                    if not a.day:
                        add(n, "error", "evidence-time", f"commit {tok}: pass --day YYYY-MM-DD so its date is checked")
                        continue
                    when = next((w for w in (commit_time(d, tok, a.day) for d in a.repo) if w), None)
                    if when is None:
                        add(n, "error", "evidence-missing", f"commit {tok} is not in {', '.join(a.repo)}; "
                                                            "an id that is not a commit is named (\"build <id>\")")
                    elif not when[0] or not s <= when[1] <= e:
                        add(n, "error", "evidence-time", f"commit {tok} is from {when[2]}, outside the row")
        m = forbid.search(r["activity"]) or waiting.search(r["activity"])
        if m:
            add(n, "error", "internal", f"'{m.group(1)}' is internal work; describe what the client received, or drop the row")
        if len(r["activity"].split()) < 4:
            add(n, "warn", "thin", "say what was delivered and where (change, repository, card)")
    spans.sort()
    for (s1, e1, n1), (s2, e2, n2) in zip(spans, spans[1:]):
        if s2 < e1:
            add(n2, "error", "overlap", f"overlaps row {n1} by {e1 - s2} min")
        elif s2 - e1 >= a.gap_min:
            add(n2, "warn", "gap", f"ASK OWNER: {rows[n1 - 1]['end']} to {rows[n2 - 1]['start']} has no row; never fill it")
    total = sum(r.get("minutes", 0) for r in rows)
    errors = sum(1 for f in findings if f["severity"] == "error")
    lines = []
    if not errors:
        for r in rows:
            lines.append(a.format.format(start=r["start"], end=r["end"], activity=r["activity"], card=r["card"],
                                         duration=hm(r["minutes"])))
    proves = ("each row has one piece of evidence inside it: the work existed by that time; the start of a "
              "row is the author's word, never proven by this check")
    if any(f["rule"] == "evidence-unverified" for f in findings):
        proves = ("nothing for the commits marked evidence-unverified: they were not read, only typed; pass --repo and "
                  "--day. For the other rows, " + proves)
    if a.json:
        print(json.dumps({"rows": len(rows), "total_minutes": total, "errors": errors, "findings": findings,
                          "lines": lines, "proves": proves}, ensure_ascii=False, indent=2))
    else:
        for f in sorted(findings, key=lambda x: x["row"]):
            print(f"row {f['row']}: {f['severity']} {f['rule']}: {f['message']}")
        for line in lines:
            print(line)
        print(f"time_log: {len(rows)} rows, total {hm(total)}, {errors} errors, {len(findings) - errors} warnings")
        print(f"proves: {proves}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
