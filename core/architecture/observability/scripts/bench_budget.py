#!/usr/bin/env python3
"""Performance gate: benchmark samples of declared hot paths against a P50/P95/P99 budget, on one head.

--results FILE  JSON written by the benchmark run of the head:
                {"head": "<sha>", "unit": "ms", "env": {"machine": "...", "runtime": "..."},
                 "paths": {"<hot path>": [<sample>, <sample>, ...]}}
                or, from hyperfine (--export-json), the same object with "hyperfine": <export> instead of
                "paths" (times in seconds, each command name is the path)
--budget FILE   JSON from the profile (performance.budget):
                {"unit": "ms", "warmup": 5, "min_runs": 30, "noise_pct": 10,
                 "paths": {"<hot path>": {"p50": 20, "p95": 40, "p99": 80}}}
--head SHA      the head the gate judges; results of another head are refused (same head as every gate)
--base-budget FILE  the budget as the base branch has it (git show <base>:<budget>). The budget file is
                in the repository, so a PR could loosen it: any loosening against the base fails
                (a higher percentile, a higher noise_pct, fewer min_runs, a changed warmup, a removed
                path, another unit). Loosening is its own change with the owner OK.
--base-ref REF  the comparison is the DEFAULT: without --base-budget the script reads the budget file
                from REF (default origin/main, the protected base) with git, so omitting the flag is not
                a way to pass a loosened budget. The base is matched by hot-path id, not by file name: a
                budget renamed or moved in the change is still compared with the one it replaces. A budget
                whose hot paths have no budget at REF (a new budget) is noted, not compared. A REF git
                cannot resolve (a shallow clone without the base), a REF that is the head itself, and a
                budget outside a git work tree are exit 2: never a silent skip.
--no-base       there is no base to compare with (a first budget, a lab run). The only way to skip the
                comparison; the profile and CI never pass it.

Rules:
  * the first `warmup` samples of each path are dropped; then at least `min_runs` must remain, and a
    P95 budget needs 20 samples, a P99 budget 100 (fewer samples cannot show that percentile)
  * percentiles by the nearest-rank method on the kept samples
  * noise: the kept samples split into 5 consecutive blocks; spread of the block medians over the
    overall median above `noise_pct` is UNSTABLE: the run proves nothing, fix the bench, never retry
    into green
  * a budget path with no samples is FAIL "not measured"; a measured value above its budget is FAIL

Output: one row per path and percentile, last line `bench: ok` or `bench: FAIL <n>`; when a run was
UNSTABLE a line `bench: UNSTABLE <k>` comes before it.
Exit 0 every path within budget, 1 a FAIL (UNSTABLE included), 2 usage error. The noisy-runner exit:
UNSTABLE is exit 1 and never a pass; fix the bench and rerun once on the same head. UNSTABLE twice on
the same head is a runner problem: stop and tell the owner (another runner class, a quieter machine);
never merge on it and never loosen noise_pct to pass. Standard library only. No network.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import subprocess
import sys

PCTS = ("p50", "p95", "p99")
NEED = {"p50": 1, "p95": 20, "p99": 100}
UNITS = {"ns": 1e-6, "us": 1e-3, "ms": 1.0, "s": 1000.0}
BLOCKS = 5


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
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)


class Usage(Exception):
    pass


def percentile(sorted_samples, pct):
    """Nearest-rank percentile: the smallest sample with at least pct percent of samples at or below it."""
    rank = max(1, math.ceil(pct / 100 * len(sorted_samples)))
    return sorted_samples[rank - 1]


def noise_pct(samples):
    size = len(samples) // BLOCKS
    if size < 1:
        return None
    medians = [statistics.median(samples[i * size:(i + 1) * size]) for i in range(BLOCKS)]
    center = statistics.median(samples)
    return (max(medians) - min(medians)) / center * 100 if center > 0 else None


def load_json(path, what):
    if not os.path.isfile(path):
        raise Usage(f"{what} not found: {path}")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise Usage(f"{what} is not JSON: {e}")


def samples_of(results, unit):
    """Return {path: [samples in the budget unit]}."""
    if "hyperfine" in results:
        out = {}
        hf = results["hyperfine"]
        for r in hf.get("results", []) if isinstance(hf, dict) else []:
            times = r.get("times") if isinstance(r, dict) else None
            if not isinstance(times, list) or not all(isinstance(t, (int, float)) and math.isfinite(t) for t in times):
                raise Usage("hyperfine export: each result needs 'times' as a list of numbers (run with --export-json)")
            out[str(r.get("command"))] = [float(t) * 1000.0 / UNITS[unit] for t in times]
        return out
    src = results.get("unit", unit)
    if src not in UNITS:
        raise Usage(f"results unit '{src}' not one of {', '.join(UNITS)}")
    paths = results.get("paths")
    if not isinstance(paths, dict):
        raise Usage("results need 'paths' (or 'hyperfine')")
    out = {}
    for name, xs in paths.items():
        if not isinstance(xs, list) or not all(isinstance(x, (int, float)) and math.isfinite(x) and x >= 0 for x in xs):
            raise Usage(f"results path '{name}': samples must be a list of finite numbers >= 0")
        out[name] = [x * UNITS[src] / UNITS[unit] for x in xs]
    return out


def gate(results, budget, head):
    if not isinstance(results, dict) or not isinstance(budget, dict):
        raise Usage("results and budget must be JSON objects")
    if results.get("head") != head:
        raise Usage(f"results were measured on head {results.get('head')!r}, not on {head!r}: measure this head")
    unit = budget.get("unit", "ms")
    if unit not in UNITS:
        raise Usage(f"budget unit '{unit}' not one of {', '.join(UNITS)}")
    warmup, min_runs, limit = budget.get("warmup", 5), budget.get("min_runs", 30), budget.get("noise_pct", 10)
    if not (isinstance(warmup, int) and isinstance(min_runs, int) and warmup >= 0 and min_runs >= 1):
        raise Usage("budget warmup must be a whole number >= 0 and min_runs >= 1")
    paths = budget.get("paths")
    if not isinstance(paths, dict) or not paths:
        raise Usage("budget needs 'paths' with at least one hot path")
    got = samples_of(results, unit)
    rows, fails = [], 0
    for name, limits in paths.items():
        if not isinstance(limits, dict) or not any(p in limits for p in PCTS):
            raise Usage(f"budget path '{name}' needs p50, p95 or p99")
        for p in PCTS:
            v = limits.get(p, 0)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
                raise Usage(f"budget {name}.{p} must be a finite number >= 0")
        xs = got.get(name, [])[warmup:]
        if not xs:
            rows.append(f"{name}: FAIL not measured (no samples after {warmup} warmup)")
            fails += 1
            continue
        if len(xs) < min_runs:
            rows.append(f"{name}: FAIL too few runs ({len(xs)} after warmup, min_runs {min_runs})")
            fails += 1
            continue
        spread = noise_pct(xs)
        if spread is not None and spread > limit:
            rows.append(f"{name}: FAIL UNSTABLE noise {spread:.1f}% > {limit}% (pin the machine, more warmup; never retry into green)")
            fails += 1
            continue
        ordered = sorted(xs)
        for p in PCTS:
            if p not in limits:
                continue
            if len(xs) < NEED[p]:
                rows.append(f"{name} {p}: FAIL too few samples for {p} ({len(xs)} < {NEED[p]})")
                fails += 1
                continue
            value = percentile(ordered, int(p[1:]))
            ok = value <= float(limits[p])
            fails += 0 if ok else 1
            rows.append(f"{name} {p}: {value:.3f} {unit} {'<=' if ok else '>'} {limits[p]} {'ok' if ok else 'FAIL over budget'}")
        rows.append(f"{name}: {len(xs)} samples, noise {spread:.1f}%" if spread is not None else f"{name}: {len(xs)} samples")
    return rows, fails


def loosened(base, new):
    """Rows where the budget of the change is looser than the budget of the base."""
    out = []
    if not isinstance(base, dict) or not isinstance(base.get("paths"), dict):
        raise Usage("base budget needs 'paths'")
    if new.get("unit", "ms") != base.get("unit", "ms"):
        out.append(f"unit changed {base.get('unit', 'ms')} -> {new.get('unit', 'ms')}")
    for key, default, worse in (("noise_pct", 10, lambda b, n: n > b), ("min_runs", 30, lambda b, n: n < b),
                                ("warmup", 5, lambda b, n: n != b)):
        b, n = base.get(key, default), new.get(key, default)
        if worse(b, n):
            out.append(f"{key} {b} -> {n}")
    for path, limits in base["paths"].items():
        if path not in (new.get("paths") or {}):
            out.append(f"path {path} removed")
            continue
        for p in PCTS:
            if p in limits and (p not in new["paths"][path] or float(new["paths"][path][p]) > float(limits[p])):
                out.append(f"{path} {p} {limits[p]} -> {new['paths'][path].get(p, 'removed')}")
    return out


def budget_shaped(d):
    return (isinstance(d, dict) and isinstance(d.get("paths"), dict) and d["paths"]
            and all(isinstance(v, dict) for v in d["paths"].values()))


def base_from_git(budget_path, ref, new):
    """([base budget dicts], [notes]). The bases are matched by hot-path id, never by file name: the
    budget of the same name at REF, and every budget-shaped JSON of REF that shares a hot path with the
    new budget or no longer exists in the work tree (moved or renamed)."""
    folder = os.path.dirname(os.path.abspath(budget_path))
    name = os.path.basename(budget_path)

    def git(*args):
        try:
            return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True)
        except OSError as e:
            raise Usage(f"cannot read the base budget: git is not available ({e}); pass --base-budget")

    top = git("rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise Usage("cannot compare with a base budget: the budget is not in a git work tree. Give "
                    "--base-budget FILE, or --no-base when there is no base (a first budget; never in CI)")
    top = top.stdout.strip()
    if git("rev-parse", "--verify", "--quiet", ref + "^{commit}").returncode != 0:
        raise Usage(f"cannot read the base budget: '{ref}' is not a commit here (shallow clone?); "
                    "fetch the base branch or pass --base-ref or --base-budget")
    if git("rev-parse", ref + "^{commit}").stdout == git("rev-parse", "HEAD").stdout:
        raise Usage(f"--base-ref '{ref}' is the head under gate: a change already committed would compare "
                    "with itself; name the protected base (origin/main)")
    bases = []
    shown = git("show", f"{ref}:./{name}")
    if shown.returncode == 0:
        try:
            bases.append(json.loads(shown.stdout))
        except json.JSONDecodeError as e:
            raise Usage(f"base budget at {ref} is not JSON: {e}")
    mine = set((new.get("paths") or {}).keys())
    for f in git("-C", top, "ls-tree", "-r", "--name-only", ref).stdout.splitlines():
        if not f.endswith(".json") or (shown.returncode == 0 and os.path.join(top, f) == os.path.abspath(budget_path)):
            continue
        blob = git("-C", top, "show", f"{ref}:{f}")
        if blob.returncode != 0 or len(blob.stdout) > 1_000_000:
            continue
        try:
            d = json.loads(blob.stdout)
        except json.JSONDecodeError:
            continue
        if budget_shaped(d) and d not in bases and (mine & set(d["paths"]) or not os.path.exists(os.path.join(top, f))):
            bases.append(d)
    if not bases:
        return [], [f"note: no base budget at {ref} for these hot paths ({name} is new in this change), nothing to compare"]
    return bases, []


def main(argv=None):
    ap = OnceParser(description="Check benchmark samples of the head against a P50/P95/P99 budget.")
    ap.add_argument("--results", required=True)
    ap.add_argument("--budget", required=True)
    ap.add_argument("--head", required=True)
    ap.add_argument("--base-budget")
    ap.add_argument("--base-ref", default="origin/main")
    ap.add_argument("--no-base", action="store_true")
    a = ap.parse_args(argv)
    try:
        budget = load_json(a.budget, "budget")
        rows, fails = gate(load_json(a.results, "results"), budget, a.head)
        bases, notes = [], []
        if a.base_budget:
            bases = [load_json(a.base_budget, "base budget")]
        elif a.no_base:
            notes = ["note: --no-base given, the budget is not compared with a base (never in CI)"]
        else:
            bases, notes = base_from_git(a.budget, a.base_ref, budget)
        rows.extend(notes)
        for base in bases:
            for row in loosened(base, budget):
                rows.append(f"FAIL budget loosened in this change: {row}")
                fails += 1
    except (Usage, TypeError, ValueError) as e:
        print(f"bench_budget.py: {e}", file=sys.stderr)
        return 2
    for r in rows:
        print(r)
    unstable = sum(1 for r in rows if "FAIL UNSTABLE" in r)
    if unstable:
        print(f"bench: UNSTABLE {unstable} (not a pass, never retried into green; twice on the same head is a "
              "runner problem: stop and tell the owner)")
    print("bench: ok" if not fails else f"bench: FAIL {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
