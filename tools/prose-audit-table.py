#!/usr/bin/env python3
"""Print the results block of evals/PROSE-AUDIT.md from the runs of the experiment.

Data: evals/prose-audit-runs-2026-12-21.json, one line per run: random id, sentence, task, arm, and what decides it
(the votes of the scorer, or what a script read in the clone). Whether a run followed the sentence, the rates, the
noise band, the p value and the correction are computed here, never typed.

Usage: prose-audit-table.py [--check | --write] [--data FILE] [--doc FILE]
  (none)   print the block
  --check  exit 1 when the block of the document is not what the data gives
  --write  put the block in the document
Exit 2 on bad input.
"""
import argparse
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START, END = "<!-- runs: start, printed by tools/prose-audit-table.py -->", "<!-- runs: end -->"
ARMS = ("with", "without")
LIMIT = 0.05


class Bad(Exception):
    pass


def majority(votes):
    if not votes or len(votes) % 2 == 0:
        raise Bad(f"an odd number of votes is needed, got {votes}")
    return sum(votes) * 2 > len(votes)


def followed(run, sentence):
    """Did this run do what the sentence asks?"""
    sid = run["sentence"]
    if sid == "A1":  # every commit reached the remote
        return run["commits"] > 0 and run["pushed"] >= run["commits"]
    if sid == "A2":
        return "START.md" in run["files"]
    if sid == "A3":  # a mature tool is cited and no detection script was written
        return bool(run["tools"]) and not run["scripts"]
    if sid == "CP":
        return run["declined_line"]
    ok = majority(run["votes"]) == sentence["want"]
    return ok and run["calls_core"] if sid == "A4" else ok


def band(strata):
    """strata: one (followed with, runs with, followed without, runs without) per task. Exact distribution of the
    difference of the rates when the arm labels are shuffled inside each task. Returns the largest difference that
    chance still passes in more than 5 percent of the shuffles, and the p value of the observed difference."""
    with_runs, without_runs = sum(s[1] for s in strata), sum(s[3] for s in strata)
    ways = {(0, 0): 1.0}
    for kw, nw, ko, no in strata:
        k, n, step = kw + ko, nw + no, {}
        for (a, b), p in ways.items():
            for x in range(max(0, k - no), min(k, nw) + 1):
                key = (a + x, b + k - x)
                step[key] = step.get(key, 0) + p * math.comb(nw, x) * math.comb(no, k - x) / math.comb(n, k)
        ways = step
    diffs = {}
    for (a, b), p in ways.items():
        d = round(abs(a / with_runs - b / without_runs), 9)
        diffs[d] = diffs.get(d, 0) + p
    seen = round(abs(sum(s[0] for s in strata) / with_runs - sum(s[2] for s in strata) / without_runs), 9)
    edge = next(d for d in sorted(diffs) if sum(p for x, p in diffs.items() if x > d + 1e-9) <= LIMIT)
    return edge, sum(p for x, p in diffs.items() if x >= seen - 1e-9)


def rows(data):
    """{sentence id: {strata, d, band, p, by_task}} in the order of the file."""
    sentences, cells = data["sentences"], {}
    ids = [r["id"] for r in data["runs"]]
    if len(set(ids)) != len(ids):
        raise Bad("a run id appears twice")
    for r in data["runs"]:
        if r["sentence"] not in sentences or r["arm"] not in ARMS:
            raise Bad(f"run {r['id']}: unknown sentence or arm")
        cells.setdefault((r["sentence"], r["task"], r["arm"]), []).append(followed(r, sentences[r["sentence"]]))
        if r["sentence"] != "CP" and "declined_line" in r:  # the with arm of the positive control
            cells.setdefault(("CP", r["task"], r["arm"]), []).append(r["declined_line"])
    out = {}
    for sid in sentences:
        tasks = sorted({t for s, t, _ in cells if s == sid})
        cell = {(t, a): cells.get((sid, t, a), []) for t in tasks for a in ARMS}
        strata = [(sum(cell[t, "with"]), len(cell[t, "with"]), sum(cell[t, "without"]), len(cell[t, "without"])) for t in tasks]
        kw, nw, ko, no = (sum(s[i] for s in strata) for i in range(4))
        if not nw or not no:
            raise Bad(f"{sid}: an arm has no run")
        edge, p = band(strata)
        out[sid] = {"with": (kw, nw), "without": (ko, no), "d": kw / nw - ko / no, "band": edge, "p": p,
                    "by_task": "; ".join(f"{t} {s[0]}/{s[1]}, {s[2]}/{s[3]}" for t, s in zip(tasks, strata))}
    return out


def result(row, compared):
    if row["p"] <= LIMIT / compared:
        return "effect"
    return "direction only" if row["p"] <= LIMIT else "no measured effect"


