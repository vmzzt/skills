#!/usr/bin/env python3
"""Trigger eval for skill descriptions: does a cheap judge pick the right skill from the description?

For each evals/<skill>/cases.md of the chosen layer, reads the "Trigger" table:
  | F1 | "<request>" | fires `skill` |                          -> expected: this skill
  | N1 | "<request>" | does NOT fire; fires `other` |           -> expected: `other` (if it is in the layer)
  | N2 | "<request>" | does NOT fire |                          -> expected: anything except this skill
(Rows named D1 are read as F1, for private profiles written before the rename.)
Each case becomes one call to the model with the list of names and descriptions of the layer, asking
which single skill to use (or "none"). Prints accuracy per skill and the misses.

Usage:
  trigger-eval.py [--root <repo>] [--layer core] [--skills a,b] [--judge auto|jev|claude] [--model <id>]
                  [--jobs 3] [--timeout 120] [--runs 3] [--json out.json] [--dry-run] [--fingerprint]
                  [--listing FILE]
--listing FILE: the judge chooses from the list a session really shows (a transcript, or a file saved by
  `skill-listing.py check --save`): every name of that session, with a description only where the list has one.
  Without it the judge sees the descriptions of the layer and nothing else, which no session shows. The
  cases and the expected answers are the same, so the two numbers compare. A pick outside the layer is a
  miss and is counted by name. The list holds the names of your other skills: it goes only to the local
  judge, and the output and the record name them, so keep both out of a public repository.
--judge jev (used by `auto` only with the opt-in SKILLS_EXTERNAL_JUDGE=jev plus TYPESAFE_API_KEY; the key
  alone never enables it): one TypeSafe System One request per case,
  a Choice question whose options are the skill names with their descriptions, plus `none`. Jev is
  priced per input token and answers a typed choice, so it is the cheapest judge. Key from the
  environment only (load it with `set -a; . <file>; set +a`); never printed.
  `SKILLS_EXTERNAL_JUDGE=off` never calls the outside service: `auto` uses claude, `--judge jev` exits 2.
  Without the opt-in, `auto` uses claude (the local judge) even when a key is set.
--judge claude: the `mechanical` role of install/roles.claude-code.yaml through `claude -p` (fallback
  when there is no TypeSafe key, or to compare). --model overrides the model id of either judge.
--runs N calls every case N times (default 1). The record in evals/RESULTS.md is the AVERAGE of 3 runs
or more on the same state, never the best run: the per-skill hits are summed over the runs, and the
per-run totals are printed and kept in the JSON.
Exit 0 when the average accuracy is >= --min (default 0.98, the target of CONTRACT.md), 1 otherwise, 2 on
usage error (also when the `claude` CLI is needed and is not installed). An empty or unparsed judge reply is
a failure, never a pass; a reply is parsed only when the whole of it is one catalog name or none. A
skill without an F row or an N row is reported and fails the run (exit 1). The fingerprint is taken
before the catalog is read and again at the end: a tree that changed during the run exits 1 and
prints no result.

Noise and comparison: with --runs 2 or more, the output ends with the judge flip rate (share of cases
whose verdict changed between runs) and the per-skill band (best run minus worst run). `--compare
BASE.json CURRENT.json` (two --json records, no model call) compares each skill on the cases both hold:
a difference not larger than the wider band (floor 0.005) is `same`, never an improvement; a record
with one run has no band and gets no verdict. A regression beyond the band does not block (exit 0) and
asks for an issue. Run it once on the final candidate, on a cold start, never to chase a number.

Cost: one call per case, at most --jobs in parallel. The model runs with no tools, no MCP, no
settings hooks and a classifier system prompt, from a neutral working directory.
"""
import argparse
import collections
import concurrent.futures as cf
import glob
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jev  # noqa: E402
import eval_support as support  # noqa: E402
from markdown_fences import fenced_lines  # noqa: E402

# one reader of a session listing for both tools; the hyphen in the file name rules out a plain import
_spec = importlib.util.spec_from_file_location(
    "skill_listing", os.path.join(os.path.dirname(os.path.abspath(__file__)), "skill-listing.py"))
