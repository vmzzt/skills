#!/usr/bin/env python3
"""Subagent brief generator and checker.

Prints the brief a conductor hands to a subagent: the three fixed lines of
core/workflow/plan-and-execute/references/subagent-brief.md, the lane and risk, the author chain of
that lane (chain_for of tools/skill-adherence.py, the one source of the chain; the review seats are
left to another agent), the no-self-review line, the task text and the closing report fields ending
with "Skills used". Check mode rejects a brief that misses any of these; report mode checks that a
final report or PR body names its lane and claims the whole author chain.

Usage:
  brief.py --lane LANE [--risk R0..R3] [--tickets N] [--bug] [--screen] [--build]
           (--task TEXT | --task-file FILE)
  brief.py --check FILE          exit 0 complete, 1 missing items (listed), 2 usage error
  brief.py --check-report FILE   same, for a report or PR body: "Lane:" line and "Skills used:" covering
                                 the author chain of that lane ("-" reads stdin)

  LANE  slow, fast, wave, study, review, audit (risk required for slow; tickets for wave, default 1)
Standard library only. No network.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import sys


def load_adherence():
    here = os.path.dirname(os.path.realpath(__file__))
    spec = importlib.util.spec_from_file_location("skill_adherence", os.path.join(here, "skill-adherence.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SA = load_adherence()
LANE_LINE = re.compile(r"^\s*lane:\s*([a-z]+)(?:\s*,\s*risk\s+(r[0-3]))?", re.I | re.M)
CHAIN_LINE = re.compile(r"^\s*chain:\s*(.+)$", re.I | re.M)
NO_SELF_REVIEW = re.compile(r"do not review your own work", re.I)
FIXED = [("first action line (invoke the entry skill)", SA.BRIEF_LINES[0]),
         ("root cause line (evidence from the real environment)", SA.BRIEF_LINES[1]),
         ("skills used line in the closing report", SA.BRIEF_LINES[2])]


def task_of(lane: str, risk: str | None, tickets: int | None = None, **mods) -> dict:
    return {"lane": lane, "risk": risk, "tickets": tickets or 1, **mods}


def render(task: dict, text: str) -> str:
    entry = SA.ENTRY_SKILL[task["lane"]]
    skills, _ = SA.author_chain(task)
    lane = task["lane"] + (", risk " + task["risk"] if task["lane"] == "slow" else "")
    return f"""1. First action, before any read of the code or any edit: invoke the entry skill: {entry}. Use the
   skill mechanism of your tool (the Skill tool in Claude Code), or read its SKILL.md first when the tool
   has none. Then follow it; the lane skills it names are loaded at their step, not remembered.
2. For a bug or a defect: the root cause only with evidence from the real environment: the reproduction,
   the log line, the command output, the query result (skill `debugging`). Never infer it from reading
   the code. A cause with no evidence is written "hypothesis: <text>, not proven" and the fix waits for
   the proof. (A task that is not a bug or defect drops this line's rule.)
3. The final report ends with "Skills used: <names>" (and "none" is a finding the conductor reads).

Lane: {lane}
Chain: {", ".join(s.replace("|", " or ") for s in skills)}
Invoke each skill of the chain with the skill mechanism at its step; ship only when you open the PR.
Do not review your own work: an independent reviewer comes after you, and the merge waits for its APROVADO.
Token saving does not apply to review, audit or proof: run the real command and read the whole output.

Task:
{text.strip()}

Closing report fields:
- State: done, partial or blocked
- What entered: files, commits, PR URL
- Evidence: each command run and its result line
- Decisions to confirm
- Skills used: <names, as invoked>
"""


def missing_in_brief(text: str) -> list:
    out = [name for name, rx in FIXED if not rx.search(text)]
    if not NO_SELF_REVIEW.search(text):
        out.append("do not review your own work line")
    m = LANE_LINE.search(text)
    if not m:
        return out + ["lane line (Lane: <lane>[, risk Rn])"]
    try:
        skills, _ = SA.author_chain(task_of(m.group(1).lower(), (m.group(2) or "").upper() or None))
    except SA.UsageError as e:
        return out + [f"lane line: {e}"]
    chain = CHAIN_LINE.search(text)
    if not chain:
        return out + ["chain line (Chain: <skills of the lane>)"]
    named = set(SA.NAME.findall(chain.group(1).lower()))
    out += [f"chain misses {s}" for s in skills if not any(a in named for a in s.split("|"))]
    return out


def missing_in_report(text: str) -> list:
    m = LANE_LINE.search(text)
    if not m:
        return ["Lane line (Lane: <lane>[, risk Rn])"]
    try:
        skills, _ = SA.author_chain(task_of(m.group(1).lower(), (m.group(2) or "").upper() or None))
    except SA.UsageError as e:
        return [f"Lane line: {e}"]
    claims = SA.CLAIM.findall(text)
    if not claims:
        return ["Skills used line"]
    named = {SA.canon(n) for n in SA.NAME.findall(claims[-1].lower())}
    return [f"Skills used misses {s}" for s in skills if not any(a in named for a in s.split("|"))]


def read(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    if not os.path.isfile(path):
        raise SA.UsageError(f"file not found: {path}")
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lane")
    ap.add_argument("--risk")
    ap.add_argument("--tickets", type=int)
    for flag in ("--bug", "--screen", "--build"):
        ap.add_argument(flag, action="store_true")
    ap.add_argument("--task")
    ap.add_argument("--task-file")
    ap.add_argument("--check")
    ap.add_argument("--check-report")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    try:
        if args.check or args.check_report:
            gaps = missing_in_brief(read(args.check)) if args.check else missing_in_report(read(args.check_report))
            if gaps:
                print("brief rejected, missing:" if args.check else "report rejected, missing:")
                for g in gaps:
                    print("  - " + g)
                return 1
            print("brief: ok" if args.check else "report: ok")
            return 0
        if not args.lane:
            raise SA.UsageError("--lane is required (or --check FILE)")
        if args.lane not in SA.ENTRY_SKILL:
            raise SA.UsageError(f"unknown lane {args.lane!r}; one of: {', '.join(SA.ENTRY_SKILL)}")
        text = args.task if args.task is not None else (read(args.task_file) if args.task_file else "")
        if not text.strip():
            raise SA.UsageError("give the task text: --task TEXT or --task-file FILE")
        task = task_of(args.lane, args.risk, args.tickets, bug=args.bug, screen=args.screen, build=args.build)
        SA.chain_for(task)  # raises on a slow lane without a valid risk
        sys.stdout.write(render(task, text))
        return 0
    except SA.UsageError as e:
        print(f"brief: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
