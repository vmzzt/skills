#!/usr/bin/env python3
"""Ratchet gate: no quality metric may get worse than the recorded baseline, not even by 0.01.

Input files are the JSON written by metrics.py. Direction per metric: coverage_pct and
branch_coverage_pct are better when higher; every other metric (max_ccn, functions_over_ccn,
max_module_lines, modules_over_lines, duplication_pct, warnings) is better when lower.

Commands:
  check --baseline B --current C --base-baseline OLD | --introducing
      Fails when a metric of B is worse in C (max_ccn and max_module_lines only above limits.ccn and
      limits.module_lines: a maximum under its limit may rise), when a metric of B is missing from C (a measurement
      that stops is a regression), when the scope of C (root, ext, exclude) differs from B, when C
      was measured with a limit of B missing or looser (a count over a limit compares only under
      the same or a stricter limit), when a module of B is missing from C while its file is still
      in the tree or lost any of its fields, when a
      module already over a limit in B grows, or when a module under the limit (or new) goes over it.
      --base-baseline (required, except with --introducing): the baseline file of the target branch,
      the trusted one; C is also checked against it (metrics, limits and modules), and the check
      fails when B loosened any metric, limit, module or the scope against it, or added a metric or an
      over the limit module looser than C. --introducing: the change that adds the gate;
      fails unless B equals the measurement C, modules, limits and scope too (the baseline is what the code is today, never a target).
  init --current C --out B       Write the first baseline from a measurement. Refuses to overwrite.
  tighten --baseline B --current C
      Rewrite B keeping, per metric and per module, the better of B and C, and the scope of C. Never loosens. A metric
      measured in C and absent from B (branch coverage turned on, for example) is added at its value.

Every metric, limit and module value must be a finite number of 0 or more (a percent at most 100);
anything else (NaN, a string, a boolean) is a usage error, never a measurement.
Exit 0 when the gate holds (or the file was written), 1 on any regression, 2 on usage error.
"""
import argparse
import json
import math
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

HIGHER_IS_BETTER = {"coverage_pct", "branch_coverage_pct"}
CAP = {"max_ccn": "ccn", "max_module_lines": "module_lines"}      # a maximum fails only above this limit
MODULE_LIMIT = {"lines": "module_lines", "max_ccn": "ccn"}
LOOSENED = "FAIL: baseline loosened in this change"
ADDED_LOOSE = "FAIL: added to the baseline looser than the measurement; write it with `tighten`"


def die(msg):
    print(f"ratchet.py: {msg}", file=sys.stderr)
    sys.exit(2)


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        die(f"cannot read {path}: {e.strerror}")
    except ValueError as e:
        die(f"{path}: not JSON ({e})")
    if not isinstance(data, dict) or not isinstance(data.get("metrics"), dict):
        die(f"{path}: no 'metrics' object (write it with metrics.py)")
    data.setdefault("modules", {})
    data.setdefault("limits", {})
    scope = data.get("scope")
    if scope is not None and not (isinstance(scope, dict) and isinstance(scope.get("root"), str)):
        die(f"{path}: 'scope' must be an object with root, ext and exclude (write it with metrics.py)")
    if not isinstance(data["modules"], dict) or not isinstance(data["limits"], dict):
        die(f"{path}: 'modules' and 'limits' must be objects")
    for name, v in data["metrics"].items():
        number(path, f"metric {name}", v, 100 if name.endswith("_pct") else None)
    for name, v in data["limits"].items():
        number(path, f"limit {name}", v)
    for mod, vals in data["modules"].items():
        if not isinstance(vals, dict):
            die(f"{path}: module {mod} must be an object")
        for k, v in vals.items():
            number(path, f"module {mod} {k}", v)
    return data


