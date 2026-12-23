#!/usr/bin/env python3
"""Check a spec written with spec-bdd/references/spec-template.md.

Checks: every scenario has Given/When/Then, a Test with path::name and a layer, and a Finish line
(`FLn ...` or `none: reason`); every requirement of the matrix (REQ-1, REQ-2, ...) is covered by at
least one scenario; required sections exist and have content (an empty one says "None: why" or
"not applicable: why"); the error-state table
only calls network/408/429/5xx transient; one AC and one distinct test per business rule; no em dash.
The `External effect:` line under the title is due in every spec; with an effect, the writes table and its fields
table too (writes_table.py, references/writes-table.md).

A finish line names one step: `FLn step m` (or `steps m and k`), never a bare FL id; with
--finish-line, FLn must be a heading of that file and each step m within its steps, COUNTED from the
numbered list under the heading or the journey JSON of its Script line; '- Steps: n' must equal the count.

Usage: check_spec.py spec.md [--matrix requirements.md] [--finish-line finish-line.md] [--sections "A,B,..."]
                     [--base REV]
Exit 0 when ready for owner approval, 1 when something is wrong, 2 on a usage error, 3 when one question is
open: the spec has no `External effect:` line.
"""
import argparse
import importlib.util
import os
import re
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

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("writes_table", os.path.join(HERE, "writes_table.py"))
writes_table = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(writes_table)

SECTIONS = ["Scenarios", "Error states", "Changes per file", "Tests that are born", "Contract",
            "Env per environment", "Migration and data", "Rollout and rollback", "Observability",
            "Out of scope", "Decisions to confirm"]
TRANSIENT_OK = re.compile(r"\b(network|timeout de rede|408|429|5\d\d|5xx)\b", re.I)
RULE = re.compile(r"R-[a-z][a-z0-9]*(?:-[a-z0-9]+)*-[1-9][0-9]*")
RULE_REF = re.compile(r"(?<![\w-])R-[\w-]+")
NAMED_TEST = re.compile(r'([^\s<>]+?)::(.+?)\s+\(layer:\s*(unit|integration|e2e)\)')


def matrix_rules(matrix, errors):
    """Read only the Requirement cell. A quote or evidence can mention other rules."""
    rules = {}
    for row in matrix.splitlines():
        cells = re.split(r"(?<!\\)\|", row.strip().strip("|"))
        if len(cells) < 3 or not re.fullmatch(r"REQ-\d+", cells[0].strip()):
            continue
        req = cells[0].strip()
        for rule in RULE_REF.findall(cells[2]):
            if not RULE.fullmatch(rule):
                errors.append(f"{req}: invalid rule id {rule}")
            rules.setdefault(rule, set()).add(req)
    return rules


def check_ac(sid, ac, reqs, rules, seen, errors):
    if len(ac) != 1:
        errors.append(f"{sid}: expected exactly one AC")
        return
    parts = ac[0].split(maxsplit=1)
    if (len(parts) != 2 or not RULE.fullmatch(parts[0])
            or RULE_REF.search(parts[1]) or parts[1].startswith("<")):
        errors.append(f"{sid}: AC needs one rule id and its outcome")
        return
    rule = parts[0]
    if rule in seen:
        errors.append(f"{rule}: duplicate AC")
    seen.add(rule)
    if rules is not None:
        if rule not in rules:
            errors.append(f"{rule}: absent from the matrix")
        elif rules[rule] != set(reqs):
            errors.append(f"{rule}: expected {', '.join(sorted(rules[rule]))}")


FL_REF = re.compile(r"(FL\d+)[ \t]+steps?[ \t]+\d+(?:(?:[ \t]*,[ \t]*|[ \t]+and[ \t]+|[ \t]+to[ \t]+)\d+)*\b", re.I)


