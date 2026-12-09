#!/usr/bin/env python3
"""Reference class forecast of agent hours, clock hours and dates, from the history of the profile.

The history (`estimates.history` of the profile, a CSV kept outside the repository) holds one row per
closed delivery; `record_actual.py` appends it. Columns (header row required; unknown columns ignored):

  id            delivery id (card, PR or task)
  closed        ISO date the delivery closed
  class         reference class (references/estimation.md, section Classes)
  risk          R0, R1, R2 or R3
  estimate_h    hours the old method gave before the start (blank when none)
  agent_h       real agent hours: sum of the gaps between transcript events shorter than the idle cap,
                every agent (conductor and subagents) counted
  clock_h       real clock hours from start to merge or close
  human_wait_h  clock hours waiting on a person (OK, access, answer); blank = 0
  review_wait_h clock hours waiting on a review queue or CI; blank = 0
  files, lines  size of the diff (blank when unknown)
  factors       uncertainty factors that held, separated by ";" (references/estimation.md)
  p50_h, p80_h, p90_h   the forecast given at the start (filled by record_actual.py when known)

The items to estimate are a CSV with the columns id, class, risk, depends_on (ids separated by ";"),
factors ("name:probability" separated by ";"), estimate_h (optional, the old number) and title.

Modes:
  estimate.py ITEMS --history H [--agents N] [--start ISO] [--work-hours "Mon-Fri 09:00-18:00"]
                    [--time-zone ZONE] [--profile .agent/profile.md] [--runs 4000] [--seed 7]
  estimate.py --backtest --history H [--holdout 0.3] [--seed 7]
  estimate.py --classify ITEMS          (Jev of TypeSafe, key in TYPESAFE_API_KEY; prints the items
                                         CSV with class, risk and factors filled)

No network except --classify. Exit 0 ok, 1 backtest below target, 2 usage error.
"""
import argparse
import csv
import datetime as dt
import json
import math
import os
import random
import re
import sys
import urllib.error
import urllib.request

CLASSES = {
    "ui-tweak": "visual, text or layout change on existing screens; no new flow, no new data",
    "ui-flow": "new screen, dialog or user flow in the front end, wired to data that already exists",
    "backend-feature": "new behavior in a service, API, worker or CLI: new route, method, field or job",
    "security-boundary": "permission, isolation, authentication, secrets, sandbox, guard or audit trail",
    "bugfix": "defect with a known symptom in existing behavior; the fix is local",
    "release": "version bump, build, packaging, installer, deploy or publication of a release",
    "test-proof": "tests only: flaky test, load script, end to end proof, test harness",
    "integration": "external system, provider, account, API version or third-party tool",
    "review-round": "fixes of findings that a review, QA or a clicked test sent back on another change",
    "study": "investigation, estimate, design or document with no production code",
}
RISKS = ["R0", "R1", "R2", "R3"]
FACTORS = {
    "multi_repo": "the work changes two or more repositories or deployables",
    "human_wait": "a person must answer, approve, grant access or act before the work can finish",
    "unclear_scope": "the request leaves a decision open that changes what is built",
    "new_surface": "a new route, permission, integration, persisted field or privileged action appears",
    "flaky_area": "the area has unstable tests, timing or environment problems",
    "visual_proof": "the work is only accepted with a clicked or visual proof on a running build",
    "external_dependency": "a third-party service, provider, sandbox or account must work for the proof",
}
MIN_CLASS = 5        # rows a reference class needs before it is used alone
PRIOR = [0.5, 1.0, 2.0, 4.0, 8.0]   # agent hours when there is no history at all (wide on purpose)


def die(msg):
    print(f"estimate.py: {msg}", file=sys.stderr)
    sys.exit(2)


def num(v, default=None):
    v = (v or "").strip().replace(",", ".")
    if not v:
        return default
    try:
        return float(v)
    except ValueError:
        return default


def read_csv(path):
    if not os.path.isfile(path):
        die(f"file not found: {path}")
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in rows]


def load_history(path):
    out = []
    for r in read_csv(path):
        a = num(r.get("agent_h"))
        if a is None or a <= 0:
            continue
        r["_agent"] = a
        r["_clock"] = num(r.get("clock_h"), a)
        r["_human"] = num(r.get("human_wait_h"), 0.0)
        r["_review"] = num(r.get("review_wait_h"), 0.0)
        r["_est"] = num(r.get("estimate_h"))
        r["_factors"] = {x.strip() for x in (r.get("factors") or "").split(";") if x.strip()}
        out.append(r)
    return out


