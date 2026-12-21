#!/usr/bin/env python3
"""Plan the security controls of a change: themes, ASVS 5.0 requirements at the level of the risk,
OWASP Top 10 (2025 and 2021) and CWE mapping, and the test that is born per theme.

The ASVS level follows the risk of deliver-task: R0 none, R1 level 1, R2 level 2, R3 level 3 (levels are
cumulative: level 2 includes level 1). Themes come from --themes, from --traits (the slow lane triggers of
the task), or both.

Usage:
  control_plan.py --risk R2 [--themes authz,input] [--traits auth,public-api,pii,upload,url-fetch,
                  parser,html,query,tokens,money,cookie-session,oauth,llm] [--controls controls.json] [--json]
  control_plan.py --list
Exit 0 with a plan, 2 on usage error (unknown risk, theme or trait, an option given twice, or a controls
file that is missing or incomplete).
"""
import argparse
import json
import os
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


THEME_KEYS = {"title": str, "asvs": dict, "top10_2025": list, "top10_2021": list, "cwe": list, "test": str}


def shape_error(data):
    """What a controls file lacks for this script to read it, or None."""
    if not isinstance(data, dict):
        return "is not a JSON object"
    for key in ("themes", "levels", "traits"):
        if not isinstance(data.get(key), dict):
            return f"has no object '{key}'"
    def strings(value):
        return isinstance(value, list) and all(isinstance(x, str) for x in value)

    for name, theme in data["themes"].items():
        for key, kind in THEME_KEYS.items():
            if not isinstance(theme, dict) or not isinstance(theme.get(key), kind):
                return f"theme '{name}' has no valid '{key}'"
        for key in ("top10_2025", "top10_2021", "cwe"):
            if not strings(theme[key]):
                return f"theme '{name}': '{key}' is not a list of strings"
        if not all(strings(ids) for ids in theme["asvs"].values()):
            return f"theme '{name}': 'asvs' is not lists of strings by level"
    for risk, level in data["levels"].items():
        if type(level) is not int or not 0 <= level <= 3:
            return f"level of '{risk}' is not 0, 1, 2 or 3"
    for name, themes in data["traits"].items():
        if not strings(themes) or any(t not in data["themes"] for t in themes):
            return f"trait '{name}' is not a list of known themes"
    return None


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, RecursionError) as e:
        raise SystemExit(f"control_plan: cannot read {path}: {e}")
    problem = shape_error(data)
    if problem:
        raise SystemExit(f"control_plan: {path}: {problem}")
    return data


def plan(data, risk, themes, traits):
    level = data["levels"][risk]
    chosen = []
    for t in traits:
        for th in data["traits"][t]:
            if th not in chosen:
                chosen.append(th)
    for th in themes:
        if th not in chosen:
            chosen.append(th)
    out = []
    for th in chosen:
        d = data["themes"][th]
        req = [r for lv in range(1, level + 1) for r in d["asvs"].get(str(lv), [])]
        out.append({"theme": th, "title": d["title"], "asvs_level": level, "asvs": req,
                    "top10_2025": [f"{x}:2025" for x in d["top10_2025"]],
                    "top10_2021": [f"{x}:2021" for x in d["top10_2021"]],
                    "cwe": d["cwe"], "test": d["test"], "see": d.get("see", "")})
    return {"risk": risk, "asvs_level": level, "plan": out}


def main(argv=None):
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--risk", action=Once)
    ap.add_argument("--themes", default="", action=Once)
    ap.add_argument("--traits", default="", action=Once)
    ap.add_argument("--controls", default=os.path.join(HERE, "controls.json"), action=Once)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(errors="backslashreplace")
    sys.stderr.reconfigure(errors="backslashreplace")
    try:
        data = load(a.controls)
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 2
    if a.list:
        print("themes: " + ", ".join(data["themes"]))
        print("traits: " + ", ".join(f"{k} ({'+'.join(v)})" for k, v in data["traits"].items()))
        return 0
    if a.risk not in data["levels"]:
        print(f"control_plan: --risk must be one of {', '.join(data['levels'])}", file=sys.stderr)
        return 2
    themes = [x.strip() for x in a.themes.split(",") if x.strip()]
    traits = [x.strip() for x in a.traits.split(",") if x.strip()]
    bad = [t for t in themes if t not in data["themes"]] + [t for t in traits if t not in data["traits"]]
    if bad:
        print(f"control_plan: unknown theme or trait: {', '.join(bad)} (see --list)", file=sys.stderr)
        return 2
    if not themes and not traits:
        print("control_plan: pass --themes or --traits (see --list)", file=sys.stderr)
        return 2
    r = plan(data, a.risk, themes, traits)
    if a.json:
        json.dump(r, sys.stdout, indent=2)
        print()
        return 0
    lv = r["asvs_level"]
    print(f"# Security controls: risk {r['risk']}, ASVS 5.0 level {lv if lv else 'none (no behavior change)'}")
    for p in r["plan"]:
        print(f"\n## {p['title']} ({p['theme']})")
        print(f"- ASVS: {', '.join(p['asvs']) if p['asvs'] else 'no requirement at this level; apply the controls of the skill anyway'}")
        print(f"- OWASP Top 10: {', '.join(p['top10_2025'])} (2021: {', '.join(p['top10_2021'])})")
        print(f"- CWE: {', '.join(p['cwe'])}")
        print(f"- Test that is born: {p['test']}")
        if p["see"]:
            print(f"- Read: {p['see']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