def finish_line_steps(text, folder="."):
    """{FLn: (steps, problem)} from the `## FLn` sections. The steps are COUNTED: the numbered list under
    the heading (`1. ...`), else the "steps" of a journey JSON named on its Script line (relative to the
    finish line file). The '- Steps: n' line must equal the count; a section whose steps cannot be
    counted is a problem, never trusted as declared."""
    import json
    out = {}
    parts = re.split(r"^(#{2,3}[ \t]+FL\d+\b.*)$", text, flags=re.M)
    for head, body in zip(parts[1::2], parts[2::2]):
        fid = re.search(r"FL\d+", head).group(0)
        m = re.search(r"^[ \t]*-?[ \t]*Steps:[ \t]*(\d+)\b", body, re.M)
        declared = int(m.group(1)) if m else None
        counted = len(re.findall(r"^[ \t]*\d+[.)][ \t]+\S", body, re.M)) or None
        sm = re.search(r"^[ \t]*-?[ \t]*Script:[ \t]*`?([^`\s]+\.json)`?", body, re.M)
        if counted is None and sm:
            try:
                data = json.load(open(os.path.join(folder, sm.group(1)), encoding="utf-8"))
                steps = data.get("steps") if isinstance(data, dict) else data
                counted = len(steps) if isinstance(steps, list) and steps else None
            except (OSError, ValueError):
                counted = None
        if declared is None:
            out[fid] = (None, f"{fid} has no 'Steps: n' line in the finish line file")
        elif counted is None:
            out[fid] = (None, f"the steps of {fid} cannot be counted: list them as a numbered list under its "
                              "heading (one line per step of the script), or name a journey JSON on its Script line")
        elif counted != declared:
            out[fid] = (None, f"{fid} declares 'Steps: {declared}' but {counted} steps are counted")
        else:
            out[fid] = (counted, None)
    return out