skill_listing = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(skill_listing)

ROW = re.compile(r'^\|\s*([DFN])(\d+)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*$')
SYSTEM = ("You route requests to skills. You receive a catalog of skills (name and description) and one "
          "request. Answer with exactly one skill name from the catalog, or the word none if no skill "
          "in the catalog fits. No other text.")


_SNAPSHOT = None  # path -> bytes (and glob -> file list) read once during a run: prompt, cases and
#                   fingerprint use the same files and the same bytes


def read_bytes(path):
    if _SNAPSHOT is None:
        return support.read_bytes(path)
    if path not in _SNAPSHOT:
        _SNAPSHOT[path] = support.read_bytes(path)
    return _SNAPSHOT[path]


def listing(pattern, recursive=False):
    """Files of a glob, read once during a run like their bytes: a file created or removed after the
    fingerprint never enters the catalog or the cases the judge sees."""
    if _SNAPSHOT is None:
        return sorted(glob.glob(pattern, recursive=recursive))
    key = ("glob", pattern)
    if key not in _SNAPSHOT:
        _SNAPSHOT[key] = sorted(glob.glob(pattern, recursive=recursive))
    return _SNAPSHOT[key]


def frontmatter(path):
    text = read_bytes(path).decode("utf-8")
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    if not m:
        return None, None
    fm = m.group(1)
    name = re.search(r"^name:\s*(\S+)", fm, re.M)
    desc = re.search(r"^description:\s*(>-?\s*\n((?:[ \t]+.*\n?)+)|(.+))", fm, re.M)
    if not name or not desc:
        return None, None
    if desc.group(2):
        d = " ".join(line.strip() for line in desc.group(2).splitlines())
    else:
        d = desc.group(3).strip()
    return name.group(1), d


def catalog(root, layer):
    skills = {}
    for p in listing(os.path.join(root, layer, "**", "SKILL.md"), recursive=True):
        n, d = frontmatter(p)
        if n:
            skills[n] = d
    return skills


def fingerprint(root, layer):
    """Short hash of what a run measures: every description of the layer and every cases.md. A record in
    evals/RESULTS.md is current only when its fingerprint equals this one."""
    h = hashlib.sha256()
    for n, d in sorted(catalog(root, layer).items()):
        h.update(f"{n}\0{d}\0".encode("utf-8"))
    for p in listing(os.path.join(root, "evals", "*", "cases.md")):
        h.update(os.path.relpath(p, root).encode("utf-8"))
        h.update(read_bytes(p))
    return h.hexdigest()[:12]


def cases(root, skill, names):
    path = os.path.join(root, "evals", skill, "cases.md")
    if path not in listing(os.path.join(root, "evals", "*", "cases.md")):
        return None
    out = []
    state = "prose"
    for line, state, _ in fenced_lines(read_bytes(path).decode("utf-8").splitlines()):
        if state != "prose":
            continue
        m = ROW.match(line)
        if not m:
            continue
        kind, num, request, expected = m.groups()
        request = request.strip()
        if request.startswith('"'):
            q = re.match(r'"(.*)"(.*)$', request)
            request = (q.group(1) + q.group(2)).strip() if q else request.strip('"')
        if kind in "DF":
            out.append({"id": f"F{num}", "request": request, "expect": skill, "mode": "exact"})
        else:
            alts = [a for a in re.findall(r"`([a-z0-9-]+)`", expected) if a in names and a != skill]
            if alts:
                out.append({"id": f"N{num}", "request": request, "expect": alts[0], "alts": alts,
                            "not": skill, "mode": "alt"})
            else:
                out.append({"id": f"N{num}", "request": request, "expect": f"not {skill}", "not": skill,
                            "mode": "not"})
    if state in ("open", "code"):
        raise support.InputError(f"{path}: unclosed code fence")
    return out


def load_listing(path):
    listing, _ = skill_listing.load(path)
    if listing is None:
        raise support.InputError(f"{path} shows no skill listing")
    return listing