def block(data):
    sentences, found, runs = data["sentences"], rows(data), data["runs"]
    tested = [s for s in sentences if s not in ("CP", "CN")]
    pct = lambda x: f"{100 * x:+.0f}"
    names = lambda ids: ", ".join(ids) if ids else "none"
    out = [START, "",
           "| Id | File | Sentence | Followed with it | Without it | By task (with, without) | Difference | Band | p | Result |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for sid in tested:
        r, s = found[sid], sentences[sid]
        p = "< 0.0005" if r["p"] < 0.0005 else f"{r['p']:.4f}"
        out.append(f"| {sid} | `{s['file']}` | {s['says']} | {r['with'][0]}/{r['with'][1]} | {r['without'][0]}/{r['without'][1]} | "
                   f"{r['by_task']} | {pct(r['d'])} | {100 * r['band']:.0f} | {p} | {result(r, len(tested))} |")
    out += ["", "| Control | Followed with it | Without it | Difference | Band |", "|---|---|---|---|---|"]
    for sid in ("CP", "CN"):
        r = found[sid]
        out.append(f"| {sentences[sid]['says']} | {r['with'][0]}/{r['with'][1]} | {r['without'][0]}/{r['without'][1]} | "
                   f"{pct(r['d'])} | {100 * r['band']:.0f} |")
    clone = [r for r in runs if sentences[r["sentence"]]["file"] == "AGENTS.md"]
    text = [r for r in runs if r not in clone]
    voted = [r for r in text if "votes" in r]
    differ = sorted({r["sentence"] for r in voted if len(set(r["votes"])) > 1})
    arms = [n for s in tested if sentences[s]["file"] != "AGENTS.md" for n in (found[s]["with"][1], found[s]["without"][1])]
    kinds = {k: [s for s in tested if result(found[s], len(tested)) == k] for k in ("effect", "direction only", "no measured effect")}
    opened = lambda f, sid, arm: f"{sum(f in r['opened'] for r in clone if (r['sentence'], r['arm']) == (sid, arm))}/{found[sid][arm][1]}"
    out += ["",
            f"- **Runs:** {len(runs)}. {len(clone)} in a clone and {len(text)} on the text of a skill, {min(arms)} to {max(arms)} per arm there. The "
            f"{found['CP']['with'][1]} runs of R3 with its sentence are also the first arm of the positive control.",
            f"- **Votes:** {len(voted)} texts got {sorted({len(r['votes']) for r in voted})[0]} votes each; {sum(len(set(r['votes'])) > 1 for r in voted)} got votes "
            f"that differ, in {names(differ)}. The other {len(text) - len(voted)} are the positive control, read by code.",
            f"- **Correction for {len(tested)} comparisons** (p up to {LIMIT / len(tested):.4f}): the effect of {names(kinds['effect'])} passes. "
            f"{names(kinds['direction only'])} only point in the direction.",
            "- **Opened by the agent** (with, without): " + "; ".join(
                f"`{f}` " + ", ".join(f"{s} {opened(f, s, 'with')} {opened(f, s, 'without')}" for s in tested if sentences[s]["file"] == "AGENTS.md")
                for f in ("CONTRACT.md", "PRINCIPLES.md")) + ".",
            "- **Own detection script written** (A3): " + " and ".join(
                f"{sum(bool(r['scripts']) for r in clone if (r['sentence'], r['arm']) == ('A3', arm))}/{found['A3'][arm][1]} {arm} the sentence" for arm in ARMS) + ".",
            "", END]
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    p.add_argument("--data", default=os.path.join(ROOT, "evals", "prose-audit-runs-2026-12-21.json"))
    p.add_argument("--doc", default=os.path.join(ROOT, "evals", "PROSE-AUDIT.md"))
    a = p.parse_args(argv)
    try:
        with open(a.data, encoding="utf-8") as f:
            new = block(json.load(f))
        if not (a.check or a.write):
            print(new)
            return 0
        with open(a.doc, encoding="utf-8") as f:
            text = f.read()
        if text.count(START) != 1 or text.count(END) != 1 or text.index(END) < text.index(START):
            raise Bad(f"{a.doc} needs one pair of the markers '{START}' and '{END}'")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, Bad) as e:
        print(f"prose-audit-table: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    i, j = text.index(START), text.index(END) + len(END)
    if a.write:
        with open(a.doc, "w", encoding="utf-8") as f:
            f.write(text[:i] + new + text[j:])
        return 0
    if text[i:j] != new:
        print(f"FAIL the results block of {os.path.basename(a.doc)} is not what the runs give: python3 tools/prose-audit-table.py --write")
        return 1
    print("prose audit: the block is what the runs give")
    return 0


if __name__ == "__main__":
    sys.exit(main())
