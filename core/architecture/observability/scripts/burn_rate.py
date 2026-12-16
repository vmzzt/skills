#!/usr/bin/env python3
"""Multiwindow, multi-burn-rate alert thresholds for an SLO (SRE Workbook, ch. 5).

Usage: burn_rate.py --slo 99.9 [--window-days 30]
Prints, for each policy row, the burn rate, the error-rate threshold to compare against
(burn_rate * (1 - SLO)), the long and short windows, and the budget consumed when it fires.
Default policy (30-day window): page 2% in 1h (short 5m), page 5% in 6h (short 30m),
ticket 10% in 3d (short 6h). Windows scale with --window-days.
Exit 2 on invalid input; 1 when a row needs an error rate of 100% or more (it can never fire: an
unreachable alert is not coverage); 0 otherwise.
"""
import argparse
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

POLICY = [  # (severity, budget fraction consumed, long window hours, short window minutes)
    ("page", 0.02, 1, 5),
    ("page", 0.05, 6, 30),
    ("ticket", 0.10, 72, 360),
]


def fmt_h(hours):
    return f"{hours:g}h" if hours < 48 else f"{hours / 24:g}d"


def main():
    p = OnceParser()
    p.add_argument("--slo", type=float, required=True, help="target in percent, e.g. 99.9")
    p.add_argument("--window-days", type=float, default=30)
    a = p.parse_args()
    if not 0 < a.slo < 100 or a.window_days <= 0:
        print("slo must be in (0,100) and window positive", file=sys.stderr)
        return 2
    budget = 1 - a.slo / 100
    window_h = a.window_days * 24
    scale = a.window_days / 30
    print(f"SLO {a.slo}% over {a.window_days:g}d -> error budget {budget:.6%} of events")
    print("severity  budget  burn   long   short  error-rate threshold")
    dead = []
    for sev, frac, long_h, short_m in POLICY:
        long_h2 = long_h * scale
        short_m2 = short_m * scale
        burn = frac * window_h / long_h2
        thr = burn * budget
        if thr >= 1:
            dead.append(f"{sev} {frac:.0%} in {fmt_h(long_h2)}")
            shown = f"UNREACHABLE ({thr:.0%} > 100%)"
        else:
            shown = f"{thr:.4%}"
        print(f"{sev:<9} {frac:>5.0%}  {burn:>5.1f}  {fmt_h(long_h2):>5}  {short_m2:>4g}m  {shown}")
    print("Fire when the error rate over BOTH the long and the short window exceeds the threshold.")
    if dead:
        print(f"FAIL: {', '.join(dead)} can never fire at SLO {a.slo}%: the error rate never exceeds 100%. "
              "Adjust the policy (smaller burn rate, longer window) or record that row as not covered.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
