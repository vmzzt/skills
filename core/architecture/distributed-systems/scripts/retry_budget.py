#!/usr/bin/env python3
"""Worst-case time of a retry policy versus the caller deadline (deterministic).

Usage:
  retry_budget.py --attempts 4 --per-try-ms 800 --base-ms 100 --cap-ms 2000 --deadline-ms 5000
                  [--layers 1] [--sample SEED]
Worst case assumes every attempt times out and every sleep hits its cap (full jitter upper bound).
--layers N: nested retrying layers (client, SDK, gateway); calls downstream multiply.
--sample SEED prints one full-jitter schedule with a seeded RNG (for test fixtures).
Exit 1 when worst case exceeds the deadline or layers > 1. Exit 2 on a usage error: attempts, per-try,
deadline or layers below 1, or a negative base or cap.
"""
import argparse
import random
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


def main():
    p = OnceParser()
    p.add_argument("--attempts", type=int, required=True, help="total attempts including the first")
    p.add_argument("--per-try-ms", type=int, required=True)
    p.add_argument("--base-ms", type=int, required=True)
    p.add_argument("--cap-ms", type=int, required=True)
    p.add_argument("--deadline-ms", type=int, required=True)
    p.add_argument("--layers", type=int, default=1)
    p.add_argument("--sample", type=int)
    a = p.parse_args()
    bad = [f"--{k} must be >= {m}" for k, v, m in (
        ("attempts", a.attempts, 1), ("per-try-ms", a.per_try_ms, 1), ("base-ms", a.base_ms, 0),
        ("cap-ms", a.cap_ms, 0), ("deadline-ms", a.deadline_ms, 1), ("layers", a.layers, 1)) if v < m]
    if bad:
        print("retry_budget: " + "; ".join(bad) + " (a time is never negative)", file=sys.stderr)
        return 2
    sleeps = [min(a.cap_ms, a.base_ms * 2 ** i) for i in range(a.attempts - 1)]
    worst = a.attempts * a.per_try_ms + sum(sleeps)
    calls = a.attempts ** a.layers
    print(f"max sleeps (ms): {sleeps}")
    print(f"worst case one layer: {worst} ms (deadline {a.deadline_ms} ms)")
    print(f"downstream calls per request, {a.layers} layer(s): {calls}")
    if a.sample is not None:
        rng = random.Random(a.sample)
        print(f"sample schedule seed={a.sample}: {[round(rng.uniform(0, s)) for s in sleeps]}")
    ok = True
    if worst > a.deadline_ms:
        print("FAIL: retry policy exceeds the caller deadline; lower attempts, per-try timeout or cap")
        ok = False
    if a.layers > 1:
        print("FAIL: retries at more than one layer multiply load; keep retries in one layer")
        ok = False
    if ok:
        print("OK: policy fits the deadline")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
