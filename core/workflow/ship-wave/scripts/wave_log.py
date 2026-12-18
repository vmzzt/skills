#!/usr/bin/env python3
"""The wave log: one JSON line per ticket (level, roles and models per stage, account, cost, review
rounds, result). The defect escape report of incident-response reads it; keep it whole.

Record fields (references/log-format.md):
  date YYYY-MM-DD, ticket, pr (URL or null), merge_sha (or null), target (branch merged into, or null),
  level_triage and level_final (R0..R3), level_reason (required when level_final < level_triage),
  stages {stage: {role, tool, account, model, climb?: {reason}, strong_failures?}},
  review {type: agent|human|both, seats: [{seat, tool}], rounds, first_pass},
  cost ("n/d" or "<number> <unit>", never an estimate), merged_by (agent|person|null),
  post_deploy (green|red|none-listed|not-deployed), result (merged|waiting-human|needs-human|stopped|reopened)

Rules checked against the stage policy (roles.py tables):
  * a stage role is never below its policy cell; above it only one role, with climb.reason written
  * frontier only after strong failed twice (strong_failures >= 2) and only where the cell is strong
  * a stage whose cell is none or ci-only that ran an agent anyway counts as a climb (reason needed)
  * human-merge levels (R3): merged_by is person; an agent merge only into --integration, never --protected
  * agent review: as many seats as the policy; other-family required: a seat from a family other
    than the implement tool's, or review type both/human, or result needs-human
  * the log only grows: with --previous, every line of the previous log is still the same line

Usage:
  wave_log.py check LOG [--tables DIR] [--integration BRANCH] [--protected BRANCHES] [--previous OLD]
  wave_log.py append LOG --record FILE|- [--tables DIR] [--integration BRANCH] [--protected BRANCHES]
Exit 0 ok, 1 a record breaks a rule (each printed with its line), 2 usage error.
Standard library only. No network.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys

_spec = importlib.util.spec_from_file_location("roles", os.path.join(os.path.dirname(os.path.abspath(__file__)), "roles.py"))
roles = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(roles)

RESULTS = {"merged", "waiting-human", "needs-human", "stopped", "reopened"}
POST = {"green", "red", "none-listed", "not-deployed"}
REVIEW_TYPES = {"agent", "human", "both"}
COST = re.compile(r"n/d|\d+(\.\d+)? [a-z_]+")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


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
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)


def problems(rec, tools, stages, integration=None, protected=()):
    """Every rule the record breaks, as text. Empty list: the record is valid."""
    out = []
    if not isinstance(rec, dict):
        return ["record is not a JSON object"]
    for key in ("date", "ticket", "level_triage", "level_final", "stages", "review", "cost", "post_deploy", "result"):
        if key not in rec:
            out.append(f"missing field '{key}'")
    if out:
        return out
    if not DATE.fullmatch(str(rec["date"])):
        out.append(f"date '{rec['date']}' is not YYYY-MM-DD")
    lt, lf = rec["level_triage"], rec["level_final"]
    if lt not in roles.LEVELS or lf not in roles.LEVELS:
        return out + [f"levels must be R0..R3 (triage {lt}, final {lf})"]
    if roles.LEVELS.index(lf) < roles.LEVELS.index(lt) and not str(rec.get("level_reason", "")).strip():
        out.append(f"level lowered {lt} -> {lf} without level_reason (the owner's reason)")
    if rec["result"] not in RESULTS:
        out.append(f"result '{rec['result']}' not in {sorted(RESULTS)}")
    if rec["post_deploy"] not in POST:
        out.append(f"post_deploy '{rec['post_deploy']}' not in {sorted(POST)}")
    if not COST.fullmatch(str(rec["cost"])):
        out.append(f"cost '{rec['cost']}' must be n/d or '<number> <unit>' read from the runtime, never an estimate")
    if rec["result"] == "merged" and rec["post_deploy"] == "not-deployed" and not rec.get("deploy_note"):
        out.append("merged without a deploy check: post_deploy not-deployed needs deploy_note")
    i = roles.LEVELS.index(lf)

    st = rec["stages"]
    if not isinstance(st, dict):
        return out + ["stages is not an object"]
    for stage, info in st.items():
        if stage not in roles.STAGES:
            out.append(f"unknown stage '{stage}'")
            continue
        if not isinstance(info, dict) or "role" not in info:
            out.append(f"{stage}: needs at least a role")
            continue
        role, cell = info["role"], stages[stage][lf]
        if role not in roles.ORDER:
            out.append(f"{stage}: unknown role '{role}'")
            continue
        if role in ("mechanical", "standard", "strong", "frontier"):
            for k in ("tool", "model", "account"):
                if not str(info.get(k, "")).strip():
                    out.append(f"{stage}: field '{k}' missing (which tool, model and account did the step)")
            if info.get("tool") and info["tool"] not in tools:
                out.append(f"{stage}: tool '{info['tool']}' has no role table")
        gap = roles.ORDER[role] - roles.ORDER[cell]
        if gap < 0:
            out.append(f"{stage}: role {role} is below the policy cell {cell} at {lf}")
        elif gap > 0:
            reason = str((info.get("climb") or {}).get("reason", "")).strip()
            if not reason:
                out.append(f"{stage}: climbed {cell} -> {role} without climb.reason")
            if role == "frontier":
                if cell != "strong":
                    out.append(f"{stage}: frontier is more than one role above {cell}")
                if int(info.get("strong_failures", 0)) < 2:
                    out.append(f"{stage}: frontier needs strong_failures >= 2 on the same problem")
            elif gap > 1 and cell not in ("none", "ci-only"):
                out.append(f"{stage}: climbed {cell} -> {role}, more than one role")
    for stage in roles.STAGES:
        if stages[stage][lf] not in ("none", "ci-only") and stage not in st and rec["result"] == "merged":
            out.append(f"{stage}: policy asks for {stages[stage][lf]} at {lf} and the merged ticket has no record of it")

    rv = rec["review"]
    if not isinstance(rv, dict) or rv.get("type") not in REVIEW_TYPES:
        out.append(f"review.type must be one of {sorted(REVIEW_TYPES)}")
        return out
    if not isinstance(rv.get("rounds"), int) or rv["rounds"] < 0:
        out.append("review.rounds must be a whole number")
    if not isinstance(rv.get("first_pass"), bool):
        out.append("review.first_pass must be true or false")
    seats = rv.get("seats") or []
    if rv["type"] in ("agent", "both") and rec["result"] == "merged":
        want = stages["review-seats"][lf].split()
        got = [s.get("seat") for s in seats if isinstance(s, dict)]
        missing = [s for s in want if s not in got]
        if missing:
            out.append(f"review: seat(s) {' '.join(missing)} not filled at {lf}")
        author = (st.get("implement") or {}).get("tool")
        if stages["other-family"][lf] == "required" and rv["type"] == "agent" and author:
            fam = roles.family(stages, author)
            if not any(roles.family(stages, s.get("tool", "")) != fam for s in seats if isinstance(s, dict)):
                out.append(f"review: other-family required at {lf} and every seat is of the author's family ({fam})")

    merged_by, target = rec.get("merged_by"), rec.get("target")
    if rec["result"] == "merged":
        if merged_by not in ("agent", "person"):
            out.append("merged: merged_by must be agent or person")
        if not target:
            out.append("merged: target (the branch merged into) missing")
        if merged_by == "agent":
            if stages["human-merge"][lf] == "yes":
                out.append(f"merged by an agent at {lf}: a person merges this level")
            if target in protected:
                out.append(f"merged by an agent into protected branch '{target}'")
            elif integration and target != integration:
                out.append(f"merged by an agent into '{target}', not the integration branch '{integration}'")
    return out


def read_log(path):
    recs = []
    for n, line in enumerate(open(path, encoding="utf-8"), 1):
        if not line.strip():
            continue
        try:
            recs.append((n, line.rstrip("\n"), json.loads(line)))
        except json.JSONDecodeError as e:
            recs.append((n, line.rstrip("\n"), e))
    return recs


def main(argv=None):
    ap = OnceParser(description="Check or append the wave log.")
    ap.add_argument("command", choices=["check", "append"])
    ap.add_argument("log")
    ap.add_argument("--record")
    ap.add_argument("--tables")
    ap.add_argument("--integration")
    ap.add_argument("--protected", default="main,master,production")
    ap.add_argument("--previous")
    a = ap.parse_args(argv)
    protected = tuple(b for b in a.protected.split(",") if b)
    try:
        tools, stages = roles.load(a.tables or roles.default_tables())
    except FileNotFoundError as e:
        print(f"wave_log.py: table not found: {e}", file=sys.stderr)
        return 2
    except roles.Invalid as e:
        print(f"wave_log.py: invalid table: {e}", file=sys.stderr)
        return 1

    if a.command == "append":
        if not a.record:
            ap.error("append needs --record FILE (or - for stdin)")
        try:
            text = sys.stdin.read() if a.record == "-" else open(a.record, encoding="utf-8").read()
            rec = json.loads(text)
        except (OSError, json.JSONDecodeError) as e:
            print(f"wave_log.py: cannot read the record: {e}", file=sys.stderr)
            return 2
        bad = problems(rec, tools, stages, a.integration, protected)
        if bad:
            for b in bad:
                print(f"FAIL {rec.get('ticket', '?') if isinstance(rec, dict) else '?'}: {b}")
            print("wave_log: FAIL, nothing appended")
            return 1
        with open(a.log, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        print(f"wave_log: appended {rec['ticket']}")
        return 0

    if not os.path.isfile(a.log):
        print(f"wave_log.py: log not found: {a.log}", file=sys.stderr)
        return 2
    if a.record:
        ap.error("check takes no --record")
    fails = 0
    recs = read_log(a.log)
    for n, _, rec in recs:
        bad = [f"not JSON: {rec}"] if isinstance(rec, Exception) else problems(rec, tools, stages, a.integration, protected)
        for b in bad:
            ticket = rec.get("ticket", "?") if isinstance(rec, dict) else "?"
            print(f"FAIL line {n} ({ticket}): {b}")
            fails += 1
    if a.previous:
        if not os.path.isfile(a.previous):
            print(f"wave_log.py: previous log not found: {a.previous}", file=sys.stderr)
            return 2
        old = [line for _, line, _ in read_log(a.previous)]
        new = [line for _, line, _ in recs]
        if new[:len(old)] != old:
            print("FAIL the log was rewritten: a previous line changed or was removed (the log only grows)")
            fails += 1
    print(f"wave_log: {'ok' if not fails else f'FAIL {fails}'} ({len(recs)} line(s))")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