def quantile(vals, q):
    """Linear interpolation quantile of a non-empty list."""
    v = sorted(vals)
    if len(v) == 1:
        return v[0]
    pos = q * (len(v) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def reference(hist, cls, risk):
    """Rows of the reference class, falling back from (class, risk) to class, risk, then everything."""
    tries = [
        (f"class {cls} and {risk}", [r for r in hist if r.get("class") == cls and r.get("risk") == risk]),
        (f"class {cls}", [r for r in hist if r.get("class") == cls]),
        (f"risk {risk}", [r for r in hist if r.get("risk") == risk]),
        ("all history", hist),
    ]
    for name, rows in tries:
        if len(rows) >= MIN_CLASS:
            return name, rows
    return "prior (no calibration base)", []


def draws_for(rows, item_factors, est, rng, n):
    """n samples of agent hours for one item. Base: the reference rows (ratio to the old estimate when
    the item and enough rows carry one, else agent hours). A factor with probability p switches the
    draw, with probability p, to the rows that carried the factor (or the upper half when < 3)."""
    if not rows:
        lo = math.log(PRIOR[1])
        hi = math.log(PRIOR[4])
        mu, sd = (lo + hi) / 2, (hi - lo) / 2.56
        return [math.exp(rng.gauss(mu, sd)) for _ in range(n)]
    with_est = [r for r in rows if r["_est"]]
    use_ratio = est is not None and len(with_est) >= MIN_CLASS

    def value(r):
        return est * r["_agent"] / r["_est"] if use_ratio else r["_agent"]

    pool = [value(r) for r in (with_est if use_ratio else rows)]
    upper = [x for x in pool if x >= quantile(pool, 0.5)]
    per_factor = {}
    for f, p in item_factors.items():
        sub = [value(r) for r in (with_est if use_ratio else rows) if f in r["_factors"]]
        per_factor[f] = (p, sub if len(sub) >= 3 else upper)
    out = []
    for _ in range(n):
        src = pool
        for f, (p, sub) in per_factor.items():
            if rng.random() < p:
                src = sub
                break
        out.append(rng.choice(src))
    return out


def parse_factors(text):
    out = {}
    for part in (text or "").split(";"):
        part = part.strip()
        if not part:
            continue
        name, _, p = part.partition(":")
        out[name.strip()] = min(1.0, max(0.0, num(p, 1.0)))
    return out


def makespan(items, hours, agents):
    """List scheduling with dependencies on N agents: the earliest free agent takes the ready item
    with the longest remaining chain. Returns the finish time of the last item."""
    ids = [it["id"] for it in items]
    deps = {it["id"]: [d for d in it["_deps"] if d in hours] for it in items}
    tail = {}

    def chain(i, seen=()):
        if i in tail:
            return tail[i]
        if i in seen:
            die(f"dependency cycle at {i}")
        succ = [j for j in ids if i in deps[j]]
        tail[i] = hours[i] + max((chain(j, seen + (i,)) for j in succ), default=0.0)
        return tail[i]

    for i in ids:
        chain(i)
    done = {}
    free = [0.0] * max(1, agents)
    left = set(ids)
    while left:
        ready = [i for i in left if all(d in done for d in deps[i])]
        if not ready:
            die("dependency on an id that never becomes ready")
        i = max(ready, key=lambda x: (tail[x], x))
        k = min(range(len(free)), key=lambda x: free[x])
        start = max(free[k], max((done[d] for d in deps[i]), default=0.0))
        done[i] = start + hours[i]
        free[k] = done[i]
        left.remove(i)
    return max(done.values()) if done else 0.0


DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def parse_window(text):
    """'Mon-Fri 09:00-18:00', 'daily 08:00-20:00' or '' (all hours). Returns (days, start_h, end_h)."""
    text = (text or "").strip().lower()
    if not text:
        return set(range(7)), 0.0, 24.0
    m = re.match(r"(daily|[a-z]{3}(?:-[a-z]{3})?)\s+(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})$", text)
    if not m:
        die(f"work_hours not understood: {text!r} (use 'Mon-Fri 09:00-18:00' or 'daily 08:00-20:00')")
    d = m.group(1)
    if d == "daily":
        days = set(range(7))
    else:
        a, _, b = d.partition("-")
        if a not in DAYS or (b and b not in DAYS):
            die(f"day not understood in work_hours: {d}")
        ia, ib = DAYS.index(a), DAYS.index(b or a)
        days = {x % 7 for x in range(ia, ib + 1 if ib >= ia else ib + 8)}
    s = int(m.group(2)) + int(m.group(3)) / 60
    e = int(m.group(4)) + int(m.group(5)) / 60
    if e <= s:
        die("work_hours end must be after start")
    return days, s, e


def add_work_hours(start, hours, window):
    days, s, e = window
    t = start
    left = hours
    for _ in range(3660):
        day_start = t.replace(hour=0, minute=0, second=0, microsecond=0)
        ws = day_start + dt.timedelta(hours=s)
        we = day_start + dt.timedelta(hours=e)
        if t.weekday() in days and t < we:
            t = max(t, ws)
            room = (we - t).total_seconds() / 3600
            if left <= room:
                return t + dt.timedelta(hours=left)
            left -= room
        t = day_start + dt.timedelta(days=1)
    die("projected date is more than 10 years away")


def profile_value(path, key):
    """Value of a 'key:' line inside a top-level section of a YAML-like profile, e.g.
    profile_value(p, 'estimates.history'). Simple reader: no YAML dependency."""
    if not path or not os.path.isfile(path):
        return None
    sect, _, name = key.partition(".")
    cur = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            if re.match(r"^[A-Za-z_]+:\s*(#.*)?$", line):
                cur = line.split(":")[0]
                continue
            m = re.match(r"^\s+([A-Za-z_]+):\s*(.*?)\s*(#.*)?$", line)
            if m and cur == sect and m.group(1) == name:
                return m.group(2).strip().strip('"').strip("'")
    return None


def fmt(h):
    return f"{h:.1f}"


def run_estimate(a):
    hist_path = a.history or profile_value(a.profile, "estimates.history")
    hist_path = os.path.expanduser(hist_path) if hist_path else hist_path
    hist = load_history(hist_path) if hist_path else []
    if not hist_path:
        print("no calibration base: estimates.history is not set; prior only (wide)")
    items = read_csv(a.items)
    if not items:
        die("no items in the items file")
    seen = set()
    for it in items:
        if not it.get("id"):
            die("every item needs an id")
        if it["id"] in seen:
            die(f"duplicate item id {it['id']}")
        seen.add(it["id"])
        if it.get("class") and it["class"] not in CLASSES:
            die(f"unknown class {it['class']!r} for {it['id']} (classes: {', '.join(CLASSES)})")
        if it.get("risk") and it["risk"] not in RISKS:
            die(f"unknown risk {it['risk']!r} for {it['id']}")
        it["_deps"] = [d.strip() for d in (it.get("depends_on") or "").split(";") if d.strip()]
        for d in it["_deps"]:
            if d not in {x.get("id") for x in items}:
                die(f"{it['id']} depends on unknown id {d}")
    agents = a.agents or int(num(profile_value(a.profile, "limits.local_subagents"), 1) or 1)
    rng = random.Random(a.seed)
    samples, refs = {}, {}
    for it in items:
        name, rows = reference(hist, it.get("class", ""), it.get("risk", ""))
        refs[it["id"]] = (name, len(rows), rows)
        samples[it["id"]] = draws_for(rows, parse_factors(it.get("factors")), num(it.get("estimate_h")),
                                      rng, a.runs)
    print(f"Reference class forecast: {len(items)} items, history {len(hist)} rows, {agents} agent(s), "
          f"{a.runs} runs, seed {a.seed}")
    print("| item | class | risk | reference (n) | P50 | P80 | P90 |")
    print("|---|---|---|---|---|---|---|")
    for it in items:
        s = samples[it["id"]]
        name, n, _ = refs[it["id"]]
        print(f"| {it['id']} | {it.get('class') or '-'} | {it.get('risk') or '-'} | {name} ({n}) | "
              f"{fmt(quantile(s, .5))} | {fmt(quantile(s, .8))} | {fmt(quantile(s, .9))} |")
    totals, spans, clocks = [], [], []
    wait_rows = [r for r in hist]
    for k in range(a.runs):
        h = {it["id"]: samples[it["id"]][k] for it in items}
        totals.append(sum(h.values()))
        span = makespan(items, h, agents)
        spans.append(span)
        # waits on people and on the review queue: one draw per run from the history, scaled by items
        if wait_rows:
            w = sum(rng.choice(wait_rows)["_human"] + rng.choice(wait_rows)["_review"] for _ in items)
            clocks.append(span + w / max(1, agents))
        else:
            clocks.append(span)
    print("")
    print("| total | P50 | P80 | P90 |")
    print("|---|---|---|---|")
    print(f"| agent hours (sum, Monte Carlo) | {fmt(quantile(totals, .5))} | {fmt(quantile(totals, .8))} | "
          f"{fmt(quantile(totals, .9))} |")
    print(f"| critical path with {agents} agent(s) | {fmt(quantile(spans, .5))} | {fmt(quantile(spans, .8))} | "
          f"{fmt(quantile(spans, .9))} |")
    print(f"| clock hours (path plus waits on people and review) | {fmt(quantile(clocks, .5))} | "
          f"{fmt(quantile(clocks, .8))} | {fmt(quantile(clocks, .9))} |")
    p50 = quantile(spans, .5)
    stop = num(profile_value(a.profile, "estimates.deviation_stop"), 0.30)
    print(f"\nCheckpoint: at {fmt(p50 / 2)} agent hours on the critical path, compare done work with the plan; "
          f"deviation above {int(stop * 100)}%: stop and re-estimate.")
    thin = sorted({refs[i][0] for i in refs if refs[i][1] < MIN_CLASS or refs[i][0].startswith(("risk", "all"))})
    if thin:
        print("Thin reference: " + "; ".join(thin) + ". Record actuals with record_actual.py to grow it.")
    wh = a.work_hours if a.work_hours is not None else profile_value(a.profile, "output.work_hours")
    tz = a.time_zone or profile_value(a.profile, "output.time_zone") or ""
    if a.start or wh:
        try:
            from zoneinfo import ZoneInfo
            zone = ZoneInfo(tz) if tz else None
        except Exception:
            die(f"time zone not found: {tz}")
        start = dt.datetime.fromisoformat(a.start) if a.start else dt.datetime.now(zone)
        if start.tzinfo is None and zone:
            start = start.replace(tzinfo=zone)
        window = parse_window(wh)
        out = []
        for q in (.5, .8, .9):
            d = add_work_hours(start, quantile(clocks, q), window)
            out.append(f"P{int(q * 100)} {d.strftime('%Y-%m-%d %H:%M')}")
        print(f"Projected dates ({tz or 'local'}, window {wh or 'all hours'}): " + ", ".join(out))
    return 0


def run_backtest(a):
    hist = load_history(os.path.expanduser(a.history))
    if len(hist) < 10:
        die(f"backtest needs at least 10 rows with agent_h; found {len(hist)}")
    rng = random.Random(a.seed)
    rows = sorted(hist, key=lambda r: (r.get("closed") or "", r.get("id") or ""))
    # holdout: the most recent share (a forecast never sees the future)
    cut = int(round(len(rows) * (1 - a.holdout)))
    train, test = rows[:cut], rows[cut:]
    inside80, inside_band, errs_new, errs_old, n_old = 0, 0, [], [], 0
    for r in test:
        _, ref = reference(train, r.get("class", ""), r.get("risk", ""))
        s = draws_for(ref, {}, r["_est"], rng, 2000)
        p50, p80, p10 = quantile(s, .5), quantile(s, .8), quantile(s, .1)
        real = r["_agent"]
        inside80 += real <= p80
        inside_band += p10 <= real <= quantile(s, .9)
        errs_new.append(abs(p50 - real) / real)
        if r["_est"]:
            n_old += 1
            margin = {"R0": 0, "R1": .15, "R2": .30, "R3": .50}.get(r.get("risk"), 0)
            errs_old.append(abs(r["_est"] * (1 + margin) - real) / real)
    cov = inside80 / len(test)
    print(f"Backtest: train {len(train)} rows, holdout {len(test)} rows (most recent {int(a.holdout * 100)}%)")
    print(f"real <= P80: {inside80}/{len(test)} = {cov:.0%} (target about 80%)")
    print(f"real inside P10..P90: {inside_band}/{len(test)} = {inside_band / len(test):.0%} (target about 80%)")
    print(f"median relative error of P50: {quantile(errs_new, .5):.0%}")
    if n_old:
        print(f"median relative error of the old estimate with risk margin: {quantile(errs_old, .5):.0%} "
              f"(n={n_old})")
    else:
        print("old estimate: no row of the holdout carries estimate_h")
    return 0 if 0.70 <= cov <= 0.90 else 1


JEV_URL = "https://api.typesafe.ai/v1/systemone"


def jev(state, questions, timeout=90):
    key = os.environ.get("TYPESAFE_API_KEY")
    if not key:
        die("TYPESAFE_API_KEY is not set: classify with the rubric of references/estimation.md instead")
    body = json.dumps({"model": "jev-latest", "state": state, "questions": questions}).encode()
    last = ""
    for attempt in range(4):
        req = urllib.request.Request(JEV_URL, data=body, method="POST", headers={
            "Authorization": "Bearer " + key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode()).get("answers") or {}
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503, 504, 529):
                break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = f"network: {getattr(e, 'reason', e)}"
        import time
        time.sleep(2 ** attempt)
    die(f"Jev call failed ({last}); classify with the rubric of references/estimation.md")


def classify_one(it):
    """One Jev request: class (choice), risk (choice), each factor (noul). Returns the filled item."""
    text = (it.get("title") or "") + ("\n" + it["text"] if it.get("text") else "")
    state = {"task": text, "impact_map": it.get("impact") or ""}
    qs = {
        "class": {"type": "choice", "instructions": "Which kind of software work is the task in `task`? "
                  "Pick the closest kind by the main deliverable.", "criteria": CLASSES},
        "risk": {"type": "choice", "instructions": "Which risk class fits the effect of the change in `task` "
                 "and `impact_map`?", "criteria": {
                     "R0": "no behavior change: text, docs, comment, formatting, a config value",
                     "R1": "internal behavior, few callers, no contract, data or permission change",
                     "R2": "user-visible behavior, a contract between front and back or repos, a new route "
                           "or persisted field",
                     "R3": "money, auth, permission, tenant, secrets, signing or update channel, migration "
                           "of existing data, destructive operation, infrastructure that holds data"}},
    }
    for f, d in FACTORS.items():
        qs["f_" + f] = {"type": "noul", "instructions": f"Does this hold for the task in `task`: {d}?"}
    ans = jev(state, qs)
    out = dict(it)
    out["class"] = out.get("class") or (ans.get("class") or {}).get("choice", "")
    out["risk"] = out.get("risk") or (ans.get("risk") or {}).get("choice", "")
    fac = []
    for f in FACTORS:
        p = (ans.get("f_" + f) or {}).get("noul")
        if p is not None and p >= 0.2:
            fac.append(f"{f}:{p:.2f}")
    out["factors"] = out.get("factors") or ";".join(fac)
    return out


def run_classify(a):
    if not os.environ.get("TYPESAFE_API_KEY"):
        die("TYPESAFE_API_KEY is not set: classify with the rubric of references/estimation.md instead")
    items = read_csv(a.items)
    if not items:
        die("no items in the items file")
    cols = list(items[0].keys())
    for c in ("class", "risk", "factors"):
        if c not in cols:
            cols.append(c)
    w = csv.DictWriter(sys.stdout, fieldnames=[c for c in cols if not c.startswith("_")], extrasaction="ignore")
    w.writeheader()
    for it in items:
        w.writerow(classify_one(it))
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("items", nargs="?")
    p.add_argument("--history")
    p.add_argument("--profile", default=".agent/profile.md")
    p.add_argument("--agents", type=int)
    p.add_argument("--start")
    p.add_argument("--work-hours", dest="work_hours")
    p.add_argument("--time-zone", dest="time_zone")
    p.add_argument("--runs", type=int, default=4000)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--backtest", action="store_true")
    p.add_argument("--holdout", type=float, default=0.3)
    p.add_argument("--classify", action="store_true")
    try:
        a = p.parse_args()
    except SystemExit as e:
        sys.exit(2 if e.code else 0)
    if a.backtest:
        if not a.history:
            die("--backtest needs --history")
        if not 0.05 <= a.holdout <= 0.5:
            die("--holdout must be between 0.05 and 0.5")
        return run_backtest(a)
    if not a.items:
        die("missing ITEMS file (CSV with id, class, risk, depends_on, factors)")
    if a.classify:
        return run_classify(a)
    if a.runs < 100:
        die("--runs must be at least 100")
    return run_estimate(a)


if __name__ == "__main__":
    sys.exit(main())