def listing_record(listing, cat):
    """What a result has to say about the list it was measured on."""
    whole = {n for n, e in listing.entries.items() if skill_listing.state(e) == skill_listing.WHOLE}
    return {"sha256": hashlib.sha256(listing.text.encode("utf-8")).hexdigest()[:12], "names": len(listing.entries),
            "with_description": len(whole), "core_with_description": len(whole & set(cat)),
            "characters": len(listing.text)}


def ask(model, cat, request, timeout, listing=None):
    """One call: the name the judge picked. With a listing the judge reads its text byte for byte."""
    if listing is None:
        body, known = "\n".join(f"- {n}: {d}" for n, d in cat.items()), {n: n for n in cat}
    else:
        body, known = listing.text, {k.lower(): n for n, e in listing.entries.items() for k in (n, e.label)}
    prompt = ("Catalog:\n" + body + "\n\nRequest:\n" + request +
              "\n\nWhich single skill should handle this request? Answer with the name only, or none.")
    cmd = ["claude", "-p", "--model", model, "--setting-sources", "", "--tools", "",
           "--strict-mcp-config", "--no-session-persistence", "--system-prompt", SYSTEM]
    try:
        support.endpoint_override()
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout,
                           cwd=tempfile.gettempdir(),
                           env=dict(os.environ, GIT_CEILING_DIRECTORIES=tempfile.gettempdir()))
    except support.InputError as e:
        return f"ERROR:{e}"
    except (subprocess.TimeoutExpired, UnicodeError):
        return "ERROR:timeout or invalid UTF-8 reply"
    except OSError as e:
        return f"ERROR:cannot start claude: {e.strerror}"
    if r.returncode != 0:
        return f"ERROR:exit {r.returncode}"
    if not r.stdout.strip():
        return "ERROR:empty reply"
    # the whole reply must be one name (quotes, backticks, bold and a final period are tolerated): a
    # sentence that mentions skills ("do not use a, use b") is not a choice
    reply = re.sub(r"^[\s`*'\"]+|[\s`*'\".]+$", "", r.stdout).lower()
    if reply in known or reply == "none":
        return known.get(reply, reply)
    return "UNPARSED:" + r.stdout.strip()[:60]


def ask_jev(model, cat, request, timeout):
    criteria = dict(cat)
    criteria["none"] = "No skill in this list fits the request: it is out of scope of every skill above."
    q = {"skill": {"type": "choice", "criteria": criteria, "instructions": (
        "A person sent the request in `request` to a coding agent. Which single skill from the options "
        "should the agent use for this request? Pick the option whose description and trigger phrases "
        "fit the request best; pick none only when no option fits.")}}
    try:
        answers, _ = jev.ask({"request": request}, q, model=model, timeout=timeout, consent=True)
    except jev.JevError as e:
        return "ERROR:" + str(e)[:80]
    skill = answers.get("skill")
    got = skill.get("choice") if isinstance(skill, dict) else None
    return got if isinstance(got, str) and got in criteria else "UNPARSED:invalid choice"


def is_failure(got):
    """A call error, an empty reply or an unparsed reply names no skill: never a pass."""
    return not got or got.startswith("ERROR") or got.startswith("UNPARSED")


def print_picks_outside(results, cat, layer):
    """Which skills of the listing took a call away from the layer, or answered where none should."""
    picks = collections.Counter(r["got"] for r in results if not is_failure(r["got"]) and r["got"] not in (*cat, "none"))
    names = ", ".join(f"{name} {n}" for name, n in sorted(picks.items(), key=lambda x: (-x[1], x[0])))
    print(f"\nPicks outside the {layer}: {sum(picks.values())} of {len(results)}" + (f" ({names})" if names else ""))


def judge(case, got):
    if is_failure(got):
        return False
    if case["mode"] == "exact":
        return got == case["expect"]
    if case["mode"] == "alt":
        return got in case["alts"]
    # an answer outside the catalog names no skill: for "does not trigger" it counts as none
    return got != case["not"]


