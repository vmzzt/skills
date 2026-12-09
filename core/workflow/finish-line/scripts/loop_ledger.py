#!/usr/bin/env python3
"""Ledger for the finish-line loop: records rounds and decides whether to continue.

Usage:
  loop_ledger.py LEDGER init --max-rounds N --max-cost X [--cost-unit min|tokens|money] [--stuck-after 3]
  loop_ledger.py LEDGER record --build ID --result pass|fail --cost X [--signature TEXT] [--evidence PATH] [--note TEXT]
  loop_ledger.py LEDGER status [--json]

Exit codes of `status`: 0 CONTINUE, 10 PASS, 20 CEILING, 30 STUCK, 40 FLAKY.
"""
import argparse
import datetime as dt
import json
import os
import sys

CODES = {"CONTINUE": 0, "PASS": 10, "CEILING": 20, "STUCK": 30, "FLAKY": 40}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path, data):
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def decide(d):
    rounds = d["rounds"]
    spent = sum(r["cost"] for r in rounds)
    info = {"rounds": len(rounds), "max_rounds": d["max_rounds"], "cost": spent,
            "max_cost": d["max_cost"], "unit": d["cost_unit"]}
    if not rounds:
        return "CONTINUE", info, "no rounds yet"
    last = rounds[-1]
    same_build = [r for r in rounds if r["build"] == last["build"]]
    if {r["result"] for r in same_build} == {"pass", "fail"}:
        return "FLAKY", info, f"build {last['build']} both passed and failed"
    if last["result"] == "pass":
        return "PASS", info, f"passed on build {last['build']}"
    n = d["stuck_after"]
    tail = rounds[-n:]
    if len(tail) == n and all(r["result"] == "fail" for r in tail) \
            and len({r.get("signature", "") for r in tail}) == 1 and tail[0].get("signature"):
        return "STUCK", info, f"same failure {n} rounds in a row: {tail[0]['signature']}"
    if len(rounds) >= d["max_rounds"] or spent >= d["max_cost"]:
        return "CEILING", info, "max rounds or max cost reached"
    return "CONTINUE", info, f"last failure: {last.get('signature', '?')}"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("ledger")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init")
    i.add_argument("--max-rounds", type=int, required=True)
    i.add_argument("--max-cost", type=float, required=True)
    i.add_argument("--cost-unit", default="min")
    i.add_argument("--stuck-after", type=int, default=3)
    r = sub.add_parser("record")
    r.add_argument("--build", required=True)
    r.add_argument("--result", choices=["pass", "fail"], required=True)
    r.add_argument("--cost", type=float, required=True)
    r.add_argument("--signature", default="")
    r.add_argument("--evidence", default="")
    r.add_argument("--note", default="")
    s = sub.add_parser("status")
    s.add_argument("--json", action="store_true")
    a = p.parse_args(argv)

    if a.cmd == "init":
        if a.max_rounds < 1 or a.max_cost <= 0 or a.stuck_after < 2:
            print("bad input: --max-rounds >= 1, --max-cost > 0, --stuck-after >= 2", file=sys.stderr)
            return 2
        if os.path.exists(a.ledger):
            print(f"ledger exists: {a.ledger} (refusing to overwrite)", file=sys.stderr)
            return 2
        save(a.ledger, {"max_rounds": a.max_rounds, "max_cost": a.max_cost, "cost_unit": a.cost_unit,
                        "stuck_after": a.stuck_after, "rounds": []})
        print(f"ledger created: {a.max_rounds} rounds, {a.max_cost} {a.cost_unit}")
        return 0

    try:
        d = load(a.ledger)
    except (OSError, ValueError) as e:
        print(f"bad ledger: {e} (run init first)", file=sys.stderr)
        return 2
    if a.cmd == "record":
        if a.cost < 0:
            print("bad input: --cost must be >= 0; a ceiling that can be refunded is not a ceiling", file=sys.stderr)
            return 2
        if a.result == "fail" and not a.signature:
            print("a failing round needs --signature (first failing assertion)", file=sys.stderr)
            return 2
        d["rounds"].append({"n": len(d["rounds"]) + 1, "at": dt.datetime.now().isoformat(timespec="seconds"),
                            "build": a.build, "result": a.result, "cost": a.cost,
                            "signature": a.signature, "evidence": a.evidence, "note": a.note})
        save(a.ledger, d)
    decision, info, why = decide(d)
    if getattr(a, "json", False):
        print(json.dumps({"decision": decision, "why": why, **info}))
    else:
        print(f"{decision}: {why} | rounds {info['rounds']}/{info['max_rounds']}, "
              f"cost {info['cost']:g}/{info['max_cost']:g} {info['unit']}")
    return CODES[decision]


if __name__ == "__main__":
    sys.exit(main())
