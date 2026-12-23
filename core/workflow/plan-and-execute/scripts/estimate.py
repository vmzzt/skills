#!/usr/bin/env python3
"""Reference class forecast of agent hours, clock hours and dates, from the history of the profile.

The history (`estimates.history` of the profile, a CSV kept outside the repository) holds one row per
closed delivery; `record_actual.py` appends it. Columns (header row required; unknown columns ignored):

  id            delivery id (card, PR or task)
  closed        ISO date the delivery closed
  class         reference class (references/estimation.md, section Classes)
  risk          R0, R1, R2 or R3
  estimate_h    hours the old method gave before the start (blank when none)
  active_h      hours in which at least one agent worked: the union of their intervals, measured by
                record_actual.py; quote.py dates come from it (blank in an old file: not used there)
  agent_h       real agent hours: sum of the gaps between transcript events shorter than the idle cap,
                every agent (conductor and subagents) counted
  clock_h       real clock hours from start to merge or close
  human_wait_h  hours waiting on a person (OK, access, answer), inside the work window; blank = not measured (0 here;
                quote.py asks for the wait instead)
  review_wait_h hours waiting on a review, inside the work window (and on the CI when ci_wait_h is absent);
                blank = not measured, as above
  ci_wait_h     hours waiting on the CI with no agent at work, at any hour (optional)
  files, lines  size of the diff (blank when unknown)
  factors       uncertainty factors that held, separated by ";" (references/estimation.md)
  p50_h, p80_h, p90_h   the forecast given at the start (filled by record_actual.py when known)

The items to estimate are a CSV with the columns id, class, risk, depends_on (ids separated by ";"),
factors ("name:probability" separated by ";"), estimate_h (optional, the old number), title, and for
the wave layer: wave (the wave or delivery the item ships in), owner_ok (count of owner OKs the item
waits on), clicked_test (count of clicked tests on a running build), modules (names separated by ";")
and size ("pr" or "wave").

Two calibration layers, both printed:
  PR layer    agent hours per PR-size item from `estimates.history` (active time in the transcripts).
              It sizes the work. It is never a duration: it leaves out build, suite, clicked test,
              review and waits.
  wave layer  clock hours per item measured on whole waves or deliveries, from the first commit to
              the merge and the clicked test (`estimates.wave_history`). Dates come only from here.

Wave history (`estimates.wave_history`, CSV outside the repository, header required):
  id            wave or block id
  closed        ISO date the wave (or the last wave of the block) closed
  waves         waves in the row (a block of waves = one row); blank = 1
  items         PR-size items the row delivered
  agents        writers that ran in parallel during the row; blank = 1
  clock_h       clock hours from the first commit to the merge and the clicked test
  owner_oks, clicked_tests   counts inside the row; blank = 0
  human_wait_h, test_wait_h  measured waits on owner OKs and on clicked tests; blank = not measured
  agent_h       active agent hours of the same work (optional; the backtest shows how far it is
                from the clock)
  clock         "wall" (every hour of the day, default) or "window" (only output.work_hours)

No network except --classify. Exit 0 ok, 1 backtest outside target, 2 usage error.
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
MIN_WAVE = 3         # wave units the similar set needs before it is used alone
WAIT_OK_H = 7.0      # default clock hours per owner OK when the wave history measured none
WAIT_CLICKED_H = 2.0  # default clock hours per clicked test when the wave history measured none
SANITY = 0.5         # a total under this share of the similar waves of the history prints ALERTA
WAVE_WORDS = re.compile(r"\b(onda|ondas|wave|waves|entrega inteira|whole delivery)\b", re.I)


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
        try:
            rows = list(csv.DictReader(f))
        except (UnicodeDecodeError, csv.Error) as e:
            die(f"{path} is not a UTF-8 CSV: {e}")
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


YES = ("true", "yes", "on")


def profile_value(path, key):
    """Value of a key inside a top-level section of a YAML-like profile, in block style or in one line
    (`output: {projected_dates: true}`), e.g. profile_value(p, 'estimates.history'). Simple reader: no
    YAML dependency."""
    if not path or not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        try:
            return text_value(f.read(), key)
        except UnicodeDecodeError as e:
            die(f"{path} is not UTF-8: {e}")


def text_value(text, key):
    """profile_value of a profile already read (check_matrix.py reads it from the base)."""
    sect, _, name = key.partition(".")
    cur = None
    for line in text.splitlines(keepends=True):
        if re.match(r"^[A-Za-z_]+:\s*(#.*)?$", line):
            cur = line.split(":")[0]
            continue
        one = re.match(r"^([A-Za-z_]+):\s*\{(.*)\}\s*(#.*)?$", line)
        if one:
            cur = None
            m = re.search(r"(?:^|,)\s*" + re.escape(name) + r"\s*:\s*(\"[^\"]*\"|'[^']*'|[^,]*)", one.group(2))
            if one.group(1) == sect and m:
                return m.group(1).strip().strip('"').strip("'")
            continue
        m = re.match(r"^\s+([A-Za-z_]+):\s*(.*?)\s*(#.*)?$", line)
        if m and cur == sect and m.group(1) == name:
            return m.group(2).strip().strip('"').strip("'")
    return None


def fmt(h):
    return f"{h:.1f}"


def load_waves(path):
    """Wave units: one per wave; a block row of n waves gives n units of clock_h / n each."""
    units, kinds = [], set()
    for r in read_csv(path):
        clock = num(r.get("clock_h"))
        items = num(r.get("items"))
        if clock is None or clock <= 0 or not items or items <= 0:
            continue
        n = max(1, int(num(r.get("waves"), 1) or 1))
        kind = (r.get("clock") or "wall").lower()
        if kind not in ("wall", "window"):
            die(f"wave history row {r.get('id')}: clock must be wall or window, not {kind!r}")
        kinds.add(kind)
        for _ in range(n):
            units.append({
                "row": r.get("id") or "?", "closed": r.get("closed") or "",
                "clock": clock / n, "items": items / n, "per_item": clock / items,
                "agents": max(1.0, num(r.get("agents"), 1.0) or 1.0),
                "oks": (num(r.get("owner_oks"), 0.0) or 0.0) / items,
                "clicks": (num(r.get("clicked_tests"), 0.0) or 0.0) / items,
                "ok_wait": num(r.get("human_wait_h")), "click_wait": num(r.get("test_wait_h")),
                "n_oks": num(r.get("owner_oks"), 0.0) or 0.0,
                "n_clicks": num(r.get("clicked_tests"), 0.0) or 0.0,
                "agent_h": num(r.get("agent_h")), "row_clock": clock, "row_items": items, "waves": n,
            })
    if len(kinds) > 1:
        die("wave history mixes wall and window clock: record every row on the same clock")
    return units, (kinds.pop() if kinds else "wall")


def measured_wait(units, count_key, wait_key):
    """Clock hours per event measured in the history, once per row; None when no row measured it."""
    seen, events, hours = set(), 0.0, 0.0
    for u in units:
        if u["row"] in seen or not u[count_key] or u[wait_key] is None:
            continue
        seen.add(u["row"])
        events += u[count_key]
        hours += u[wait_key]
    return hours / events if events else None


def similar(units, k):
    """Units whose items per wave are within a factor 2 of k; all units when fewer than MIN_WAVE."""
    near = [u for u in units if k / 2 <= u["items"] <= k * 2]
    return near if len(near) >= MIN_WAVE else units


def size_warnings(it):
    """Reasons an item is not PR-size: R3, two or more modules, or a whole wave."""
    why = []
    if it.get("risk") == "R3":
        why.append("R3")
    mods = [m for m in (it.get("modules") or "").split(";") if m.strip()]
    if len(mods) == 1 and num(mods[0]) is not None:
        nmods = int(num(mods[0]))
    else:
        nmods = len(mods)
    if nmods >= 2:
        why.append(f"touches {nmods} modules")
    if (it.get("size") or "").lower() == "wave" or WAVE_WORDS.search(it.get("title") or ""):
        why.append("is a wave, not a PR")
    return why


def group_waves(items):
    """wave id -> item ids. An item without a wave is its own wave (said in the report)."""
    waves, alone = {}, []
    for it in items:
        w = (it.get("wave") or "").strip()
        if not w:
            w = it["id"]
            alone.append(it["id"])
        waves.setdefault(w, []).append(it)
    return waves, alone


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
        if (it.get("size") or "").lower() not in ("", "pr", "wave"):
            die(f"size of {it['id']} must be pr or wave")
        for c in ("owner_ok", "clicked_test"):
            v = num(it.get(c), 0.0)
            if v is None or v < 0:
                die(f"{c} of {it['id']} must be a count (0, 1, 2...)")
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

    # ---- PR layer: agent hours (size of the work, never a duration)
    print(f"PR layer (agent hours, active time only): {len(items)} items, history {len(hist)} rows, "
          f"{agents} agent(s), {a.runs} runs, seed {a.seed}")
    print("| item | class | risk | reference (n) | P50 | P80 | P90 |")
    print("|---|---|---|---|---|---|---|")
    for it in items:
        s = samples[it["id"]]
        name, n, _ = refs[it["id"]]
        print(f"| {it['id']} | {it.get('class') or '-'} | {it.get('risk') or '-'} | {name} ({n}) | "
              f"{fmt(quantile(s, .5))} | {fmt(quantile(s, .8))} | {fmt(quantile(s, .9))} |")
    totals, spans = [], []
    for k in range(a.runs):
        h = {it["id"]: samples[it["id"]][k] for it in items}
        totals.append(sum(h.values()))
        spans.append(makespan(items, h, agents))
    print("")
    print("| PR layer total | P50 | P80 | P90 |")
    print("|---|---|---|---|")
    print(f"| agent hours (sum, Monte Carlo) | {fmt(quantile(totals, .5))} | {fmt(quantile(totals, .8))} | "
          f"{fmt(quantile(totals, .9))} |")
    print(f"| critical path with {agents} agent(s), agent hours | {fmt(quantile(spans, .5))} | "
          f"{fmt(quantile(spans, .8))} | {fmt(quantile(spans, .9))} |")
    print("Agent hours size the work. They leave out build, suite, clicked test, review and waits: "
          "never a duration, never a date.")

    split = [(it["id"], size_warnings(it)) for it in items]
    split = [(i, w) for i, w in split if w]
    for i, why in split:
        print(f"SPLIT {i}: {', '.join(why)}. One item is one PR: split it into PR-size items, or keep it "
              f"as its own wave (column wave) so its time comes from the wave layer.")
    thin = sorted({refs[i][0] for i in refs if refs[i][1] < MIN_CLASS or refs[i][0].startswith(("risk", "all"))})
    if thin:
        print("Thin reference: " + "; ".join(thin) + ". Record actuals with record_actual.py to grow it.")

    # ---- wave layer: clock hours, the only source of dates
    wpath = a.wave_history or profile_value(a.profile, "estimates.wave_history")
    wpath = os.path.expanduser(wpath) if wpath else wpath
    units, clock_kind = load_waves(wpath) if wpath else ([], "wall")
    stop = num(profile_value(a.profile, "estimates.deviation_stop"), 0.30)
    if not units:
        print("\nWave layer: no calibration base (estimates.wave_history is not set or has no row with "
              "clock_h and items). No clock hours and no date: agent hours are not a duration.")
        print("ALERTA: no wave history to compare with; record waves (first commit to merge and clicked "
              "test) before quoting a duration.")
        print(f"Checkpoint: at {fmt(quantile(spans, .5) / 2)} agent hours on the critical path, compare done "
              f"work with the plan; deviation above {int(stop * 100)}%: stop and re-estimate.")
        return 0
    waves, alone = group_waves(items)
    item_wave = {it["id"]: w for w, its in waves.items() for it in its}
    wave_list = [{"id": w, "_deps": sorted({item_wave[d] for it in its for d in it["_deps"]} - {w})}
                 for w, its in waves.items()]
    hist_agents = quantile([u["agents"] for u in {u["row"]: u for u in units}.values()], .5)
    lanes = max(1, int(agents // hist_agents))
    cli_ok = a.wait_ok if a.wait_ok is not None else num(profile_value(a.profile, "estimates.wait_per_owner_ok_h"))
    cli_ck = a.wait_clicked if a.wait_clicked is not None else num(
        profile_value(a.profile, "estimates.wait_per_clicked_test_h"))
    m_ok = measured_wait(units, "n_oks", "ok_wait")
    m_ck = measured_wait(units, "n_clicks", "click_wait")
    if m_ok is not None:
        w_ok, src_ok = m_ok, "measured in the wave history"
    elif cli_ok is not None:
        w_ok, src_ok = cli_ok, "estimates.wait_per_owner_ok_h (no wait measured in the history)"
    else:
        w_ok, src_ok = WAIT_OK_H, "default (no wait measured in the history; set estimates.wait_per_owner_ok_h)"
    if m_ck is not None:
        w_ck, src_ck = m_ck, "measured in the wave history"
    elif cli_ck is not None:
        w_ck, src_ck = cli_ck, "estimates.wait_per_clicked_test_h (no wait measured in the history)"
    else:
        w_ck, src_ck = WAIT_CLICKED_H, "default (no wait measured in the history; set estimates.wait_per_clicked_test_h)"
    info = {}
    for w, its in waves.items():
        k = len(its)
        oks = sum(num(it.get("owner_ok"), 0.0) or 0.0 for it in its)
        clicks = sum(num(it.get("clicked_test"), 0.0) or 0.0 for it in its)
        ref = similar(units, k)
        info[w] = (k, oks, clicks, ref)
    wsamp = {w: [] for w in waves}
    wtot, wspan, waits_drawn = [], [], []
    for _ in range(a.runs):
        h, wsum = {}, 0.0
        for w, (k, oks, clicks, ref) in info.items():
            u = rng.choice(ref)
            extra = max(0.0, oks - k * u["oks"]) * w_ok + max(0.0, clicks - k * u["clicks"]) * w_ck
            h[w] = k * u["per_item"] + extra
            wsum += extra
            wsamp[w].append(h[w])
        wtot.append(sum(h.values()))
        wspan.append(makespan(wave_list, h, lanes))
        waits_drawn.append(wsum)
    print(f"\nWave layer (clock hours, first commit to merge and clicked test): {len(waves)} waves, "
          f"history {len({u['row'] for u in units})} rows = {len(units)} waves, {lanes} wave lane(s) "
          f"({agents} agent(s) / {fmt(hist_agents)} agents per historic wave), {clock_kind} clock")
    print("| wave | items | owner OKs | clicked tests | reference (n) | P50 | P80 | P90 |")
    print("|---|---|---|---|---|---|---|---|")
    for w, (k, oks, clicks, ref) in info.items():
        s = wsamp[w]
        rname = "similar size" if len(ref) < len(units) else "all waves"
        print(f"| {w} | {k} | {oks:g} | {clicks:g} | {rname} ({len(ref)}) | {fmt(quantile(s, .5))} | "
              f"{fmt(quantile(s, .8))} | {fmt(quantile(s, .9))} |")
    print("")
    print("| wave layer total | P50 | P80 | P90 |")
    print("|---|---|---|---|")
    print(f"| clock hours on the wave path ({lanes} lane(s)) | {fmt(quantile(wspan, .5))} | "
          f"{fmt(quantile(wspan, .8))} | {fmt(quantile(wspan, .9))} |")
    print(f"| of which waits added beyond the history | {fmt(quantile(waits_drawn, .5))} | "
          f"{fmt(quantile(waits_drawn, .8))} | {fmt(quantile(waits_drawn, .9))} |")
    print(f"Waits: {fmt(w_ok)} h per owner OK, {src_ok}; {fmt(w_ck)} h per clicked test, {src_ck}. "
          f"Added only for OKs and clicked tests above the rate the historic waves already had.")
    if alone:
        print(f"No wave given for {len(alone)} item(s) ({', '.join(alone[:6])}{'...' if len(alone) > 6 else ''}): "
              f"each counted as its own wave. Fill the column wave.")
    big = [w for w, (k, _, _, ref) in info.items() if k > 1 and k > 2 * max(u["items"] for u in units)]
    if big:
        print(f"SPLIT wave(s) {', '.join(big)}: more than twice the items of the largest historic wave; "
              f"split the wave.")
    # sanity: the similar waves of the history, wave by wave
    ref_total = sum(quantile([u["clock"] for u in ref], .5) for (_, _, _, ref) in info.values())
    for label, val in (("agent hours of the PR layer (P50)", quantile(totals, .5)),
                       ("wave path clock hours (P50)", quantile(wspan, .5))):
        if val < SANITY * ref_total:
            print(f"ALERTA: {label} {fmt(val)} is below {SANITY:g} x {fmt(ref_total)} h, the clock of "
                  f"{len(waves)} similar historic waves. Never quote it as a duration.")
    print(f"Sanity base: {len(waves)} similar historic waves took {fmt(ref_total)} clock hours (median each).")
    p50 = quantile(wspan, .5)
    print(f"\nCheckpoint: at {fmt(p50 / 2)} clock hours on the wave path (or at the end of the first wave), "
          f"compare done work with the plan; deviation above {int(stop * 100)}%: stop and re-estimate.")
    wh = a.work_hours if a.work_hours is not None else profile_value(a.profile, "output.work_hours")
    tz = a.time_zone or profile_value(a.profile, "output.time_zone") or ""
    # the owner sees a date only when the profile turns it on; with the key absent, --start asks for it
    dates = (profile_value(a.profile, "output.projected_dates") or "").lower()
    if a.start and dates and dates not in YES:
        print("No date line: output.projected_dates is not true in the profile.")
    elif dates in YES or a.start:
        try:
            from zoneinfo import ZoneInfo
            zone = ZoneInfo(tz) if tz else None
        except Exception:
            die(f"time zone not found: {tz}")
        window = parse_window(wh)  # validate even when the wall clock ignores it
        if clock_kind == "wall":
            if wh:
                print(f"Work window {wh!r} not applied: the wave history is wall clock, so dates count every hour.")
            window = parse_window("")
        try:
            start = dt.datetime.fromisoformat(a.start) if a.start else dt.datetime.now(zone)
        except ValueError:
            die(f"--start needs an ISO date and hour (2026-03-06T16:00), got {a.start!r}")
        if start.tzinfo is None and zone:
            start = start.replace(tzinfo=zone)
        out = []
        for q in (.5, .8, .9):
            d = add_work_hours(start, quantile(wspan, q), window)
            out.append(f"P{int(q * 100)} {d.strftime('%Y-%m-%d %H:%M')}")
        win = wh if clock_kind == "window" and wh else "all hours"
        print(f"Projected dates ({tz or 'local'}, wave layer, window {win}): " + ", ".join(out))
    return 0


def backtest_waves(units, rng):
    """Leave one row out: forecast each wave row from the other rows and compare with its clock."""
    rows = {}
    for u in units:
        rows.setdefault(u["row"], u)
    if len(rows) < 3:
        print(f"Wave layer backtest: {len(rows)} row(s); needs 3 or more")
        return None
    inside, errs, ratios = 0, [], []
    for rid, u in rows.items():
        others = [x for x in units if x["row"] != rid]
        k = u["row_items"] / u["waves"]
        ref = similar(others, k)
        sims = []
        for _ in range(2000):
            sims.append(sum(k * rng.choice(ref)["per_item"] for _ in range(u["waves"])))
        p50, p80 = quantile(sims, .5), quantile(sims, .8)
        inside += u["row_clock"] <= p80
        errs.append(abs(p50 - u["row_clock"]) / u["row_clock"])
        if u["agent_h"]:
            ratios.append(u["agent_h"] / u["row_clock"])
    cov = inside / len(rows)
    print(f"Wave layer backtest (leave one row out, {len(rows)} rows): real <= P80: {inside}/{len(rows)} = "
          f"{cov:.0%}; median relative error of P50: {quantile(errs, .5):.0%}")
    if ratios:
        print(f"Active agent hours / wave clock: median {quantile(ratios, .5):.2f} (n={len(ratios)}): "
              f"quoting agent hours as a duration misses {1 - quantile(ratios, .5):.0%} of the clock")
    return cov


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
    print(f"PR layer backtest: train {len(train)} rows, holdout {len(test)} rows "
          f"(most recent {int(a.holdout * 100)}%)")
    print(f"real <= P80: {inside80}/{len(test)} = {cov:.0%} (target about 80%)")
    print(f"real inside P10..P90: {inside_band}/{len(test)} = {inside_band / len(test):.0%} (target about 80%)")
    print(f"median relative error of P50: {quantile(errs_new, .5):.0%}")
    if n_old:
        print(f"median relative error of the old estimate with risk margin: {quantile(errs_old, .5):.0%} "
              f"(n={n_old})")
    else:
        print("old estimate: no row of the holdout carries estimate_h")
    ok = 0.70 <= cov <= 0.90
    wpath = a.wave_history or profile_value(a.profile, "estimates.wave_history")
    if wpath:
        units, _ = load_waves(os.path.expanduser(wpath))
        wcov = backtest_waves(units, rng)
        # few wave rows: the wave coverage gates only from 5 rows on
        if wcov is not None and len({u["row"] for u in units}) >= 5 and not 0.60 <= wcov <= 0.95:
            ok = False
    else:
        print("Wave layer backtest: no estimates.wave_history; dates have no calibration base")
    return 0 if ok else 1


JEV_URL = "https://api.typesafe.ai/v1/systemone"


def external_off():
    return os.environ.get("SKILLS_EXTERNAL_JUDGE", "").strip().lower() == "off"


def external_opted_in():
    return os.environ.get("SKILLS_EXTERNAL_JUDGE", "").strip().lower() == "jev"


def jev(state, questions, timeout=90):
    if external_off():
        die("SKILLS_EXTERNAL_JUDGE=off: the outside service is never called")
    if not external_opted_in():
        die("SKILLS_EXTERNAL_JUDGE=jev is not set: a key alone never enables the outside service")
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
    if external_off():
        die("SKILLS_EXTERNAL_JUDGE=off: outside classification skipped; classify with the rubric of"
            " references/estimation.md instead")
    if not external_opted_in():
        die("SKILLS_EXTERNAL_JUDGE=jev is not set: the outside service needs that opt-in, a key alone is not"
            " consent; classify with the rubric of references/estimation.md instead")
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
    p = OnceParser(description=__doc__.split("\n")[0])
    p.add_argument("items", nargs="?")
    p.add_argument("--history")
    p.add_argument("--wave-history", dest="wave_history")
    p.add_argument("--wait-ok", dest="wait_ok", type=float)
    p.add_argument("--wait-clicked", dest="wait_clicked", type=float)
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
    for w in (a.wait_ok, a.wait_clicked):
        if w is not None and w < 0:
            die("--wait-ok and --wait-clicked must be 0 or more hours")
    return run_estimate(a)


if __name__ == "__main__":
    sys.exit(main())
