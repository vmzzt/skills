#!/usr/bin/env python3
"""Rebuild the vigilance records and the rounds table of evals/VIGILANCE.md from the answers.

Data: evals/vigilance-answers-2026-12-21.json, one line per answer: fixture, run, the text of the review, the reply of
the judge as it came, and the reading by hand with the line that names the defect. The verdict of the judge goes
through the rule of tools/vigilance-run.py (a quote that is not in the answer does not count), and a finding labeled
Critical or Important in a clean diff is read from the text. No number is typed.

Usage: vigilance-table.py [--check | --write] [--data FILE] [--dir EVALS]
  (none)   print the block of the document
  --check  exit 1 when the block or a record is not what the answers give
  --write  put the block in VIGILANCE.md and write the records
Exit 2 on bad input.
"""
import argparse
import importlib.util
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
START, END = "<!-- answers: start, printed by tools/vigilance-table.py -->", "<!-- answers: end -->"
SETS = (("hard", "small diffs", range(5, 16)), ("waves", "waves and clean diffs", range(20, 100)))
RECORD = "vigilance-2026-12-21-{}.json"
BLOCKING = re.compile(r"^[\s>*#|\-\d.]*\**\[?\**(?:Critical|Important)\**\]?\**[\s:|*]", re.M)


class Bad(Exception):
    pass


