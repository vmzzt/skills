#!/usr/bin/env python3
"""Check an implementation plan written from references/plan-template.md.

Checks, per task (`### T<n>: title`): Files, Command, Done when, Hours (number, 0.5 steps),
Owner present, each once; Depends on only names existing tasks; no dependency cycle; no task id
used twice. Whole plan: no calendar
day planning ("day 1", "dia 2", "monday"...); every scenario id of the spec (`### S<n>:`) is served
by at least one task (`Scenarios:` line), when --spec is given.

Usage: check_plan.py plan.md [--spec spec.md] [--json]
Exit 0 when clean, 1 when there are problems, 2 on usage error.
"""
import argparse
import json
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

TASK_RE = re.compile(r"^###\s+(T\d+)\s*:\s*(.+)$")
SCEN_RE = re.compile(r"^###\s+(S\d+)\s*:")
FIELD_RE = re.compile(r"^(Scenarios|Files|Command|Expected|Done when|Hours|Waits on|Depends on|Owner)\s*:\s*(.*)$")
CALENDAR_RE = re.compile(
    r"\b(day|dia)\s*\d+\b|\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b"
    r"|\b(segunda|terça|terca|quarta|quinta|sexta)-feira\b|\b(sábado|sabado|domingo)s?\b",
    re.IGNORECASE)
REQUIRED = ["Files", "Command", "Done when", "Hours", "Owner"]


def parse_tasks(lines, dupes=None):
    tasks, cur, field = {}, None, None
    dupes = [] if dupes is None else dupes
    for line in lines:
        m = TASK_RE.match(line)
        if m:
            cur = m.group(1)
            if cur in tasks:
                dupes.append(f"{cur}: duplicate task id; every task needs its own id")
                cur = cur + "#dup"
            tasks[cur] = {"title": m.group(2).strip(), "fields": {}}
            field = None
            continue
        if line.startswith("## ") or (line.startswith("### ") and not TASK_RE.match(line)):
            cur, field = None, None
            continue
        if cur is None:
            continue
        fm = FIELD_RE.match(line.strip())
        if fm:
            field = fm.group(1)
            if field in tasks[cur]["fields"]:
                dupes.append(f"{cur}: duplicate field '{field}'")
            tasks[cur]["fields"][field] = fm.group(2).strip()
        elif field in ("Files",) and line.strip().startswith("-"):
            tasks[cur]["fields"][field] = (tasks[cur]["fields"].get(field, "") + " " + line.strip()).strip()
    return tasks


def find_cycle(graph):
    state = {}

    def visit(n, path):
        state[n] = 1
        for d in graph.get(n, []):
            if state.get(d) == 1:
                return path + [d]
            if state.get(d) is None:
                c = visit(d, path + [d])
                if c:
                    return c
        state[n] = 2
        return None

    for n in graph:
        if state.get(n) is None:
            c = visit(n, [n])
            if c:
                return c
    return None


def check(plan_text, spec_text=None):
    problems = []
    lines = plan_text.splitlines()
    tasks = parse_tasks(lines, problems)
    if not tasks:
        problems.append("no task found (expected headings like '### T1: title')")
    for i, line in enumerate(lines, 1):
        if CALENDAR_RE.search(line):
            problems.append(f"line {i}: calendar-day planning ('{line.strip()[:60]}'); use agent hours and dependencies")
    graph = {}
    for tid, t in tasks.items():
        f = t["fields"]
        for req in REQUIRED:
            if not f.get(req):
                problems.append(f"{tid}: missing '{req}'")
        hours = f.get("Hours", "")
        if hours:
            try:
                h = float(hours.split()[0].replace(",", "."))
                if h <= 0 or (h * 2) != int(h * 2):
                    problems.append(f"{tid}: Hours must be positive in 0.5 steps, got '{hours}'")
                if h > 8:
                    problems.append(f"{tid}: {h} h is more than one day of agent hours; split the task")
            except ValueError:
                problems.append(f"{tid}: Hours is not a number: '{hours}'")
        done = f.get("Done when", "").lower()
        if done and re.fullmatch(r"(implement|implementar|do|fazer|write|escrever)\b.*", done) and "test" not in done:
            problems.append(f"{tid}: 'Done when' is an action, not a checkable criterion")
        deps = [d for d in re.findall(r"T\d+", f.get("Depends on", ""))]
        for d in deps:
            if d not in tasks:
                problems.append(f"{tid}: depends on unknown task {d}")
        graph[tid] = deps
    cyc = find_cycle(graph)
    if cyc:
        problems.append("dependency cycle: " + " -> ".join(cyc))
    if spec_text is not None:
        scen = {m.group(1) for m in (SCEN_RE.match(l) for l in spec_text.splitlines()) if m}
        served = set()
        for t in tasks.values():
            served |= set(re.findall(r"S\d+", t["fields"].get("Scenarios", "")))
        for s in sorted(scen - served, key=lambda x: int(x[1:])):
            problems.append(f"scenario {s} of the spec is not served by any task")
        for s in sorted(served - scen, key=lambda x: int(x[1:])):
            problems.append(f"task cites scenario {s} that is not in the spec")
    return {"tasks": len(tasks), "problems": problems}


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("plan")
    p.add_argument("--spec")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        plan_text = open(a.plan, encoding="utf-8").read()
        spec_text = open(a.spec, encoding="utf-8").read() if a.spec else None
    except (OSError, UnicodeDecodeError) as e:
        print(f"error: {e} (save the file as UTF-8)" if isinstance(e, UnicodeDecodeError) else f"error: {e}", file=sys.stderr)
        return 2
    r = check(plan_text, spec_text)
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"tasks: {r['tasks']}")
        for pr in r["problems"]:
            print(f"PROBLEM: {pr}")
        print("OK" if not r["problems"] else f"{len(r['problems'])} problem(s)")
    return 0 if not r["problems"] else 1


if __name__ == "__main__":
    sys.exit(main())