def number(path, what, v, top=None):
    """A measurement is a finite number of 0 or more; NaN, text and booleans never compare as one."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 \
            or (top is not None and v > top):
        die(f"{path}: {what} = {v!r} is not a finite number" + (f" from 0 to {top}" if top else " of 0 or more"))


def worse(name, base, cur):
    return cur < base if name in HIGHER_IS_BETTER else cur > base


def better(name, a, b):
    return max(a, b) if name in HIGHER_IS_BETTER else min(a, b)


def compare(base, cur):
    rows, fails = [], 0
    for name in sorted(base["metrics"]):
        b = base["metrics"][name]
        if name not in cur["metrics"]:
            rows.append((name, b, "absent", "FAIL: metric no longer measured"))
            fails += 1
            continue
        c = cur["metrics"][name]
        cap = base["limits"].get(CAP.get(name))
        up = worse(name, b, c)
        bad = up and (cap is None or c > cap)
        fails += bad
        rows.append((name, b, c, "FAIL: worse" if bad else f"ok, under the limit {cap}" if up
                     else ("better" if c != b else "same")))
    if base.get("scope") is not None and cur.get("scope") != base.get("scope"):
        rows.append(("measurement scope", base.get("scope"), cur.get("scope"),
                     "FAIL: measurement scope changed (root, ext or exclude); measure the same tree"))
        fails += 1
    # a count over a limit is only comparable when the measurement used that limit or a stricter one
    for name in sorted(base["limits"]):
        b, c = base["limits"][name], cur["limits"].get(name)
        if c is None or c > b:
            rows.append((f"measurement limit {name}", b, c if c is not None else "absent",
                         "FAIL: measured with a looser or no limit; measure with the baseline limits"))
            fails += 1
    root = (cur.get("scope") or {}).get("root")
    for path in sorted(base["modules"]):
        if path in cur["modules"]:
            for key in sorted(base["modules"][path]):
                if key not in cur["modules"][path]:
                    rows.append((f"{path} {key}", base["modules"][path][key], "absent", "FAIL: metric no longer measured"
                                 + (" (metrics.py --run-lizard measures every module; a --lizard report with no row for it does not)"
                                    if key == "max_ccn" else "")))
                    fails += 1
        elif root is None or os.path.exists(os.path.join(root, path)):
            rows.append((f"{path}", "measured", "absent", "FAIL: module no longer measured"
                         + ("" if root else " (the measurement has no scope to show the file is gone)")))
            fails += 1
    limits = {key: base["limits"].get(name) for key, name in MODULE_LIMIT.items()}
    for path in sorted(cur["modules"]):
        for key, limit in limits.items():
            c = cur["modules"][path].get(key)
            if c is None or limit is None:
                continue
            b = base["modules"].get(path, {}).get(key)
            if b is not None and b > limit:
                if c > b:
                    rows.append((f"{path} {key}", b, c, f"FAIL: over the limit {limit} and grew"))
                    fails += 1
            elif c > limit:
                rows.append((f"{path} {key}", b if b is not None else "new", c, f"FAIL: crosses the limit {limit}"))
                fails += 1
    return rows, fails


def print_rows(rows):
    print("| metric | baseline | current | result |\n|---|---|---|---|")
    for r in rows:
        print("| " + " | ".join(str(x) for x in r) + " |")


def loosened(old, base, cur):
    """Rows where the baseline of the change (base) is looser than the one of the target (old)."""
    rows = []
    for name in sorted(set(old["metrics"]) | set(base["metrics"])):
        o, n, c = (d["metrics"].get(name) for d in (old, base, cur))
        if o is None:
            if c is not None and worse(name, c, n):
                rows.append((f"baseline {name}", c, n, ADDED_LOOSE))
        elif n is None or worse(name, o, n):
            rows.append((f"baseline {name}", o, n if n is not None else "removed", LOOSENED))
    for name in sorted(old["limits"]):
        o, n = old["limits"][name], base["limits"].get(name)
        if n is None or n > o:
            rows.append((f"baseline limit {name}", o, n if n is not None else "removed", LOOSENED))
    if old.get("scope") is not None and base.get("scope") != old["scope"]:
        rows.append(("baseline scope", old["scope"], base.get("scope") or "removed", LOOSENED))
    for path in sorted(set(old["modules"]) | set(base["modules"])):
        o, n, c = (d["modules"].get(path, {}) for d in (old, base, cur))
        for key in sorted(set(o) | set(n)):
            limit = base["limits"].get(MODULE_LIMIT.get(key))
            if key not in n:
                if key in c:                                # still measured: the entry was dropped by hand
                    rows.append((f"baseline {path} {key}", o[key], "removed", LOOSENED))
            elif key in o:
                if n[key] > o[key]:
                    rows.append((f"baseline {path} {key}", o[key], n[key], LOOSENED))
            # a new entry decides something only above the limit: there it is the ceiling of the next change
            elif limit is not None and n[key] > limit and n[key] > c.get(key, 0):
                rows.append((f"baseline {path} {key}", c.get(key, "absent"), n[key], ADDED_LOOSE))
    return rows


def check(a):
    if not a.base_baseline and not a.introducing:
        die("check needs --base-baseline (the baseline of the target branch); only --introducing runs without it")
    base, cur = load(a.baseline), load(a.current)
    rows, fails = compare(base, cur)
    if a.base_baseline:
        old = load(a.base_baseline)
        loose = loosened(old, base, cur)
        rows += loose
        fails += len(loose)
        # the trusted baseline of the target also judges the measurement: a baseline the change rewrote
        # cannot hide a regression (a module that grew, a metric that dropped)
        seen = {r[0] for r in rows if str(r[3]).startswith("FAIL")}
        for r in compare(old, cur)[0]:
            if str(r[3]).startswith("FAIL") and r[0] not in seen:
                rows.append((r[0], r[1], r[2], r[3] + " (against the target baseline)"))
                fails += 1
    if a.introducing and base["metrics"] != cur["metrics"]:
        diff = sorted(k for k in set(base["metrics"]) | set(cur["metrics"])
                      if base["metrics"].get(k) != cur["metrics"].get(k))
        rows.append(("baseline at introduction", "-", ", ".join(diff),
                     "FAIL: the first baseline must equal the measurement; targets come in later changes"))
        fails += 1
    if a.introducing:
        for part in ("modules", "limits", "scope"):
            if base.get(part) != cur.get(part):
                rows.append((f"baseline {part} at introduction", "-", "differs",
                             "FAIL: the first baseline must equal the measurement; targets come in later changes"))
                fails += 1
    print_rows(rows)
    print(f"ratchet: {'FAIL ' + str(fails) + ' regression(s)' if fails else 'ok, no metric got worse'}")
    return 1 if fails else 0


def init(a):
    if os.path.exists(a.out):
        die(f"{a.out} exists; use `tighten` to move it, never `init` over it")
    cur = load(a.current)
    write(a.out, cur)
    print(f"baseline written: {a.out} (" + " ".join(f"{k}={v}" for k, v in sorted(cur["metrics"].items())) + ")")
    return 0


def tighten(a):
    base, cur = load(a.baseline), load(a.current)
    rows, fails = compare(base, cur)
    if fails:
        print_rows([r for r in rows if r[3].startswith("FAIL")])
        print("ratchet: not tightened; the current measurement is worse than the baseline")
        return 1
    new = {"schema": 1, "limits": base["limits"], "metrics": {}, "modules": {}}
    scope = cur.get("scope") if cur.get("scope") is not None else base.get("scope")
    if scope is not None:                                # the next check compares the same tree
        new["scope"] = scope
    for name, b in base["metrics"].items():
        new["metrics"][name] = better(name, b, cur["metrics"][name])
    for path, vals in cur["modules"].items():
        old = base["modules"].get(path)
        new["modules"][path] = {k: (min(v, old[k]) if old and k in old else v) for k, v in vals.items()}
    added = sorted(k for k in cur["metrics"] if k not in base["metrics"])
    for name in added:                                   # a new measurement (branch coverage turned on) only adds a check
        new["metrics"][name] = cur["metrics"][name]
    changed = [f"{k}: {base['metrics'][k]} -> {v}" for k, v in sorted(new["metrics"].items())
               if k in base["metrics"] and v != base["metrics"][k]]
    changed += [f"{k}: added at {cur['metrics'][k]}" for k in added]
    write(a.baseline, new)
    print("tightened: " + ("; ".join(changed) if changed else "no metric moved (modules refreshed)"))
    return 0


def write(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")


def main():
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    c = sub.add_parser("check")
    c.add_argument("--baseline", required=True)
    c.add_argument("--current", required=True)
    c.add_argument("--base-baseline")
    c.add_argument("--introducing", action="store_true")
    i = sub.add_parser("init")
    i.add_argument("--current", required=True)
    i.add_argument("--out", required=True)
    t = sub.add_parser("tighten")
    t.add_argument("--baseline", required=True)
    t.add_argument("--current", required=True)
    a = ap.parse_args()
    if not a.cmd:
        die("a command is required: check, init or tighten (see --help)")
    return {"check": check, "init": init, "tighten": tighten}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