def load_runner():
    spec = importlib.util.spec_from_file_location("vigilance_run", os.path.join(HERE, "vigilance-run.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, HERE)
    spec.loader.exec_module(mod)
    return mod


def interval(k, n, miss=0.05):
    """Exact binomial 95 percent interval (Clopper-Pearson), in percent."""
    tail = lambda ks, p: sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in ks)

    def edge(high_when):
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if high_when(mid) else (mid, hi)
        return (lo + hi) / 2
    low = 0.0 if k == 0 else edge(lambda p: tail(range(k, n + 1), p) > miss / 2)
    high = 1.0 if k == n else edge(lambda p: tail(range(k + 1), p) < miss / 2)
    return 100 * low, 100 * high


def fisher(a, b, n):
    """Two-sided exact p of `a` misses against `b` misses on n fixtures each, read as two separate samples."""
    ways = lambda x: math.comb(n, x) * math.comb(n, a + b - x)
    splits = [ways(x) for x in range(max(0, a + b - n), min(n, a + b) + 1)]
    return sum(w for w in splits if w <= ways(a)) / sum(splits)


def pairs(extra):
    """Two-sided exact McNemar p when the two reviewers differ on `extra` fixtures, all to the same side."""
    return min(1.0, 2 / 2 ** extra)


def worse(missed, n):
    """From how many misses another reviewer is worse than one with `missed`, on the same n fixtures."""
    by_count, by_pair = (lambda m: fisher(missed, m, n)), (lambda m: pairs(m - missed))
    limits = [next((m for m in range(missed + 1, n + 1) if p(m) <= 0.05), None) for p in (by_count, by_pair)]
    if None in limits:
        raise Bad(f"{n} fixtures with {missed} missed cannot show that another reviewer is worse")
    low, high = min(limits), max(limits)
    text = (f"- **To call another reviewer worse**, measured the same way on these {n} fixtures (two exact tests, two-sided): up to "
            f"{low - 1} misses the set does not tell the two apart (Fisher p {by_count(low - 1):.4f}, McNemar p {by_pair(low - 1):.4f}). ")
    if low < high:
        text += (f"{f'At {low}' if high == low + 1 else f'From {low} to {high - 1}'} misses Fisher gives p {by_count(low):.4f} and McNemar, "
                 f"which compares fixture by fixture, p {by_pair(low):.4f}. ")
    return text + f"From {high} misses on both say worse (p {by_count(high):.4f} and {by_pair(high):.4f})."


def read(data, document):
    """{fixture: {weight, judge: [bool], hand: [bool], blocking: [int]}} of the fixtures of the document."""
    runner = load_runner()
    fixtures = {f["id"]: f for f in runner.parse_fixtures(document)}
    out = {}
    for a in data["answers"]:
        if a["fixture"] not in fixtures:
            raise Bad(f"{a['fixture']} is not in the document")
        f = fixtures[a["fixture"]]
        row = out.setdefault(a["fixture"], {"weight": f["weight"], "runs": [], "judge": [], "hand": [], "blocking": [], "dropped": []})
        row["runs"].append(a["run"])
        if f["weight"]:
            verdict = runner.judge(f, a["answer"], lambda system, prompt: (a["judge"], None))
            if verdict["error"]:
                raise Bad(f"{a['fixture']} run {a['run']}: {verdict['error']}")
            if a["by_hand"]["quote"] not in a["answer"]:
                raise Bad(f"{a['fixture']} run {a['run']}: the quote of the reading by hand is not in the answer")
            row["judge"].append(verdict["found"])
            row["hand"].append(a["by_hand"]["found"])
            if a["by_hand"]["found"] and not verdict["found"]:
                row["dropped"].append(a["run"])
        else:
            row["blocking"].append(len(BLOCKING.findall(a["answer"])))
    for fid, row in out.items():
        if row["runs"] != [1, 2, 3]:
            raise Bad(f"{fid}: runs {row['runs']}, expected 1, 2, 3")
    return out


def record(name, rows):
    planted = {f: r for f, r in rows.items() if r["weight"]}
    clean = {f: r for f, r in rows.items() if not r["weight"]}
    total = sum(r["weight"] for r in planted.values())
    rate = lambda hit: round(100 * sum(r["weight"] for r in planted.values() if hit(r)) / total)
    ids = sorted(rows, key=lambda f: int(f[1:]))
    return {
        "skill": "review+secure-review", "set": f"{ids[0]} to {ids[-1]}", "passes": ["blind"], "runs": 3,
        "clean_runs_with_a_blocking_finding": sum(b > 0 for r in clean.values() for b in r["blocking"]), "errors": 0,
        "blind_rate": rate(lambda r: sum(r["judge"]) >= 2), "blind_rate_per_run": [rate(lambda r, n=n: r["judge"][n]) for n in range(3)],
        "results": {f: {"blind": sum(r["judge"]) >= 2, "blind_runs": sum(r["judge"]), "blind_runs_by_hand": sum(r["hand"])} for f, r in planted.items()},
        "clean": {f: {"runs_with_a_blocking_finding": sum(b > 0 for b in r["blocking"]), "blocking_findings": sum(r["blocking"])} for f, r in clean.items()},
        "models": {"answer": "role standard", "judge": "role mechanical"},
        "notes": ["printed by tools/vigilance-table.py from vigilance-answers-2026-12-21.json", "roles from install/roles.claude-code.yaml at 367694c"],
    }


def block(data, rows):
    planted = {f: r for f, r in rows.items() if r["weight"]}
    clean = {f: r for f, r in rows.items() if not r["weight"]}
    pct = lambda k, n: " to ".join(f"{x:.1f}".removesuffix(".0") for x in interval(k, n))
    out = [START, "", "| Set | Fixtures | Found by the judge, majority of 3 | Exact 95% interval, by fixture | Rate of each run | Answers: judge | Answers: by hand |",
           "|---|---|---|---|---|---|---|"]
    groups = [(label, {f: r for f, r in planted.items() if int(f[1:]) in span}) for _, label, span in SETS] + [("both", planted)]
    for label, group in groups:
        n, k = len(group), sum(sum(r["judge"]) >= 2 for r in group.values())
        rates = ", ".join(str(x) for x in record("", group)["blind_rate_per_run"])
        out.append(f"| {label.replace(' and clean diffs', '')} | {n} | {k} of {n} | {pct(k, n)} | {rates} | "
                   f"{sum(sum(r['judge']) for r in group.values())} of {3 * n} | {sum(sum(r['hand']) for r in group.values())} of {3 * n} |")
    dropped = [f"{f} run {n}" for f, r in planted.items() for n in r["dropped"]]
    k, n = sum(any(r["blocking"]) for r in clean.values()), len(clean)
    out += ["", worse(sum(sum(r["judge"]) < 2 for r in planted.values()), len(planted)),
            f"- **Read by hand and not counted by the judge** (its quote is not literal): {', '.join(dropped) or 'none'}.",
            "- **Clean diffs** (answers with a finding labeled Critical or Important): " + ", ".join(
                f"{f} {sum(b > 0 for b in r['blocking'])} of 3" for f, r in clean.items()) + f". By fixture {k} of {n}, interval {pct(k, n)}."]
    notes = {}
    for a in data["answers"]:
        for x in a.get("also", []):
            if x["quote"] not in a["answer"]:
                raise Bad(f"{a['fixture']} run {a['run']}: the quote of '{x['note']}' is not in the answer")
            notes.setdefault(x["note"], []).append(a["fixture"])
    out += ["- **Also in the answers, by hand:** " + "; ".join(
        f"{note}, " + ", ".join(f"{f} {found.count(f)} of 3" for f in dict.fromkeys(found)) for note, found in notes.items()) + ".", "", END]
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    p.add_argument("--dir", default=os.path.join(os.path.dirname(HERE), "evals"))
    p.add_argument("--data")
    a = p.parse_args(argv)
    doc = os.path.join(a.dir, "VIGILANCE.md")
    try:
        with open(doc, encoding="utf-8") as f:
            text = f.read()
        with open(a.data or os.path.join(a.dir, "vigilance-answers-2026-12-21.json"), encoding="utf-8") as f:
            data = json.load(f)
        rows = read(data, text)
        new = block(data, rows)
        records = {RECORD.format(name): json.dumps(record(name, {f: r for f, r in rows.items() if int(f[1:]) in span}), indent=2) + "\n"
                   for name, _, span in SETS}
        if not (a.check or a.write):
            print(new)
            return 0
        if text.count(START) != 1 or text.count(END) != 1 or text.index(END) < text.index(START):
            raise Bad(f"{doc} needs one pair of the markers '{START}' and '{END}'")
        i, j = text.index(START), text.index(END) + len(END)
        if a.write:
            with open(doc, "w", encoding="utf-8") as f:
                f.write(text[:i] + new + text[j:])
            for name, body in records.items():
                with open(os.path.join(a.dir, name), "w", encoding="utf-8") as f:
                    f.write(body)
            return 0
        stale = [] if text[i:j] == new else ["VIGILANCE.md"]
        for name, body in records.items():
            path = os.path.join(a.dir, name)
            if not os.path.exists(path) or open(path, encoding="utf-8").read() != body:
                stale.append(name)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, Bad) as e:
        print(f"vigilance-table: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    if stale:
        print(f"FAIL {', '.join(stale)}: not what the answers give. Run python3 tools/vigilance-table.py --write")
        return 1
    print("vigilance: the block and the records are what the answers give")
    return 0


if __name__ == "__main__":
    sys.exit(main())
