#!/usr/bin/env python3
"""Check that a project profile only tightens the base profile (CONTRACT section 2).

Usage: profile-tighten.py BASE_PROFILE.md PROJECT_PROFILE.md
Each file is read for its first ```yaml block (a profile.md, or a CLAUDE.md or AGENTS.md with one).
A project file is not trusted: it may add human OK points, forbidden words, denied licenses and guards,
lower a cap and raise a minimum, but never the opposite. A field absent in the project profile
inherits the base. Fails (exit 1) and lists each field that loosens; exit 2 on bad input (file missing,
no yaml block, PyYAML not installed).
"""
import re
import sys

LISTS_ONLY_GROW = ("human_ok", "status.forbidden_words", "security.licenses.deny")
LISTS_ONLY_SHRINK = ("security.licenses.allow",)  # compared only when the base has a list
CAPS_ONLY_FALL = ("limits.local_subagents", "limits.remote_agents", "limits.background_jobs",
                  "limits.env_problem_cap_min", "limits.open_prs_max", "limits.base_drift_commits",
                  "limits.pr_wait_days", "limits.discovery_min", "limits.study_min", "finish_line.max_rounds")
FLOORS_ONLY_RISE = ("security.scorecard_min", "security.cooldown_days")
# field: the only value that is tighter than the other (the project may not move away from it)
GUARDS = {"commit.ai_marks": "forbidden", "pr.stacking": False, "pr.text_verifier": True,
          "knowledge.write": "ask", "pr.draft": "never"}


def load(path):
    try:
        import yaml
    except ImportError:
        print("bad input: PyYAML is required to read a profile", file=sys.stderr)
        sys.exit(2)
    try:
        text = open(path, encoding="utf-8").read()
    except OSError as e:
        print(f"bad input: cannot read {path}: {e.strerror}", file=sys.stderr)
        sys.exit(2)
    m = re.search(r"```yaml\n(.*?)\n```", text, re.S)
    if not m:
        print(f"bad input: {path} has no ```yaml block", file=sys.stderr)
        sys.exit(2)
    try:
        data = yaml.safe_load(m.group(1))
    except yaml.YAMLError as e:
        print(f"bad input: {path}: {' '.join(str(e).split())}", file=sys.stderr)
        sys.exit(2)
    if not isinstance(data, dict):
        print(f"bad input: {path}: the yaml block is not a mapping", file=sys.stderr)
        sys.exit(2)
    return data


def get(data, dotted):
    for part in dotted.split("."):
        if not isinstance(data, dict) or part not in data:
            return None
        data = data[part]
    return data


def loosened(base, project):
    out = []
    for key in LISTS_ONLY_GROW:
        b, p = get(base, key), get(project, key)
        if isinstance(b, list) and p is not None:
            missing = [x for x in b if x not in (p if isinstance(p, list) else [])]
            if missing:
                out.append(f"{key}: removes {', '.join(map(str, missing))} (a project may add, never remove)")
    for key in CAPS_ONLY_FALL:
        b, p = get(base, key), get(project, key)
        if isinstance(b, (int, float)) and not isinstance(b, bool) and p is not None:
            if not isinstance(p, (int, float)) or isinstance(p, bool) or p > b:
                out.append(f"{key}: {p!r} is above the base cap {b!r} (a project may lower it, never raise it)")
    for key in LISTS_ONLY_SHRINK:
        b, p = get(base, key), get(project, key)
        if isinstance(b, list) and b and p is not None:
            added = [x for x in (p if isinstance(p, list) else [p]) if x not in b]
            if added or not p:
                out.append(f"{key}: allows {', '.join(map(str, added)) or 'the defaults'} beyond the base list "
                           "(a project may remove, never add)")
    for key in FLOORS_ONLY_RISE:
        b, p = get(base, key), get(project, key)
        if isinstance(b, (int, float)) and not isinstance(b, bool) and p is not None:
            if not isinstance(p, (int, float)) or isinstance(p, bool) or p < b:
                out.append(f"{key}: {p!r} is below the base minimum {b!r} (a project may raise it, never lower it)")
    for key, tight in GUARDS.items():
        b, p = get(base, key), get(project, key)
        if b == tight and p is not None and p != tight:
            out.append(f"{key}: {p!r} switches a guard off (base is {tight!r}; only the owner changes it)")
    return out


def main(argv):
    if len(argv) != 3:
        print("usage: profile-tighten.py BASE_PROFILE.md PROJECT_PROFILE.md", file=sys.stderr)
        return 2
    problems = loosened(load(argv[1]), load(argv[2]))
    for line in problems:
        print(f"profile-tighten: {line}")
    if problems:
        return 1
    print("profile-tighten: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