def check_tests(sid, body, has_ac, used_tests, errors, fl_ids=None):
    tests = re.findall(r"^[ \t]*Test:[ \t]*(.*)$", body, re.M)
    if not tests or not tests[0].strip() or tests[0].strip().startswith("<"):
        errors.append(f"{sid}: missing 'Test:' with path and name")
        return
    if has_ac and len(tests) != 1:
        errors.append(f"{sid}: AC needs exactly one test")
        return
    test = tests[0].strip()
    if not re.search(r"layer:\s*(unit|integration|e2e)", test):
        errors.append(f"{sid}: test without layer (unit | integration | e2e)")
    if not re.match(r"[^\s<>()]+::\s*[^\s<>(]", test):
        errors.append(f"{sid}: test needs path::name before the layer")
    fl = re.findall(r"^[ \t]*Finish line:[ \t]*(.*)$", body, re.M)
    m = FL_REF.match(fl[0].strip()) if fl else None
    if not fl or not (m or re.match(r"none:\s*\S.*$", fl[0].strip(), re.I)):
        errors.append(f"{sid}: 'Finish line: FLn step m' or 'Finish line: none: reason' missing")
    elif m and fl_ids is not None and m.group(1) not in fl_ids:
        errors.append(f"{sid}: finish line {m.group(1)} is not in the finish line file")
    elif m and fl_ids is not None:
        n, why = fl_ids[m.group(1)]
        for step in (int(x) for x in re.findall(r"\d+", m.group(0)[len(m.group(1)):])):
            if n is None:
                errors.append(f"{sid}: {why}")
                break
            if not 1 <= step <= n:
                errors.append(f"{sid}: {m.group(1)} step {step} does not exist ({m.group(1)} has steps 1 to {n})")
    if re.search(r"works correctly|should work", test, re.I):
        errors.append(f"{sid}: test name does not state the behavior")
    if not has_ac:
        return
    named = NAMED_TEST.fullmatch(test)
    if not named or not named[2].strip(" '\"") or named[2].startswith("<"):
        errors.append(f"{sid}: AC needs path::name (layer: unit | integration | e2e)")
        return
    if re.search(r"[,;]\s*[^\s]+::|\(layer:", named[2]):
        errors.append(f"{sid}: AC needs exactly one test")
        return
    key = (named[1], named[2].strip(" '\""))
    if key in used_tests:
        errors.append(f"{sid}: test already used by {used_tests[key]}")
    used_tests[key] = sid


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def main(argv=None):
    p = OnceParser()
    p.add_argument("spec")
    p.add_argument("--matrix")
    p.add_argument("--base", help="read the approval label of the profile as this revision has it, like check_matrix.py --base")
    p.add_argument("--sections", help="comma separated section names, in order")
    p.add_argument("--finish-line", help="finish line file: every FLn a scenario names must be a heading of it, every step within its Steps line")
    a = p.parse_args(argv)
    try:
        text = read(a.spec)
        mt = read(a.matrix) if a.matrix else None
        fl_ids = finish_line_steps(read(a.finish_line), os.path.dirname(os.path.abspath(a.finish_line))) if a.finish_line else None
    except (OSError, UnicodeDecodeError) as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2
    errors = []

    if "\u2014" in text:
        errors.append("em dash found")

    sections = [s.strip() for s in a.sections.split(",")] if a.sections else SECTIONS
    heads = [h.strip() for h in re.findall(r"^##\s+(.+)$", text, re.M)]
    for s in sections:
        if s not in heads:
            errors.append(f"section missing: ## {s}")
            continue
        m = re.search(r"^##[ \t]+" + re.escape(s) + r"[ \t]*\n(.*?)(?=^##[ \t]|\Z)", text, re.M | re.S)
        content = m.group(1).strip() if m else ""
        if not content:
            errors.append(f"section empty: ## {s} (write 'None: why' or 'not applicable: why')")
        elif re.fullmatch(r"(none|not applicable|n/a)\W*", content, re.I):
            errors.append(f"section ## {s}: '{content}' without one line why")

    rules = matrix_rules(mt, errors) if mt is not None else None
    seen_rules = set()
    used_tests = {}
    scen = {}
    for body in re.split(r"(?=^#{2,3}[ \t]+)", text, flags=re.M):
        title = body.partition("\n")[0]
        ac = re.findall(r"^[ \t]*AC:[ \t]*(.*)$", body, re.M)
        m = re.match(r"^###[ \t]+(S\d+)\b.*?\(([^)]*)\)\s*$", title)
        if not m:
            if ac:
                errors.append(f"{title}: AC without scenario and requirement")
            continue
        sid, reqs = m.group(1), re.findall(r"REQ-\d+", m.group(2))
        if sid in scen:
            errors.append(f"{sid}: duplicate scenario")
        scen[sid] = reqs
        for kw in ("Given", "When", "Then"):
            if not re.search(rf"^\s*{kw}\s+[^<\s]", body, re.M):
                errors.append(f"{sid}: missing '{kw}'")
        if ac:
            check_ac(sid, ac, reqs, rules, seen_rules, errors)
            if not re.search(r"^[ \t]*Story:[ \t]*[^<\s]", body, re.M):
                errors.append(f"{sid}: missing Story")
        check_tests(sid, body, bool(ac), used_tests, errors, fl_ids)
        if not reqs:
            errors.append(f"{sid}: no requirement id in the title, e.g. (REQ-1)")
    if not scen:
        errors.append("no scenarios found (### S1: title (REQ-1))")

    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.strip().startswith("|") and cells and cells[0].lower().startswith("transient"):
            if not TRANSIENT_OK.search(cells[0] + " " + (cells[1] if len(cells) > 1 else "")):
                errors.append(f"transient row not network/408/429/5xx: {cells[0]}")

    # prose too: "a 400 is transient" is the same mistake as a wrong table row
    for n, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("|"):
            continue
        if re.search(r"definitive|(not|never) transient|n[aã]o (é )?transit", line, re.I):
            continue
        if re.search(r"\btransient\b", line, re.I) and re.search(r"\b4(0[0-79]|1\d|2[0-8]|[3-9]\d)\b|\b4xx\b", line):
            errors.append(f"line {n}: a 4xx other than 408 or 429 called transient: {line.strip()[:80]}")

    if mt is not None:
        for rule in sorted(rules.keys() - seen_rules):
            errors.append(f"{rule}: missing AC")
        req_ids = sorted(set(re.findall(r"^\|\s*(REQ-\d+)\s*\|", mt, re.M)), key=lambda x: int(x[4:]))
        covered = {r for rs in scen.values() for r in rs}
        for r in req_ids:
            if r not in covered:
                errors.append(f"{r}: requirement without scenario")

    try:
        gaps, ask, note = writes_table.check(text, mt, sections[-1], a.base)
    except ValueError as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2
    errors += gaps
    if errors:
        print("spec NOT ready:")
        for e in errors:
            print(f"  - {e}")
    elif ask:
        print("spec NOT ready: one question is open")
    for line in ask:
        print(f"  {line}")
    if errors or ask:
        return 1 if errors else 3
    print(f"spec ready: {len(scen)} scenarios, all sections present")
    if note:
        print(note)
    return 0


if __name__ == "__main__":
    sys.exit(main())
