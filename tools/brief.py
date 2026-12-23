#!/usr/bin/env python3
"""Subagent brief generator and checker.

Prints the brief a conductor hands to a subagent: the three fixed lines of
core/workflow/plan-and-execute/references/subagent-brief.md, the lane and risk, the author chain of
that lane (chain_for of tools/skill-adherence.py, the one source of the chain; the review seats are
left to another agent), the no-self-review line, the six fields of the ready card, the task text and the
closing report fields ending with "Skills used". Check mode rejects a brief that misses any of these.
The ready card is owed only when it is on in the local gate configuration (harness/README.md, Ready card); off, a
brief without it is made, or passes the check, with a warning.

Usage:
  brief.py --lane LANE [--risk R0..R3] [--tickets N] [--bug] [--screen] [--build]
           [--card CARD] (--task TEXT | --task-file FILE)
  brief.py --check FILE          exit 0 complete, 1 missing items (listed), 2 usage error

  LANE  slow, fast, wave, round (fixing the review comments of our open PR), study, review, audit
        (risk required for slow; tickets for wave, default 1)
  CARD  the card `ready.py check` passes (skill task-intake): a JSON file, or the JSON itself
Standard library only. No network.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import sys


def load(name, *path):
    here = os.path.dirname(os.path.realpath(__file__))
    spec = importlib.util.spec_from_file_location(name, os.path.join(here, *path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SA = load("skill_adherence", "skill-adherence.py")
READY = load("ready", "..", "core", "workflow", "task-intake", "scripts", "ready.py")
STATE = load("agent_state", "..", "harness", "agent_state.py")
LANE_LINE = re.compile(r"^\s*lane:\s*([a-z]+)(?:\s*,\s*risk\s+(r[0-3]))?", re.I | re.M)
CHAIN_LINE = re.compile(r"^\s*chain:\s*(.+)$", re.I | re.M)
NO_SELF_REVIEW = re.compile(r"do not review your own work", re.I)
CARD_BLOCK = re.compile(r"^ready card\b[^\n]*\n((?:[ \t]*-[^\n]*(?:\n|\Z))+)", re.I | re.M)
CARD_LINE = re.compile(r"^[ \t]*-[ \t]*([^:\n]+):[ \t]*(.*)$", re.M)
FIXED = [("first action line (invoke the entry skill)", SA.BRIEF_LINES[0]),
         ("root cause line (evidence from the real environment)", SA.BRIEF_LINES[1]),
         ("skills used line in the closing report", SA.BRIEF_LINES[2])]


def task_of(lane: str, risk: str | None, tickets: int | None = None, **mods) -> dict:
    return {"lane": lane, "risk": risk, "tickets": tickets or 1, **mods}


def card_lines(arg: str) -> str:
    """The lines of a card that is ready; a card with an open question makes no brief."""
    try:
        card = READY.read_card(arg)
    except READY.CardError as e:
        raise SA.UsageError(str(e)) from None
    wrong = READY.problems(card, os.getcwd()) or [f"{name}: open; ask the owner first (ready.py check)" for name in READY.asked(card)]
    if wrong:
        raise SA.UsageError("the card is not ready: " + "; ".join(wrong))
    out = []
    for name, field in READY.points(card).items():
        value, origin = READY.known(field) or (field["default"], "default, nobody said it: write it in the report")
        out.append(f"- {name.capitalize() if name in READY.FIELDS else name}: {' '.join(value.split())} ({origin})")
    return "\n".join(out)


def card_owed() -> bool:
    """True when the ready card is on in the local configuration of the gates; a broken one owes nothing, as in the hooks."""
    try:
        return STATE.ready_rules() is not None
    except RuntimeError as e:
        print(f"brief: warning, {e}", file=sys.stderr)
        return False


def warn_no_card() -> None:
    print("brief: warning, no ready card (--card): the six fields are owed when the ready card is on", file=sys.stderr)


def render(task: dict, card: str, text: str) -> str:
    card = ("Ready card (in doubt about a line, stop and send the question back; never choose for the owner):\n" + card + "\n\n") if card else ""
    entry = SA.ENTRY_SKILL[task["lane"]]
    skills = SA.author_chain(task)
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

{card}Task:
{text.strip()}

Closing report fields:
- State: done, partial or blocked
- What entered: files, commits, PR URL
- Evidence: each command run and its result line
- Decisions to confirm
- Skills used: <names, as invoked>
"""


def missing_card(text: str) -> list:
    block = CARD_BLOCK.search(text)
    said = {name.strip().lower(): value.strip() for name, value in CARD_LINE.findall(block.group(1) if block else "")}
    return [f"ready card: {f}" for f in READY.FIELDS if READY.NOT_A_VALUE.fullmatch(said.get(f, ""))]


def missing_in_brief(text: str) -> list:
    out = [name for name, rx in FIXED if not rx.search(text)]
    if not NO_SELF_REVIEW.search(text):
        out.append("do not review your own work line")
    m = LANE_LINE.search(text)
    if not m:
        return out + ["lane line (Lane: <lane>[, risk Rn])"]
    try:
        skills = SA.author_chain(task_of(m.group(1).lower(), (m.group(2) or "").upper() or None))
    except SA.UsageError as e:
        return out + [f"lane line: {e}"]
    chain = CHAIN_LINE.search(text)
    if not chain:
        return out + ["chain line (Chain: <skills of the lane>)"]
    named = set(SA.NAME.findall(chain.group(1).lower()))
    out += [f"chain misses {s}" for s in skills if not any(a in named for a in s.split("|"))]
    return out


def read(path: str) -> str:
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
    ap.add_argument("--card")
    ap.add_argument("--task")
    ap.add_argument("--task-file")
    ap.add_argument("--check")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    try:
        if args.check:
            text = read(args.check)
            gaps = missing_in_brief(text)
            if CARD_BLOCK.search(text) or card_owed():
                gaps += missing_card(text)
            else:
                warn_no_card()
            if gaps:
                print("brief rejected, missing:")
                for g in gaps:
                    print("  - " + g)
                return 1
            print("brief: ok")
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
        if not args.card:
            if card_owed():
                raise SA.UsageError("give the ready card: --card FILE or JSON (six fields; ready.py --help shows one)")
            warn_no_card()
        sys.stdout.write(render(task, card_lines(args.card) if args.card else "", text))
        return 0
    except SA.UsageError as e:
        print(f"brief: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
