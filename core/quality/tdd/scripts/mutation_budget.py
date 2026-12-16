#!/usr/bin/env python3
"""Estimate a mutation campaign and pick a strategy that fits the time budget.

worst case minutes = mutants * test_seconds / workers / 60

Strategy by ratio (worst case / budget):
  <= 1   full       run every mutant in scope
  <= 4   per-file   run file by file, highest-risk files first
  <= 20  two-phase  high-severity operators first, the rest on the worst files
  > 20   sampled    fixed random subset; size printed; record the seed

Usage:
  mutation_budget.py --mutants 480 --test-seconds 6 --budget-min 30 [--workers 2] [--files 5] [--json]
Exit 0 always on valid input (the decision is in the output), 2 on invalid input.
"""
import argparse
import json
import math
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


def plan(mutants, test_seconds, budget_min, workers=1, files=None):
    if mutants < 0 or test_seconds <= 0 or budget_min <= 0 or workers < 1:
        raise ValueError("mutants >= 0, test-seconds > 0, budget-min > 0, workers >= 1")
    worst = mutants * test_seconds / workers / 60.0
    ratio = worst / budget_min if budget_min else math.inf
    if ratio <= 1:
        strategy, note = "full", "run every mutant in scope"
    elif ratio <= 4:
        strategy, note = "per-file", "run file by file, highest-risk files first; stop at the budget and report the files not run"
    elif ratio <= 20:
        strategy, note = "two-phase", "phase 1: conditionals, boundaries, return values, removed calls; phase 2: other operators on the worst-scoring files"
    else:
        strategy, note = "sampled", "fixed random subset; record the seed; label the score as sampled"
    sample = None
    if strategy == "sampled":
        sample = max(1, int(budget_min * 60 * workers / test_seconds))
    out = {
        "mutants": mutants,
        "test_seconds": test_seconds,
        "workers": workers,
        "budget_min": budget_min,
        "worst_case_min": round(worst, 1),
        "ratio": round(ratio, 2),
        "strategy": strategy,
        "note": note,
        "timeout_seconds": round(max(test_seconds * 3, test_seconds + 5), 1),
    }
    if sample:
        out["sample_size"] = sample
    if files:
        out["mutants_per_file_avg"] = round(mutants / files, 1)
    return out


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mutants", type=int, required=True)
    p.add_argument("--test-seconds", type=float, required=True)
    p.add_argument("--budget-min", type=float, required=True)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--files", type=int)
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        r = plan(a.mutants, a.test_seconds, a.budget_min, a.workers, a.files)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"worst case: {r['worst_case_min']} min for {r['mutants']} mutants "
              f"({r['test_seconds']} s each, {r['workers']} worker(s)); budget {r['budget_min']} min; ratio {r['ratio']}")
        print(f"strategy: {r['strategy']}: {r['note']}")
        print(f"timeout per mutant: {r['timeout_seconds']} s")
        if "sample_size" in r:
            print(f"sample size: {r['sample_size']} mutants")
    return 0


if __name__ == "__main__":
    sys.exit(main())