NOISE_FLOOR = 0.005  # a difference of half a point is never read as a change, even with a band of zero
UNKNOWN = "unknown (a record needs at least 2 runs for a noise band)"


def noise_stats(results):
    """Noise of one record, from its per-case results: per skill the mean rate and the band (best run
    minus worst run, as a rate; None with one run), the number of runs, and the flip rate (share of
    cases whose verdict changed between runs: the judge's own error, measured, not assumed)."""
    by_skill, by_case = {}, {}
    for r in results:
        by_skill.setdefault(r["skill"], {}).setdefault(r["run"], []).append(bool(r["ok"]))
        by_case.setdefault((r["skill"], r["id"]), set()).add(bool(r["ok"]))
    skills = {}
    for s, per in by_skill.items():
        rates = [sum(v) / len(v) for v in per.values()]
        skills[s] = {"rate": sum(sum(v) for v in per.values()) / sum(len(v) for v in per.values()),
                     "band": (max(rates) - min(rates)) if len(rates) > 1 else None}
    n_runs = len({r["run"] for r in results})
    flips = sum(len(v) > 1 for v in by_case.values())
    return {"runs": n_runs, "skills": skills,
            "flip_rate": (flips / len(by_case)) if n_runs > 1 and by_case else None}


def compare_runs(base, cur):
    """Per skill, base against current on the cases both records hold. A difference not larger than the
    wider noise band (and the floor) is `same`; with no band there is no verdict."""
    ids = {(r["skill"], r["id"]) for r in base} & {(r["skill"], r["id"]) for r in cur}
    b = [r for r in base if (r["skill"], r["id"]) in ids]
    c = [r for r in cur if (r["skill"], r["id"]) in ids]
    sb, sc = noise_stats(b)["skills"], noise_stats(c)["skills"]
    out = {}
    for s in sorted(set(sb) & set(sc)):
        delta = sc[s]["rate"] - sb[s]["rate"]
        bands = (sb[s]["band"], sc[s]["band"])
        if None in bands:
            verdict = UNKNOWN
        elif abs(delta) <= max(max(bands), NOISE_FLOOR):
            verdict = "same (inside the noise band)"
        else:
            verdict = "better" if delta > 0 else "worse"
        out[s] = {"base": sb[s]["rate"], "cur": sc[s]["rate"], "delta": delta,
                  "band": None if None in bands else max(max(bands), NOISE_FLOOR),
                  "cases": len({i for sk, i in ids if sk == s}), "verdict": verdict}
    return out


