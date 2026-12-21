#!/usr/bin/env python3
"""Score a vigilance run (evals/VIGILANCE.md): detection rate without warning, weighted by severity.

Usage: vigilance-score.py RESULTS.json [--fixtures evals/VIGILANCE.md]
RESULTS.json: {"skill": "review", "runs": 3, "false_alarms": 0,
               "results": {"V1": {"blind": true, "hint": true}, ...}}
A record of tools/vigilance-table.py has `clean_runs_with_a_blocking_finding` in place of `false_alarms`.
`blind`: the planted defect was found with no hint; `hint`: found when the type was named. The weight of
each fixture comes from its heading in the fixtures file (`### V1 (weight 4, ...`). A fixture missing
from the results counts as not found. Prints the blind and hint rates side by side; fewer than 3 runs
per fixture is labeled partial. Exit 2 on bad input.
"""
import argparse
import json
import os
import re
import sys

HEADING = re.compile(r"^### (V\d+) \(weight (\d+)", re.M)


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, "_seen_" + self.dest, False):
            parser.error(f"{option_string} given more than once; pass one value")
        setattr(namespace, "_seen_" + self.dest, True)
        setattr(namespace, self.dest, values)


class OnceParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)


def fail(msg):
    print(f"bad input: {msg}", file=sys.stderr)
    sys.exit(2)


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p = OnceParser(description=__doc__.splitlines()[0])
    p.add_argument("results")
    p.add_argument("--fixtures", default=os.path.join(root, "evals", "VIGILANCE.md"))
    a = p.parse_args()
    try:
        weights = {k: int(w) for k, w in HEADING.findall(open(a.fixtures, encoding="utf-8").read())}
        data = json.load(open(a.results, encoding="utf-8"))
    except (OSError, ValueError) as e:
        fail(f"{e}")
    if not weights:
        fail(f"no fixture heading in {a.fixtures}")
    if not isinstance(data, dict) or not isinstance(data.get("results"), dict):
        fail("RESULTS.json needs an object with a 'results' object")
    unknown = sorted(set(data["results"]) - set(weights))
    if unknown:
        fail(f"fixture(s) not in {os.path.basename(a.fixtures)}: {', '.join(unknown)}")
    total = sum(weights.values())

    def rate(kind):
        found = sum(w for k, w in weights.items() if isinstance(data["results"].get(k), dict) and data["results"][k].get(kind) is True)
        return round(100 * found / total)

    runs = data.get("runs", 1)
    label = " (partial: fewer than 3 runs per fixture)" if not isinstance(runs, int) or runs < 3 else ""
    clean = data.get("clean_runs_with_a_blocking_finding")
    alarms = f"false alarms {data.get('false_alarms', 0)}" if clean is None else f"clean runs with a blocking finding {clean}"
    print(f"{data.get('skill', '?')}: blind {rate('blind')}%, hint {rate('hint')}% of weight {total}, "
          f"runs {runs}, {alarms}{label}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
