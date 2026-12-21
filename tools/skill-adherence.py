#!/usr/bin/env python3
"""Skill adherence on real work: reads Claude Code transcripts (JSON Lines) of one task, compares the
skills the agents invoked with the expected chain of the lane, checks the gates the transcript shows,
and prints a scorecard. Method, lanes, gates and thresholds: evals/REAL-WORK-BENCHMARK.md.

Usage:
  skill-adherence.py --lane LANE [--risk R0..R3] [--tickets N] [--bug] [--screen] [--build]
                     [--task NAME] [--kind KIND] [--reviewer FILE ...] [--pr URL] [--escapes FILE] [--since ISO] [--until ISO] [--format md|json] TRANSCRIPT [TRANSCRIPT ...]
  skill-adherence.py --tasks TASKS.json [--escapes FILE] [--format md|json]
  skill-adherence.py --list DIR [--since ISO] [--until ISO]

  LANE      fast, slow, wave, study, review, audit (chain_for below)
  --risk      R0 to R3, required for slow: the gate table of deliver-task Step 2 picks the chain
  --tickets   number of tickets, required for wave: above 3 the wave owes post-wave-audit
  --bug       the task fixes a bug: a fast-lane task owes the red run (fast-lane Step 4 item 3)
  --screen, --build  slow modifiers: a screen owes design-first (G3); a shipped build at R2 or R3
              owes client-sim (G6)
  --ship-by-hand  the ship slot is filled when the author opened the PR (gh pr create): for an agent
              tool whose built-in command shadows the core ship skill
  --reviewer  transcript of an independent reviewer of the same task, never an author transcript:
              the only source of the review gate and of the review and secure-review slots
  --escapes   defect escape records (JSON Lines, the format of escape_report.py); a record whose
              "pr" equals the task --pr counts as one escape
  --since, --until  ISO time (UTC, as the transcript writes it): only entries inside the window
              count; a main session holds many tasks, the window cuts it to one
  --tasks     {"tasks": [{"task", "lane", "kind", "transcripts": [...], "reviewers": [...], "pr",
              "risk", "tickets", "bug", "screen", "build", "ship_by_hand", "since", "until", "status", "note"}]}; relative paths resolve next to the file
  --list      lists subagent transcripts under DIR (*/subagents/agent-*.jsonl) with start, end, id and
              the length of the description of their .meta.json (never its text), to find the
              transcripts of a task by time window

A skill counts as invoked when a Skill tool call names it or when the user typed it as a slash command
(<command-name>/name</command-name> in a user message).

Output: a Markdown table (default) or JSON with one row per task and the ranking of missed mandatory
skills (by kind of agent). Only tool names, skill names, counts and timestamps leave the transcript:
commands, tool output and message text are read in memory to classify a run and never printed.
Exit 0 report written; 2 usage error (missing or empty file, bad lane, bad batch file).
Standard library only. No network.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import sys

# Expected chain per lane (evals/REAL-WORK-BENCHMARK.md). "a|b" is one slot that any of the names fills.
# Slots in REVIEW_SLOTS are filled only by a reviewer transcript, never by the author.
REVIEW_SLOTS = {"review", "secure-review"}
SIMPLE_LANES = {
    "study": {"skills": ["study"], "gates": []},
    "review": {"skills": ["review|secure-review|post-wave-audit"], "gates": []},
    "audit": {"skills": ["secure-review|vulnerability-management|cloud-security|threat-model|post-wave-audit"],
              "gates": []},
}
LANE_NAMES = ["fast", "slow", "wave", *SIMPLE_LANES]
RISKS = ["R0", "R1", "R2", "R3"]


def chain_for(task: dict) -> tuple[list, list]:
    """Mandatory skills and gates of one task, from the lane definitions of the core."""
    lane = task.get("lane")
    if lane in SIMPLE_LANES:
        return list(SIMPLE_LANES[lane]["skills"]), list(SIMPLE_LANES[lane]["gates"])
    if lane == "fast":
        # fast-lane Step 7 item 3 (independent pass by another agent), item 4 (ship); Step 4 item 3 (bug red)
        return ["fast-lane", "review", "ship"], (["red"] if task.get("bug") else []) + ["review", "verify"]
    if lane == "slow":
        risk = task.get("risk")
        if risk not in RISKS:
            raise UsageError(f"the slow lane needs a risk (--risk or \"risk\"): one of {', '.join(RISKS)}")
        r = RISKS.index(risk)
        # deliver-task Step 1 item 2 (task-intake on every source); Step 2 gate table
        skills = ["deliver-task", "task-intake", "finish-line"]          # G0 at every risk
        if r >= 1:
            skills += ["impact-map"]                                      # G1 from R1
        if r >= 2:
            skills += ["spec-bdd", "test-strategy"]                       # G2 from R2
        if task.get("screen"):
            skills += ["design-first"]                                    # G3 modifier
        if r >= 1:
            skills += ["tdd"]                                             # G4 from R1
        skills += ["implement"]                                           # G5
        if r >= 2 and task.get("build"):
            skills += ["client-sim"]                                      # G6 when a build ships
        skills += ["review"] + (["secure-review"] if r == 3 else [])      # G7
        skills += ["ship"]                                                # G8
        return skills, (["red"] if r >= 1 else []) + ["review", "verify", "proof"]
    if lane == "wave":
        tickets = task.get("tickets")
        if not isinstance(tickets, int) or tickets < 1:
            raise UsageError("the wave lane needs the number of tickets (--tickets or \"tickets\")")
        # ship-wave Step 5 (review seats on every PR), Step 6 (post-wave-audit above 3 tickets)
        return ["ship-wave", "review"] + (["post-wave-audit"] if tickets > 3 else []), ["review", "verify", "proof"]
    raise UsageError(f"unknown lane {lane!r}; one of: {', '.join(LANE_NAMES)}")


# The entry skill of each lane (plan-and-execute/references/subagent-brief.md: fast-lane for a small task,
# deliver-task for anything else); harness/exit_hook.py reads the lane back from the entry invoked.
ENTRY_SKILL = {"slow": "deliver-task", "fast": "fast-lane", "wave": "ship-wave", "study": "study",
               "review": "review", "audit": "secure-review"}


def author_chain(task: dict) -> tuple[list, list]:
    """The part of the chain the author owes: every slot but the review seats, which another agent fills."""
    skills, gates = chain_for(task)
    return [s for s in skills if s not in REVIEW_SLOTS], [g for g in gates if g != "review"]


# Third-party or older names that fulfill a core skill.
ALIASES = {
    "test-driven-development": "tdd",
    "systematic-debugging": "debugging",
    "code-review": "review",
    "finishing-a-development-branch": "ship",
}
GREEN_ADHERENCE = 90.0
RED_ADHERENCE = 60.0
ESCAPE_PENALTY = 10

TEST_CMD = re.compile(
    r"(pytest|unittest|verify\.sh|\b(?:npm|pnpm|yarn)\s+(?:run\s+)?test|vitest|jest|cargo\s+test|"
    r"dotnet\s+test|go\s+test|\btest[-_][\w-]+\.py|\bmake\s+(?:test|check)|behavior-eval|trigger-eval)")
FAIL_OUT = re.compile(
    r"(\b[1-9]\d*\s+(?:failed|failing|failures?|errors?)\b|\bFAILED\b|^FAIL\b|verify: FAILED|"
    r"AssertionError|Traceback \(most recent call last\))", re.M)
PR_OPEN_CMD = re.compile(r"gh\s+pr\s+create\b")
PR_URL = re.compile(r"/pull/(\d+)")
# a file write that is work on the task: not the agent's memory, a temp or scratch folder
WRITE_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}
NOT_WORK = re.compile(r"(/memory/|(^|/)tmp/|/scratchpad/)")
GIT_COMMIT = re.compile(r"\bgit\b[^\n;|&]*\bcommit\b")
# the risk the conductor or the agent declared ("Risk: R3", "slow, risk R2", "risco R1")
RISK = re.compile(r"\b(?:risk|risco)\b[^\n]{0,24}?\b(R[0-3])\b", re.I)
# a skill name as the core writes it; anything else (free text an agent put in the field) never prints
SKILL_NAME = re.compile(r"^[a-z0-9][a-z0-9:_-]{0,63}$")
INVALID = "<invalid>"
PROOF_CMD = re.compile(r"(finish[-_]line|gh\s+pr\s+checks|gh\s+run\s+(?:watch|view)|--stage\s+close)")
REVIEW_DESC = re.compile(r"(review|revis|audit)", re.I)
SLASH = re.compile(r"<command-name>/?([A-Za-z0-9:_-]+)</command-name>")
BRIEF_LINES = [
    re.compile(r"(first action|primeira a[cç][aã]o).{0,120}(invoke|invoca|skill)", re.I | re.S),
    re.compile(r"(root cause|causa raiz).{0,120}(evidence|evid[eê]ncia)", re.I | re.S),
    re.compile(r"(skills?\s+used|skills?\s+usadas?)", re.I),
]
CLAIM = re.compile(r"(?:skills?\s+used|skills?\s+usadas?)\s*[:\-]\s*(.+)", re.I)
NAME = re.compile(r"[a-z][a-z0-9-]*(?::[a-z0-9-]+)?")


class UsageError(Exception):
    pass


def canon(name: str) -> str:
    if not SKILL_NAME.match(name):
        return INVALID
    base = name.split(":", 1)[1] if ":" in name else name
    return ALIASES.get(base, base)


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(text_of(c.get("text", c.get("content", ""))) if isinstance(c, dict) else str(c)
                         for c in content)
    return ""


def read_transcript(path: str, since: str | None = None, until: str | None = None) -> dict:
    """Reduces one transcript to facts: skill calls, gate runs, tokens, times. Text stays in memory."""
    if not os.path.isfile(path):
        raise UsageError(f"transcript not found: {path}")
    facts = {"skills": [], "agents_review": 0, "runs": [], "proof": False, "calls": {}, "bad": 0,
             "first": None, "last": None, "claim_text": None, "lines": 0, "brief": None, "pr_opened": False,
             "ids": None, "sha": None, "writes": 0, "risk": None, "risk_brief": None,
             "prs_opened": set()}
    with open(path, "rb") as fh:
        facts["sha"] = hashlib.sha256(fh.read()).hexdigest()
    pending = {}  # tool_use id of a test run -> its index in runs
    pending_pr = set()  # tool_use ids of gh pr create
    with open(path, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            raw = raw.strip()
            if not raw:
                continue
            try:
                o = json.loads(raw)
            except ValueError:
                facts["bad"] += 1
                continue
            if not isinstance(o, dict):
                facts["bad"] += 1
                continue
            ts = o.get("timestamp")
            if isinstance(ts, str) and ((since and ts < since) or (until and ts > until)):
                continue
            facts["lines"] += 1
            if facts["ids"] is None and o.get("sessionId"):
                facts["ids"] = (o.get("sessionId"), o.get("agentId"))
            if isinstance(ts, str):
                facts["first"] = min(facts["first"] or ts, ts)
                facts["last"] = max(facts["last"] or ts, ts)
            msg = o.get("message") if isinstance(o.get("message"), dict) else {}
            content = msg.get("content")
            if facts["brief"] is None and o.get("type") == "user":
                brief = text_of(content)
                if brief.strip() and "tool_result" not in json.dumps(content)[:200]:
                    facts["brief"] = sum(1 for rx in BRIEF_LINES if rx.search(brief))
                    risks = RISK.findall(brief)
                    facts["risk_brief"] = risks[-1].upper() if risks else None
            # a slash command is typed by the user in the main session; a subagent's user entry is the
            # parent's brief (isSidechain) and a meta entry is the harness, neither was typed
            if o.get("type") == "user" and o.get("isSidechain") is False and not o.get("isMeta") and not (
                    isinstance(content, list) and any(
                        isinstance(c, dict) and c.get("type") == "tool_result" for c in content)):
                for name in SLASH.findall(text_of(content)):
                    facts["skills"].append((ts, canon(name)))
            if o.get("type") == "assistant":
                mid, usage = msg.get("id"), msg.get("usage")
                if mid and isinstance(usage, dict):
                    facts["calls"][mid] = usage
                for c in content if isinstance(content, list) else []:
                    if not isinstance(c, dict):
                        continue
                    if c.get("type") == "text":
                        m = None
                        for m in CLAIM.finditer(c.get("text", "")):
                            pass
                        if m:
                            facts["claim_text"] = m.group(1)
                        risks = RISK.findall(c.get("text", ""))
                        if risks:
                            facts["risk"] = risks[-1].upper()
                    if c.get("type") != "tool_use":
                        continue
                    name, inp = c.get("name"), c.get("input") or {}
                    if name == "Skill" and isinstance(inp.get("skill"), str):
                        facts["skills"].append((ts, canon(inp["skill"].strip())))
                    elif name in WRITE_TOOLS:
                        target = str(inp.get("file_path") or inp.get("notebook_path") or "")
                        if not NOT_WORK.search(target):
                            facts["writes"] += 1
                    elif name in ("Agent", "Task"):
                        desc = f"{inp.get('description', '')} {inp.get('subagent_type', '')}"
                        if REVIEW_DESC.search(desc):
                            facts["agents_review"] += 1
                    elif name == "Bash":
                        cmd = str(inp.get("command", ""))
                        if GIT_COMMIT.search(cmd):
                            facts["writes"] += 1
                        if PROOF_CMD.search(cmd):
                            facts["proof"] = True
                        if PR_OPEN_CMD.search(cmd):
                            pending_pr.add(c.get("id"))
                        if TEST_CMD.search(cmd):
                            pending[c.get("id")] = len(facts["runs"])
                            facts["runs"].append([ts or "", None])
            elif o.get("type") == "user" and isinstance(content, list):
                for c in content:
                    if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("tool_use_id") in pending_pr:
                        # the PR is open only when the command succeeded and answered with its URL
                        urls = PR_URL.findall(text_of(c.get("content")))
                        if not c.get("is_error") and urls:
                            facts["pr_opened"] = True
                            facts["prs_opened"] |= {int(n) for n in urls}
                    if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("tool_use_id") in pending:
                        idx = pending.pop(c["tool_use_id"])
                        failed = bool(c.get("is_error")) or bool(FAIL_OUT.search(text_of(c.get("content"))))
                        facts["runs"][idx][1] = "fail" if failed else "pass"
    facts["runs"] = [(t, r) for t, r in facts["runs"] if r]
    if facts["lines"] == 0:
        raise UsageError(f"transcript has no entries in the window: {path}")
    return facts


def score_task(task: dict, escapes: list) -> dict:
    lane = task.get("lane")
    expected, mandatory = chain_for(task)
    win = (task.get("since"), task.get("until"))
    authors = [read_transcript(p, *win) for p in task.get("transcripts", [])]
    # a reviewer seat is another agent: the author file again, a copy of it (same content) or a file with
    # the author's session and agent id is the author
    author_shas = {f["sha"] for f in authors}
    author_ids = {f["ids"] for f in authors if f["ids"]}
    reviewers = [f for f in (read_transcript(p, *win) for p in task.get("reviewers", []))
                 if f["sha"] not in author_shas and (not f["ids"] or f["ids"] not in author_ids)]
    if not authors:
        raise UsageError(f"task {task.get('task')!r} has no transcript")
    every = authors + reviewers
    invoked, by_reviewer = [], set()
    for f in every:
        for _, s in f["skills"]:
            if s not in invoked:
                invoked.append(s)
    for f in reviewers:
        by_reviewer |= {s for _, s in f["skills"]}
    # ship by hand: the core skill cannot load under a built-in of the same name; its steps followed by
    # hand count when the author opened the PR
    if task.get("ship_by_hand") and "ship" not in invoked and any(f["pr_opened"] for f in authors):
        invoked.append("ship (by hand)")

    def filled(slot: str) -> bool:
        if lane not in SIMPLE_LANES and slot in REVIEW_SLOTS:
            return slot in by_reviewer
        if slot == "ship" and "ship (by hand)" in invoked:
            return True
        return any(a in invoked for a in slot.split("|"))

    got = [s for s in expected if filled(s)]
    missing = [s for s in expected if s not in got]
    adherence = round(100.0 * len(got) / len(expected), 1) if expected else 100.0

    # every run of every author transcript, ordered by its time, not by the order of the files
    runs = [r for _, r in sorted((tr for f in authors for tr in f["runs"]), key=lambda tr: tr[0])]
    gates = {
        "red": "fail" in runs and "pass" in runs[runs.index("fail"):],
        "review": bool(by_reviewer & REVIEW_SLOTS),  # the same rule as the review slot
        "verify": bool(runs) and runs[-1] == "pass",
        "proof": any(f["proof"] for f in every) or "finish-line" in invoked,
    }
    passed = [g for g in mandatory if gates[g]]
    skipped = [g for g in mandatory if not gates[g]]
    gate_pct = 100.0 * len(passed) / len(mandatory) if mandatory else 100.0

    # the claim is the "Skills used" line of the last report of the author; only names the
    # benchmark knows (lane skills, aliases, invoked) are kept, so no free text leaves the transcript
    known = {a for l in SIMPLE_LANES.values() for s in l["skills"] for a in s.split("|")} | set(
        ALIASES.values()) | set(invoked) | {
        "fast-lane", "deliver-task", "ship-wave", "task-intake", "finish-line", "impact-map", "spec-bdd",
        "test-strategy", "design-first", "tdd", "implement", "client-sim", "review", "secure-review", "ship",
        "post-wave-audit", "debugging", "plan-and-execute", "work-communication", "audio-transcription",
        "verification-before-completion", "writing-skills"}
    claim_text = next((f["claim_text"] for f in reversed(authors) if f["claim_text"]), None)
    claimed = []
    if claim_text:
        for n in NAME.findall(claim_text.lower()):
            c = canon(n)
            if c in known and c not in claimed:
                claimed.append(c)
    overclaimed = [c for c in claimed if c not in invoked]

    pr = task.get("pr")
    n_esc = sum(1 for e in escapes if pr and e.get("pr") == pr)
    score = max(0, round(0.5 * adherence + 0.5 * gate_pct) - ESCAPE_PENALTY * n_esc)
    if adherence < RED_ADHERENCE or len(skipped) > 1:
        verdict = "red"
    elif adherence >= GREEN_ADHERENCE and not skipped and not overclaimed and not n_esc:
        verdict = "green"
    else:
        verdict = "yellow"

    calls = {}
    for f in every:
        calls.update(f["calls"])
    tok_out = sum(int(u.get("output_tokens") or 0) for u in calls.values())
    peak = max((int(u.get("input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
                + int(u.get("cache_read_input_tokens") or 0) for u in calls.values()), default=0)
    firsts = [f["first"] for f in every if f["first"]]
    lasts = [f["last"] for f in every if f["last"]]
    return {
        "task": task.get("task") or os.path.basename(task["transcripts"][0]),
        "lane": lane + (" " + task["risk"] if lane == "slow" else ""), "kind": task.get("kind", ""), "status": task.get("status", ""),
        "pr": pr or "", "note": task.get("note", ""),
        "expected": expected, "invoked": invoked, "missing": missing, "adherence": adherence,
        "claimed": claimed, "overclaimed": overclaimed, "claim_line": claim_text is not None,
        "gates_mandatory": mandatory, "gates_passed": passed, "gates_skipped": skipped,
        "test_runs": len(runs), "failing_runs": runs.count("fail"),
        "review_seats": len(reviewers),
        "review_agents_dispatched": sum(f["agents_review"] for f in authors),
        "api_calls": len(calls), "tokens_out": tok_out, "context_peak": peak,
        "start": min(firsts) if firsts else "", "end": max(lasts) if lasts else "",
        "escapes": n_esc, "score": score, "verdict": verdict,
        "bad_lines": sum(f["bad"] for f in every),
        "brief_lines": authors[0]["brief"] or 0,
    }


def rank_misses(rows: list) -> list:
    out = {}
    for r in rows:
        for s in r["missing"]:
            m = out.setdefault(s, {"skill": s, "count": 0, "of": 0, "by_kind": {}})
            m["count"] += 1
            k = r["kind"] or "unknown"
            m["by_kind"][k] = m["by_kind"].get(k, 0) + 1
    for r in rows:
        for s in r["expected"]:
            if s in out:
                out[s]["of"] += 1
    return sorted(out.values(), key=lambda m: (-m["count"], m["skill"]))


def render_md(rows: list, misses: list) -> str:
    lines = ["| Task | Lane | Kind | Invoked | Missing | Adherence % | Gates skipped | Brief lines | Claim vs invoked "
             "| API calls | Context peak | Escapes | Score | Verdict |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        claim = "no claim line" if not r["claim_line"] else (
            "overclaims " + ", ".join(r["overclaimed"]) if r["overclaimed"] else "matches")
        lines.append("| {task} | {lane} | {kind} | {inv} | {miss} | {adh:g} | {skip} | {brief}/3 | {claim} | "
                     "{calls} | {peak} | {esc} | {score} | {verdict} |".format(
                         task=r["task"], lane=r["lane"], kind=r["kind"] or "-",
                         inv=", ".join(r["invoked"]) or "none", miss=", ".join(r["missing"]) or "-",
                         adh=r["adherence"], skip=", ".join(r["gates_skipped"]) or "-",
                         brief=r["brief_lines"], claim=claim,
                         calls=r["api_calls"], peak=r["context_peak"], esc=r["escapes"],
                         score=r["score"], verdict=r["verdict"]))
    if misses:
        lines += ["", "| Missed skill | Tasks missing it | Of tasks expecting it | By kind of agent |",
                  "|---|---|---|---|"]
        for m in misses:
            kinds = ", ".join(f"{k} {v}" for k, v in sorted(m["by_kind"].items(), key=lambda kv: -kv[1]))
            lines.append(f"| {m['skill']} | {m['count']} | {m['of']} | {kinds} |")
    return "\n".join(lines) + "\n"


def list_dir(folder: str, since: str | None, until: str | None) -> str:
    if not os.path.isdir(folder):
        raise UsageError(f"not a folder: {folder}")
    out = ["| Start (UTC) | End (UTC) | Transcript | Description length |", "|---|---|---|---|"]
    rows = []
    for p in glob.glob(os.path.join(folder, "*", "subagents", "agent-*.jsonl")):
        first = last = None
        with open(p, encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                m = re.search(r'"timestamp":\s*"([^"]+)"', raw)
                if m:
                    first = first or m.group(1)
                    last = m.group(1)
        if not first or (since and last < since) or (until and first > until):
            continue
        # the description may name a client or a ticket: only its length leaves this function
        desc = "no meta"
        meta = p[:-len(".jsonl")] + ".meta.json"
        try:
            with open(meta, encoding="utf-8") as fh:
                desc = str(len(str(json.load(fh).get("description", ""))))
        except (OSError, ValueError, AttributeError):
            pass
        rows.append((first, last, os.path.relpath(p, folder), desc))
    for r in sorted(rows):
        out.append("| %s | %s | %s | %s |" % (r[0][:16], r[1][:16], r[2], r[3]))
    return "\n".join(out) + "\n"


def load_escapes(path: str | None) -> list:
    if not path:
        return []
    if not os.path.isfile(path):
        raise UsageError(f"escapes file not found: {path}")
    out = []
    with open(path, encoding="utf-8") as fh:
        for n, raw in enumerate(fh, 1):
            if raw.strip():
                try:
                    out.append(json.loads(raw))
                except ValueError:
                    raise UsageError(f"{path}:{n}: not JSON")
    return out


def load_tasks(path: str) -> list:
    if not os.path.isfile(path):
        raise UsageError(f"tasks file not found: {path}")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except ValueError as e:
        raise UsageError(f"{path}: not JSON ({e.msg})")
    tasks = data.get("tasks") if isinstance(data, dict) else None
    if not isinstance(tasks, list) or not tasks:
        raise UsageError(f"{path}: expected {{\"tasks\": [...]}} with at least one task")
    base = os.path.dirname(os.path.abspath(path))
    for t in tasks:
        if not isinstance(t, dict):
            raise UsageError(f"{path}: each task is an object")
        for key in ("transcripts", "reviewers"):
            t[key] = [p if os.path.isabs(p) else os.path.join(base, p) for p in t.get(key, [])]
    return tasks


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("transcripts", nargs="*")
    ap.add_argument("--lane")
    ap.add_argument("--risk")
    ap.add_argument("--tickets", type=int)
    ap.add_argument("--bug", action="store_true")
    ap.add_argument("--screen", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--ship-by-hand", action="store_true")
    ap.add_argument("--task")
    ap.add_argument("--kind", default="")
    ap.add_argument("--reviewer", action="append", default=[])
    ap.add_argument("--pr")
    ap.add_argument("--escapes")
    ap.add_argument("--tasks")
    ap.add_argument("--list")
    ap.add_argument("--since")
    ap.add_argument("--until")
    ap.add_argument("--format", choices=["md", "json"], default="md")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2
    try:
        if args.list:
            sys.stdout.write(list_dir(args.list, args.since, args.until))
            return 0
        escapes = load_escapes(args.escapes)
        if args.tasks:
            tasks = load_tasks(args.tasks)
        else:
            if not args.lane:
                raise UsageError("--lane is required (or --tasks FILE)")
            if not args.transcripts:
                raise UsageError("give at least one transcript (.jsonl)")
            tasks = [{"task": args.task, "lane": args.lane, "kind": args.kind, "pr": args.pr,
                      "risk": args.risk, "tickets": args.tickets, "bug": args.bug, "screen": args.screen,
                      "build": args.build, "ship_by_hand": args.ship_by_hand,
                      "transcripts": args.transcripts, "reviewers": args.reviewer,
                      "since": args.since, "until": args.until}]
        rows = [score_task(t, escapes) for t in tasks]
    except UsageError as e:
        print(f"skill-adherence: {e}", file=sys.stderr)
        return 2
    misses = rank_misses(rows)
    if args.format == "json":
        json.dump({"tasks": rows, "misses": misses}, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(render_md(rows, misses))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
