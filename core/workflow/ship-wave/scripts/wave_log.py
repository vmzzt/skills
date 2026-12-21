#!/usr/bin/env python3
"""The wave log: one JSON line per ticket (level, roles and models per stage, account, cost, review
rounds, result). The defect escape report of incident-response reads it; keep it whole.

Record fields (references/log-format.md):
  date YYYY-MM-DD, ticket, pr (URL or null), merge_sha (or null), target (branch merged into, or null),
  level_triage, level_scan (risk_scan on the merged head) and level_final (R0..R3),
  owner_override {date, approval, text?} (required when level_final is below triage or scan; approval is the
  id of the Step 3 approval, found in the --approvals record with the same date; text is only a note),
  approval record lines: {id, date, ticket, from, to}
  policy (the hash roles.py printed: which tables answered),
  stages {stage: {role, tool, account, model, level?, climb?: {reason}, strong_failures?}},
  review {type: agent|human|both, seats: [{seat, tool}], rounds, first_pass},
  cost ("n/d" or "<number> <unit>", never an estimate), merged_by (agent|person|null),
  post_deploy (green|red|none-listed|not-deployed), result (merged|waiting-human|needs-human|stopped|reopened)

Rules checked against the stage policy (roles.py tables):
  * each stage is compared with the cell of the level in force when it ran (stage.level, default
    level_final); stage.level is self-declared, so it never goes below the floor: level_triage, or
    level_final when the owner lowered it with an override; review and security-review of a merged
    ticket must also meet the merge level
  * the merge level is the highest of triage, scan and final, unless the owner lowered it
    (owner_override); a lowered level without it fails; the override must name an approval id that
    exists in the approval record (--approvals, JSON Lines {id, date, ticket, from, to}) on the
    override's date, for this ticket and these levels (from: the highest of triage and scan; to: final).
    The record is read from the base (git show --base-ref:file, default origin/<--integration>, else
    origin/main), so a line written in the same change does not count; a --base-ref that is the head, or a
    record outside a git work tree, is exit 2 unless --no-base (no base exists; never in CI). append judges
    a line not committed yet, so there the head may be the tip of a remote branch (what is there was
    already merged). Free text, however long, is no
    approval, and without --approvals an override cannot be verified
  * a stage role is never below its policy cell; above it only one role, with climb.reason written
  * frontier only after strong failed twice (strong_failures >= 2) and only where the cell is strong
  * a stage whose cell is none or ci-only that ran an agent anyway counts as a climb (reason needed)
  * human-merge levels (R3): merged_by is person; an agent merge only into --integration, never --protected
  * agent review: every seat names a tool with a role table; the seats of the merge level filled (the
    security seat at R3); other-family required: a filled seat from a family other than the implement
    tool's, or review type both/human
  * more than --max-rounds review rounds (default 3) on an agent-reviewed merge fails: needs-human
  * a merged ticket with post_deploy red fails: it is reopened, with the fix-forward PR
  * level_scan is required unless the result is stopped, needs-human or waiting-human
  * append: the record's policy equals the hash of the tables in force; check: a line of an older
    policy hash is reported as "old policy" and not judged against today's tables
  * the log only grows: with --previous, every line of the previous log is still the same line

Usage:
  wave_log.py check LOG [--tables DIR] [--integration BRANCH] [--protected BRANCHES] [--previous OLD]
                       [--max-rounds N] [--same-family tool=family,...] [--approvals FILE]
                       [--base-ref REF] [--no-base]
  wave_log.py append LOG --record FILE|- [same options]
  --integration, --protected and --same-family come from the profile (branch.base, branch.protected,
  roles.same_family); without --integration an agent merge is checked only against --protected.
Exit 0 ok, 1 a record breaks a rule (each printed with its line), 2 usage error.
Standard library only. No network.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys

_spec = importlib.util.spec_from_file_location("roles", os.path.join(os.path.dirname(os.path.abspath(__file__)), "roles.py"))
roles = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(roles)

RESULTS = {"merged", "waiting-human", "needs-human", "stopped", "reopened"}
OPEN_RESULTS = ("waiting-human", "needs-human", "stopped")
# the only reasons a ticket may stay open; "needs rebase", "needs a test", "small decision", "backlog" are work
OPEN_CATEGORIES = ("hostile", "author-draft", "changes-direction", "unsafe-to-do", "external-dependency",
                   "owner-decision", "author-only-fact")
COST_DETAIL = ("input", "cache_read", "cache_write", "output", "reasoning")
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


def _lv(x):
    return roles.LEVELS.index(x) if x in roles.LEVELS else None


def _int(x):
    return x if isinstance(x, int) and not isinstance(x, bool) else None


def _git(folder, *args):
    try:
        return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True)
    except OSError as e:
        raise ValueError(f"git is not available ({e})")


def approvals_text(path, ref, no_base, appending=False):
    """The approval record as the BASE has it (git show REF:path), so an entry written in the change
    itself does not count; with no_base the file as it is. Raises ValueError (exit 2) otherwise."""
    if no_base:
        return open(path, encoding="utf-8").read()
    folder = os.path.dirname(os.path.abspath(path))
    while not os.path.isdir(folder):   # the first wave has no record yet, maybe not even its folder
        folder = os.path.dirname(folder)
    if _git(folder, "rev-parse", "--is-inside-work-tree").returncode != 0:
        raise ValueError("the approval record is not in a git work tree, so its base cannot be read; "
                         "give --no-base only when there is no base (never in CI)")
    if _git(folder, "rev-parse", "--verify", "--quiet", ref + "^{commit}").returncode != 0:
        raise ValueError(f"'{ref}' is not a commit here (shallow clone?); fetch the base branch or pass --base-ref")
    remote = _git(folder, "rev-parse", "--symbolic-full-name", ref).stdout.startswith("refs/remotes/")
    if (_git(folder, "rev-parse", ref + "^{commit}").stdout == _git(folder, "rev-parse", "HEAD").stdout
            and not (appending and remote)):
        raise ValueError(f"--base-ref '{ref}' is the head: an approval committed in the change would approve itself")
    shown = _git(folder, "show", f"{ref}:./{os.path.relpath(os.path.abspath(path), folder)}")
    return shown.stdout if shown.returncode == 0 else ""   # no record at the base: no approval counts


def load_approvals(path, ref="origin/main", no_base=False, appending=False):
    """List of {id, date, ticket, from, to} from a JSON Lines text; None when no file was given."""
    if not path:
        return None
    out = []
    for n, line in enumerate(approvals_text(path, ref, no_base, appending).split("\n"), 1):
        if not line.strip():
            continue
        try:
            a = json.loads(line)
        except json.JSONDecodeError as e:
            raise ValueError(f"{path} line {n}: not JSON: {e}")
        if (not isinstance(a, dict) or not str(a.get("id", "")).strip() or not DATE.fullmatch(str(a.get("date", "")))
                or not str(a.get("ticket", "")).strip() or _lv(a.get("from")) is None or _lv(a.get("to")) is None):
            raise ValueError(f"{path} line {n}: needs id, date YYYY-MM-DD, ticket, from and to (R0..R3)")
        out.append(a)
    return out


def override_problem(rec, approvals):
    """None when owner_override names a real Step 3 approval of THIS ticket and these levels; else why not."""
    o = rec.get("owner_override")
    if not isinstance(o, dict) or not DATE.fullmatch(str(o.get("date", ""))):
        return "owner_override missing or without a date"
    ref = str(o.get("approval", "")).strip()
    if not ref:
        return "owner_override has no approval id (free text is not an approval)"
    if approvals is None:
        return "owner_override cannot be verified without --approvals (the approval record of Step 3)"
    found = [a for a in approvals if str(a["id"]) == ref]
    if not found:
        return f"approval '{ref}' is not in the approval record at the base (committed before this change)"
    a = found[-1]
    if a["date"] != o["date"]:
        return f"approval '{ref}' is dated {a['date']}, the override says {o['date']}"
    if str(a["ticket"]) != str(rec.get("ticket")):
        return f"approval '{ref}' is for ticket {a['ticket']}, not {rec.get('ticket')}"
    frm = roles.LEVELS[max(_lv(rec["level_triage"]), _lv(rec.get("level_scan", rec["level_triage"])))]
    if a["from"] != frm or a["to"] != rec["level_final"]:
        return f"approval '{ref}' covers {a['from']} -> {a['to']}, the record lowers {frm} -> {rec['level_final']}"
    return None


def problems(rec, tools, stages, integration=None, protected=(), max_rounds=3, same_family=None, approvals=None):
    """Every rule the record breaks, as text. Empty list: the record is valid."""
    out = []
    if not isinstance(rec, dict):
        return ["record is not a JSON object"]
    for key in ("date", "ticket", "level_triage", "level_final", "stages", "review", "cost", "post_deploy", "result", "policy"):
        if key not in rec:
            out.append(f"missing field '{key}'")
    if out:
        return out
    if not DATE.fullmatch(str(rec["date"])):
        out.append(f"date '{rec['date']}' is not YYYY-MM-DD")
    if not re.fullmatch(r"[0-9a-f]{12}", str(rec["policy"])):
        out.append("policy must be the 12-character hash that roles.py printed (which tables answered)")
    if "level_scan" not in rec and rec["result"] not in ("stopped", "needs-human", "waiting-human"):
        out.append("missing field 'level_scan': risk_scan.py on the head is required before a merge or a reopen")
    lt, lf, ls = _lv(rec["level_triage"]), _lv(rec["level_final"]), _lv(rec.get("level_scan", rec["level_triage"]))
    if lt is None or lf is None or ls is None:
        return out + ["level_triage, level_scan and level_final must be R0..R3"]
    lowered = lf < max(lt, ls)
    why = override_problem(rec, approvals) if lowered else None
    if lowered and why:
        out.append(f"level lowered to {rec['level_final']} below triage {rec['level_triage']} or scan "
                   f"{rec.get('level_scan', rec['level_triage'])} without owner_override (date and the id of the Step 3 approval): {why}")
    merge_level = roles.LEVELS[lf if (lowered and not why) else max(lt, ls, lf)]
    floor = roles.LEVELS[lf if (lowered and not why) else lt]
    final = rec["level_final"]
    if rec["result"] not in RESULTS:
        out.append(f"result '{rec['result']}' not in {sorted(RESULTS)}")
    if rec["post_deploy"] not in POST:
        out.append(f"post_deploy '{rec['post_deploy']}' not in {sorted(POST)}")
    if not COST.fullmatch(str(rec["cost"])):
        out.append(f"cost '{rec['cost']}' must be n/d or '<number> <unit>' read from the runtime, never an estimate")
    merged = rec["result"] == "merged"
    if merged and rec["post_deploy"] == "not-deployed" and not rec.get("deploy_note"):
        out.append("merged without a deploy check: post_deploy not-deployed needs deploy_note")
    if merged and rec["post_deploy"] == "red":
        out.append("post_deploy red on a merged ticket: the result is reopened, with the fix-forward PR")

    if rec["result"] in OPEN_RESULTS:
        why_open = rec.get("open_reason")
        if not isinstance(why_open, dict):
            out.append(f"{rec['result']} needs open_reason {{category, evidence, unblock_attempt}}: a ticket stays open only for a reason of the closed list")
        else:
            if why_open.get("category") not in OPEN_CATEGORIES:
                out.append(f"open_reason.category '{why_open.get('category')}' is not on the closed list {list(OPEN_CATEGORIES)}: "
                           "rebase, tests, a small decision or backlog are work, not a reason")
            for key in ("evidence", "unblock_attempt"):
                if not isinstance(why_open.get(key), str) or len(why_open[key].strip()) < 10:
                    out.append(f"open_reason.{key} is empty: write what was seen and what was tried to unblock")
    detail = rec.get("cost_detail")
    if detail is not None:
        if not isinstance(detail, dict) or set(detail) - set(COST_DETAIL) or not all(
                v == "n/d" or (isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0) for v in detail.values()):
            out.append(f"cost_detail must be an object with keys from {list(COST_DETAIL)}, each a number or n/d read from the runtime")

    st = rec["stages"]
    if not isinstance(st, dict):
        return out + ["stages is not an object"]
    for stage, info in st.items():
        if stage not in roles.STAGES:
            out.append(f"unknown stage '{stage}'")
            continue
        if not isinstance(info, dict) or info.get("role") not in roles.ORDER:
            out.append(f"{stage}: needs a role of {', '.join(roles.ORDER)}")
            continue
        role = info["role"]
        ran_at = info.get("level", final)  # the level in force when the stage ran
        if _lv(ran_at) is None:
            out.append(f"{stage}: level '{ran_at}' must be R0..R3")
            continue
        if _lv(ran_at) < _lv(floor):
            out.append(f"{stage}: level {ran_at} is below the floor {floor} (triage, or the owner's lowered level): a stage cannot declare less")
            continue
        cell = stages[stage][ran_at]
        if role in ("mechanical", "standard", "strong", "frontier"):
            for k in ("tool", "model", "account"):
                if not str(info.get(k, "")).strip():
                    out.append(f"{stage}: field '{k}' missing (which tool, model and account did the step)")
            if info.get("tool") and info["tool"] not in tools:
                out.append(f"{stage}: tool '{info['tool']}' has no role table")
        gap = roles.ORDER[role] - roles.ORDER[cell]
        if gap < 0:
            out.append(f"{stage}: role {role} is below the policy cell {cell} at {ran_at}")
        elif gap > 0:
            climb = info.get("climb") if isinstance(info.get("climb"), dict) else {}
            if not str(climb.get("reason", "")).strip():
                out.append(f"{stage}: climbed {cell} -> {role} without climb.reason")
            if role == "frontier":
                if cell != "strong":
                    out.append(f"{stage}: frontier is more than one role above {cell}")
                if (_int(info.get("strong_failures")) or 0) < 2:
                    out.append(f"{stage}: frontier needs strong_failures >= 2 (a whole number) on the same problem")
            elif gap > 1 and cell not in ("none", "ci-only"):
                out.append(f"{stage}: climbed {cell} -> {role}, more than one role")
        # the gates judge the level the merge happens at: a review done at a lower level is void
        if merged and stage in ("review", "security-review") and roles.ORDER[role] < roles.ORDER[stages[stage][merge_level]]:
            out.append(f"{stage}: ran as {role} at {ran_at}; the merge is at {merge_level}, which asks for {stages[stage][merge_level]}")
    if merged:
        for stage in roles.STAGES:
            if stages[stage][merge_level] not in ("none", "ci-only") and stage not in st:
                out.append(f"{stage}: policy asks for {stages[stage][merge_level]} at {merge_level} and the merged ticket has no record of it")

    rv = rec["review"]
    if not isinstance(rv, dict) or rv.get("type") not in REVIEW_TYPES:
        return out + [f"review.type must be one of {sorted(REVIEW_TYPES)}"]
    rounds = _int(rv.get("rounds"))
    if rounds is None or rounds < 0:
        out.append("review.rounds must be a whole number")
    elif merged and rounds > max_rounds and rv["type"] == "agent":
        out.append(f"review.rounds {rounds} > {max_rounds}: after {max_rounds} re-gates the ticket is needs-human, never merged by the wave")
    if not isinstance(rv.get("first_pass"), bool):
        out.append("review.first_pass must be true or false")
    seats = rv.get("seats") if isinstance(rv.get("seats"), list) else None
    if seats is None:
        out.append("review.seats must be a list")
        seats = []
    if rv["type"] in ("agent", "both"):
        for i, s in enumerate(seats, 1):
            if not isinstance(s, dict) or s.get("seat") not in roles.SEATS:
                out.append(f"review seat {i}: seat must be one of {', '.join(sorted(roles.SEATS))}")
            elif s.get("tool") not in tools:
                out.append(f"review seat {i} ({s.get('seat')}): tool '{s.get('tool', '')}' missing or without a role table")
    if rv["type"] in ("agent", "both") and merged:
        got = [s.get("seat") for s in seats if isinstance(s, dict) and s.get("tool") in tools]
        missing = [s for s in stages["review-seats"][merge_level].split() if s not in got]
        if missing:
            out.append(f"review: seat(s) {' '.join(missing)} not filled at {merge_level}")
        if stages["other-family"][merge_level] == "required" and rv["type"] == "agent":
            author = (st.get("implement") or {}).get("tool") if isinstance(st.get("implement"), dict) else None
            if author not in tools:
                out.append(f"review: other-family required at {merge_level} and the implement stage names no tool")
            else:
                fam = roles.family(stages, author, same_family)
                if not any(roles.family(stages, s["tool"], same_family) != fam for s in seats
                           if isinstance(s, dict) and s.get("tool") in tools):
                    out.append(f"review: other-family required at {merge_level} and every seat is of the author's family ({fam})")

    merged_by, target = rec.get("merged_by"), rec.get("target")
    if merged:
        if merged_by not in ("agent", "person"):
            out.append("merged: merged_by must be agent or person")
        if not target:
            out.append("merged: target (the branch merged into) missing")
        if merged_by == "agent":
            if stages["human-merge"][merge_level] == "yes":
                out.append(f"merged by an agent at {merge_level}: a person merges this level")
            if target in protected:
                out.append(f"merged by an agent into protected branch '{target}'")
            elif integration and target != integration:
                out.append(f"merged by an agent into '{target}', not the integration branch '{integration}'")
    return out


def read_log(path):
    recs = []
    try:
        lines = open(path, encoding="utf-8").read().split("\n")
    except (OSError, UnicodeDecodeError) as e:
        raise SystemExit(f"wave_log.py: cannot read {path}: {e}")
    for n, line in enumerate(lines, 1):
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
    ap.add_argument("--max-rounds", type=int, default=3)
    ap.add_argument("--same-family")
    ap.add_argument("--approvals")
    ap.add_argument("--base-ref")
    ap.add_argument("--no-base", action="store_true")
    a = ap.parse_args(argv)
    protected = tuple(b for b in a.protected.split(",") if b)
    for name in (*protected, *([a.integration] if a.integration else [])):
        if re.search(r"[\s\[\]'\",]", name):  # a pasted YAML list matches no branch and protects nothing
            ap.error(f"'{name}' is not a branch name: --integration takes one name, --protected names "
                     "separated by commas with no space and no brackets (dev,main)")
    if a.max_rounds < 1:
        ap.error("--max-rounds must be 1 or more")
    same = {}
    for pair in (a.same_family or "").split(","):
        if pair:
            k, sep, v = pair.partition("=")
            if not sep or not k or not v:
                ap.error("--same-family takes tool=family pairs")
            same[k] = v
    try:
        approvals = load_approvals(a.approvals, a.base_ref or f"origin/{a.integration or 'main'}", a.no_base,
                                   a.command == "append")
    except (OSError, ValueError, UnicodeDecodeError) as e:
        print(f"wave_log.py: cannot read the approval record: {e}", file=sys.stderr)
        return 2
    try:
        folder = a.tables or roles.default_tables()
        tools, stages = roles.load(folder)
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
        except (OSError, ValueError) as e:
            print(f"wave_log.py: cannot read the record: {e}", file=sys.stderr)
            return 2
        bad = problems(rec, tools, stages, a.integration, protected, a.max_rounds, same, approvals)
        if isinstance(rec, dict) and rec.get("policy") != roles.policy_hash(tools, stages):
            bad.append(f"policy {rec.get('policy')!r} is not the hash of the tables in force ({roles.policy_hash(tools, stages)}): look the roles up again")
        if bad:
            for b in bad:
                print(f"FAIL {rec.get('ticket', '?') if isinstance(rec, dict) else '?'}: {b}")
            print("wave_log: FAIL, nothing appended")
            return 1
        try:
            os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
            with open(a.log, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        except OSError as e:
            print(f"wave_log.py: cannot write {a.log}: {e.strerror or e}", file=sys.stderr)
            return 2
        print(f"wave_log: appended {rec['ticket']}")
        return 0

    if not os.path.isfile(a.log):
        print(f"wave_log.py: log not found: {a.log}", file=sys.stderr)
        return 2
    if a.record:
        ap.error("check takes no --record")
    fails = 0
    recs = read_log(a.log)
    current = roles.policy_hash(tools, stages)
    old = 0
    for n, _, rec in recs:
        if isinstance(rec, dict) and re.fullmatch(r"[0-9a-f]{12}", str(rec.get("policy", ""))) and rec["policy"] != current:
            print(f"old policy line {n} ({rec.get('ticket', '?')}): policy {rec['policy']}, tables now {current}; "
                  "not judged against the current tables")
            old += 1
            continue
        bad = [f"not JSON: {rec}"] if isinstance(rec, Exception) else problems(rec, tools, stages, a.integration, protected, a.max_rounds, same, approvals)
        for b in bad:
            ticket = rec.get("ticket", "?") if isinstance(rec, dict) else "?"
            print(f"FAIL line {n} ({ticket}): {b}")
            fails += 1
    if a.previous:
        if not os.path.isfile(a.previous):
            print(f"wave_log.py: previous log not found: {a.previous}", file=sys.stderr)
            return 2
        before = [line for _, line, _ in read_log(a.previous)]
        new = [line for _, line, _ in recs]
        if new[:len(before)] != before:
            print("FAIL the log was rewritten: a previous line changed or was removed (the log only grows)")
            fails += 1
    print(f"wave_log: {'ok' if not fails else f'FAIL {fails}'} ({len(recs)} line(s), {old} of an old policy)")
    return 1 if fails else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            sys.exit(2)
        raise