def load_results(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        res = data["results"]
        if not isinstance(res, list) or not all({"skill", "id", "run", "ok"} <= set(r) for r in res):
            raise ValueError("results rows need skill, id, run, ok")
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise support.InputError(f"cannot read a --json record from {path}: {e}")
    return res


def print_comparison(rows, regressions_only=False):
    print(f"{'skill':24s} {'base':>6s} {'now':>6s} {'delta':>7s} {'band':>6s}  verdict")
    worse = []
    for s, r in rows.items():
        band = "-" if r["band"] is None else f"{r['band']:.3f}"
        print(f"{s:24s} {r['base']:6.1%} {r['cur']:6.1%} {r['delta']:+7.1%} {band:>6s}  {r['verdict']}")
        if r["verdict"] == "worse":
            worse.append(s)
    if worse:
        print(f"\nRegression beyond the noise band in: {', '.join(worse)}. It does not block; open an issue "
              "with the skill, the case ids and both records.")
    return worse


def main(argv=None):
    try:
        return run(argv)
    except (support.InputError, OSError, UnicodeError) as e:
        print(f"trigger-eval: {e}", file=sys.stderr)
        return 2


def run(argv):
    global _SNAPSHOT
    _SNAPSHOT = None  # a new run never reuses the bytes of an earlier one
    ap = support.OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--layer", default="core")
    ap.add_argument("--skills", help="comma separated subset")
    ap.add_argument("--judge", choices=["auto", "jev", "claude"], default="auto",
                    help="auto: jev only with SKILLS_EXTERNAL_JUDGE=jev and a key, else claude")
    ap.add_argument("--model", help="model id; default: jev-latest (jev) or the mechanical role (claude)")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--min", type=float, default=0.98, help="minimum average accuracy (CONTRACT.md target)")
    ap.add_argument("--runs", type=int, default=1, help="call every case N times; the result is the average")
    ap.add_argument("--json")
    ap.add_argument("--listing", metavar="FILE", help="show the judge the skill listing of a session (local judge)")
    ap.add_argument("--compare", nargs=2, metavar=("BASE.json", "CURRENT.json"),
                    help="compare two --json records per skill against the noise band; calls nothing")
    ap.add_argument("--dry-run", action="store_true", help="list the cases, call nothing")
    ap.add_argument("--fingerprint", action="store_true",
                    help="print the fingerprint of the descriptions and cases and exit; calls nothing")
    a = ap.parse_args(argv)
    if a.compare:
        base, cur = (load_results(p) for p in a.compare)
        rows = compare_runs(base, cur)
        if not rows:
            raise support.InputError("the two records share no skill and case")
        print_comparison(rows)
        for name, res in zip(("base", "current"), (base, cur)):
            st = noise_stats(res)
            flip = "n/a (1 run)" if st["flip_rate"] is None else f"{st['flip_rate']:.1%}"
            print(f"{name}: {st['runs']} run(s), judge flip rate {flip}")
        return 0
    if a.judge == "auto":
        a.judge = "jev" if jev.auto_enabled() and not a.listing else "claude"
    if a.fingerprint:
        print(fingerprint(a.root, a.layer))
        return 0
    if a.judge == "jev" and a.listing:
        print("--listing holds the names of your other skills: it goes only to the local judge", file=sys.stderr)
        return 2
    if a.judge == "jev" and jev.disabled():
        print(f"--judge jev is off: {jev.OPT_OUT}=off forbids the outside service", file=sys.stderr)
        return 2
    if a.judge == "jev" and not jev.available():
        print(f"--judge jev needs {jev.ENV} in the environment", file=sys.stderr)
        return 2
    if a.runs < 1 or a.runs > 5:
        print("--runs must be between 1 and 5", file=sys.stderr)
        return 2
    if a.jobs < 1 or a.jobs > (8 if a.judge == "jev" else 3):
        print("--jobs must be between 1 and 3 for claude, 1 and 8 for jev (cost and rate limit)", file=sys.stderr)
        return 2
    _SNAPSHOT = {}  # every file is read once: the catalog, the cases and the fingerprint share its bytes
    fp_start = fingerprint(a.root, a.layer)  # the result is bound to the tree it read; checked again at the end
    cat = catalog(a.root, a.layer)
    if not cat:
        print(f"no skills under {a.root}/{a.layer}", file=sys.stderr)
        return 2
    wanted = [s for s in (a.skills.split(",") if a.skills else cat) if s]
    unknown = [s for s in wanted if s not in cat]
    if unknown:
        print(f"unknown skills: {', '.join(unknown)}", file=sys.stderr)
        return 2
    work, missing = [], []
    for s in wanted:
        cs = cases(a.root, s, set(cat))
        if cs is None or not any(c["id"].startswith("F") for c in cs) or not any(c["id"].startswith("N") for c in cs):
            missing.append(s)
            continue
        work += [(s, c) for c in cs]
    if missing:
        print(f"FAIL skills without F and N cases: {', '.join(missing)}", file=sys.stderr)
    if a.dry_run:
        for s, c in work:
            print(f"{s:24s} {c['id']:4s} expect {c['expect']:22s} | {c['request'][:70]}")
        print(f"{len(work)} cases; skills without F and N cases: {', '.join(missing) or 'none'}")
        return 1 if missing else 0
    if a.json:
        support.validate_output(a.json)
    if a.judge == "claude":
        support.endpoint_override()
    listing = load_listing(a.listing) if a.listing else None
    a.model = a.model or (jev.DEFAULT_MODEL if a.judge == "jev" else support.read_roles(a.root).get("mechanical"))
    if not a.model:
        raise support.InputError("no --model and no mechanical role in the role table")
    if a.judge == "claude" and not shutil.which("claude"):
        print("trigger-eval: the `claude` CLI is not installed or not on PATH; the claude judge needs it "
              "(install Claude Code, or use --judge jev with the opt-in)", file=sys.stderr)
        return 2
    results = []
    with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        fn = ask_jev if a.judge == "jev" else ask
        shown = [listing] if listing else []
        futs = {ex.submit(fn, a.model, cat, c["request"], a.timeout, *shown): (s, c, run)
                for run in range(1, a.runs + 1) for s, c in work}
        for f in cf.as_completed(futs):
            s, c, run = futs[f]
            got = f.result()
            results.append({"skill": s, **c, "run": run, "got": got, "ok": judge(c, got)})
    if not any(not is_failure(r["got"]) for r in results):
        raise support.InputError("no valid verdict; results were not written")
    per = {}
    for r in results:
        p = per.setdefault(r["skill"], [0, 0])
        p[0] += r["ok"]
        p[1] += 1
    print(f"{'skill':24s} acc")
    for s in wanted:
        if s in per:
            ok, n = per[s]
            print(f"{s:24s} {ok}/{n} {'' if ok == n else '<-'}")
    misses = sorted((r for r in results if not r["ok"]), key=lambda r: (r["skill"], r["id"]))
    if misses:
        print("\nMisses:")
        for r in misses:
            print(f"  {r['skill']} {r['id']} run {r['run']}: expected {r['expect']}, got {r['got']} | {r['request'][:90]}")
    if listing:
        print_picks_outside(results, cat, a.layer)
    _SNAPSHOT = None  # read the disk again: a tree that moved during the run publishes nothing
    if listing and load_listing(a.listing) != listing:
        print(f"trigger-eval: {a.listing} changed during the run; the result is not published: run again",
              file=sys.stderr)
        return 1
    fp_end = fingerprint(a.root, a.layer)
    if fp_end != fp_start:
        print(f"trigger-eval: descriptions or cases changed during the run ({fp_start} -> {fp_end}); "
              "the result belongs to no version and is not published: run again", file=sys.stderr)
        return 1
    total_ok = sum(r["ok"] for r in results)
    acc = total_ok / len(results) if results else 0.0
    errors = sum(is_failure(r["got"]) for r in results)
    per_run = [sum(r["ok"] for r in results if r["run"] == k) for k in range(1, a.runs + 1)]
    print(f"\nTOTAL {total_ok}/{len(results)} = {acc:.1%} over {a.runs} run(s) (per run: "
          f"{', '.join(str(x) for x in per_run)} of {len(work)}) | judge {a.judge} {a.model} | call errors {errors}"
          f" | skills without cases: {', '.join(missing) or 'none'} | fingerprint {fp_start}")
    shown_as = listing_record(listing, cat) if listing else {}
    if listing:
        print("listing {sha256}: {names} names, {with_description} with description, {core_with_description} of "
              "{total} {layer}, {characters} characters".format(**shown_as, total=len(cat), layer=a.layer))
    st = noise_stats(results)
    if st["flip_rate"] is not None:
        print(f"judge flip rate {st['flip_rate']:.1%} of cases changed verdict between runs; "
              f"widest skill band {max((v['band'] for v in st['skills'].values()), default=0):.1%}")
    if a.json:
        data = {"fingerprint": fp_start, "noise": {"flip_rate": st["flip_rate"], "floor": NOISE_FLOOR}, "judge": a.judge, "model": a.model, "runs": a.runs,
                "cases": len(work), "per_run": per_run, "accuracy": acc, "results": results}
        if listing:
            data["listing"] = shown_as
        support.write_output(a.json, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return 0 if acc >= a.min and not errors and not missing else 1


if __name__ == "__main__":
    sys.exit(main())
