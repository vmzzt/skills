#!/usr/bin/env python3
"""The date told to a person about ONE card or ONE review, before any number goes out (plan-and-execute Step 2).

Usage:
  quote.py --needed-by <ISO date and hour | none> [--needed-for TEXT] --senior H [--why TEXT] [--cut TEXT]
           --branch WORKTREE=REMOTE/BRANCH ... | --branch none
           --class CLASS [--history CSV] [--work LOW-HIGH] [--wait KIND=H ... | --wait none]
           [--gate NAME] [--check H | --check none] [--prs N] [--slots N] [--queue H]
           [--start ISO] [--time-zone ZONE] [--work-hours WINDOW] [--agent-hours WINDOW] [--lang pt|en] [--profile FILE]
  quote.py --precision --history CSV [--lang pt|en] [--profile FILE]

It prints at most 3 lines, in the language of `status.language` (Portuguese, else English): the work, the slack with
its reason, and the date to tell, with its time zone.

--needed-by  the date that matters to the other side (deploy, acceptance test). It is the first question. `none` is an
             answer, and it has to be said. The date told is always the one of the account, never this one.
--branch     did the base move? One per worktree that already has a branch or a PR, with the base of that PR; `none` when
             no code exists yet. It runs pr_drift.sh: each file in conflict takes `estimates.per_conflict_min` (default 30).
             A base that is not the one of the remote now is refused.
--senior     hours a senior who knows the code would take. A total above it needs --why, one sentence.
--cut        what can leave the scope, needed when the account passes --needed-by.
--work       hours with an agent at work, only when the history cannot say it. Printed as not calibrated.
--wait       ok, review, ci or access, with hours (ok alone: `estimates.wait_per_owner_ok_h`). Given: it replaces the
             waits of the history. Needed with --work, and when under 5 deliveries have their waits measured.
--gate       name of the full check in heavy_run.py: the time of one round, and of the queue, comes from its last green
             runs in these repositories (with --branch none: in the current folder).
--check      time of one round, when the register has none; `none` when the repository has no full check.
--prs        PRs that will take a round each (default: one per --branch). Rounds one after the other add up; with
             --slots N, N of them run at once. --queue replaces the queue of the register.
Hours are written 2.5, 2h30, 2:30 or 45min.

The number comes from `estimates.history` (columns in estimate.py): the active_h of every delivery of the class (at
least 5): P50 to `estimates.quote` (P90 when the profile says nothing). active_h is the time with at least one agent at work. The sum of
the agents (agent_h) and the clock (clock_h) never become a date. The work, the base, the
full check and the wait for the CI use the window of the agents (`output.agent_hours`, empty: every hour); the waits for people use `output.work_hours` (empty: Mon-Fri 09:00-18:00, and the
last line says so; "daily 00:00-24:00" for people who answer at any hour).

--precision  one row per class: deliveries with active_h, median error of the P50, how many fell inside the P80 and the
             P90. Each delivery is forecast from the ones of its class that closed on an earlier day. It checks the work, not the
             waits. Under 5 rows: not calibrated; the second number of a pair is how many were checked.

Exit 0 told, 2 usage error, 3 refused: one question to answer, or one thing to cut, and no date.
"""
import argparse
import datetime as dt
import heapq
import importlib.util
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


est, hr = sibling("estimate"), sibling("heavy_run")

RUNS = 10         # green runs of the full check that say how long a round takes: a suite grows, the last ones count
PER_CONFLICT_MIN = 30
OFFICE = "Mon-Fri 09:00-18:00"  # when the profile does not say when people answer
MAX_H = 2000      # above this it is a project, not a card
STEP_MIN = 15     # the hour told is rounded up to this
WAITS = ("ci", "ok", "review", "access")  # the order of the slack line
TEXT = {
    "pt": {
        "date": "Qual data importa para o outro lado (deploy, homologação)? Responda com --needed-by <data e hora ISO>, "
                "ou --needed-by none se a pessoa disse que não há data.",
        "branch": "Já existe ramo ou PR? A base pode ter mudado. Responda com --branch <worktree>=<origin/base>, um por ramo, ou "
                  "--branch none se ainda não há código.",
        "stale": "A base não responde se mudou: {why}",
        "check": "Quanto dura uma rodada da verificação completa? {why}Responda com --check <horas>, com --gate <nome dela no "
                 "heavy_run.py>, ou com --check none se não há; com mais de um PR, junte --prs <número>.",
        "noruns": "O registro não tem rodada verde com commit de {gate} nestes repositórios. ",
        "measured": "O registro tem o tempo de {gate}: tire o --check.",
        "base": "base", "round": "verificação",
        "senior": "Quantas horas um sênior que conhece o código levaria? Responda com --senior <horas>.",
        "work": "Quanto tempo de agente trabalhando, do menor ao maior? {why} Responda com --work <menor>-<maior>.",
        "norows": "O histórico não tem 5 entregas da classe com active_h.",
        "wait": "Quais são as esperas? Responda com --wait ok=<horas>, review=<horas>, ci=<horas>, ou --wait none.",
        "typed": "O histórico tem {n} entregas da classe {cls}: o número vem dele. Tire o --work.",
        "above": "O total é {total}, acima de {senior} de um sênior que conhece o código. Faça o corte até caber, ou diga o "
                 "motivo em uma frase com --why.",
        "late": "A conta termina em {told} e passa em {over} do limite de {limit}. Diga isso agora, com o corte possível: "
                "--cut \"<o que pode sair>\".",
        "l1": "Trabalho: {range}, com os agentes rodando direto ({source}).",
        "declared": "sem calibração, faixa declarada", "rows": "{n} entregas da classe {cls}",
        "l2": "Folga: {slack} ({why}). Total: {total}.", "l2none": "Folga: 0h00, nenhuma espera. Total: {total}.",
        "over": " Acima de {senior} de um sênior: {why}.",
        "l3": "Fale: {told} ({zone}).", "past": " Passa em {over} do limite{what} ({limit}). Corte possível: {cut}.",
        "office": " Pessoas respondem de segunda a sexta, 09:00-18:00 (suposto: o perfil não diz).",
        "to": "{a} a {b}", "for": " de {x}", "and": " e ", "when": "%d/%m/%Y %H:%M",
        "ok": "ok", "review": "review", "ci": "CI", "access": "acesso",
        "head": ("classe", "linhas", "erro mediano", "dentro do P80", "dentro do P90"), "none": "sem calibração",
        "unproven": "nenhuma previsão conferida",
    },
    "en": {
        "date": "Which date matters to the other side (deploy, acceptance test)? Answer with --needed-by <ISO date and hour>, "
                "or --needed-by none when the person said there is no date.",
        "branch": "Is there already a branch or a PR? The base may have moved. Answer with --branch <worktree>=<origin/base>, one "
                  "per branch, or --branch none when no code exists yet.",
        "stale": "The base does not say if it moved: {why}",
        "check": "How long does one round of the full check take? {why}Answer with --check <hours>, with --gate <its name in "
                 "heavy_run.py>, or with --check none when there is none; with more than one PR, add --prs <number>.",
        "noruns": "The register has no green run of {gate} with its commit in these repositories. ",
        "measured": "The register has the time of {gate}: drop --check.",
        "base": "base", "round": "full check",
        "senior": "How many hours would a senior who knows the code take? Answer with --senior <hours>.",
        "work": "How long with an agent at work, from low to high? {why} Answer with --work <low>-<high>.",
        "norows": "The history has no 5 deliveries of the class with active_h.",
        "wait": "Which are the waits? Answer with --wait ok=<hours>, review=<hours>, ci=<hours>, or --wait none.",
        "typed": "The history has {n} deliveries of the class {cls}: the number comes from it. Drop --work.",
        "above": "The total is {total}, above the {senior} of a senior who knows the code. Cut until it fits, or give the "
                 "reason in one sentence with --why.",
        "late": "The account ends at {told}, {over} past the limit of {limit}. Say it now, with the possible cut: "
                "--cut \"<what can leave>\".",
        "l1": "Work: {range}, with the agents running straight ({source}).",
        "declared": "not calibrated, declared range", "rows": "{n} deliveries of the class {cls}",
        "l2": "Slack: {slack} ({why}). Total: {total}.", "l2none": "Slack: 0h00, no wait. Total: {total}.",
        "over": " Above the {senior} of a senior: {why}.",
        "l3": "Tell: {told} ({zone}).", "past": " It is {over} past the limit{what} ({limit}). Possible cut: {cut}.",
        "office": " People answer Mon-Fri 09:00-18:00 (assumed: the profile does not say).",
        "to": "{a} to {b}", "for": " of {x}", "and": " and ", "when": "%Y-%m-%d %H:%M",
        "ok": "ok", "review": "review", "ci": "CI", "access": "access",
        "head": ("class", "rows", "median error", "inside P80", "inside P90"), "none": "not calibrated",
        "unproven": "no forecast checked yet",
    },
}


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


class Refused(Exception):
    """No date goes out: the text says what to answer or to cut. Exit 3."""


def die(msg):
    print(f"quote.py: {msg}", file=sys.stderr)
    sys.exit(2)


est.die = die


def hours(text, name, low=0.0):
    """Hours of `2.5`, `2h30`, `2:30` or `45min`."""
    t = str(text).strip().lower().replace(",", ".")
    m = re.fullmatch(r"(\d{1,6})(?:h|:)([0-5]\d)", t)
    n = re.fullmatch(r"(\d{1,6}(?:\.\d+)?)(h|min)?", t)
    if not m and not n:
        die(f"{name}: {text!r} is not a time (2.5, 2h30, 2:30 or 45min)")
    value = int(m[1]) + int(m[2]) / 60 if m else float(n[1]) / (60 if n[2] == "min" else 1)
    if value > MAX_H or value < low or (low == 0.0 and name not in ("--wait", "--queue") and value == 0):
        die(f"{name}: {text!r} must be above 0 and at most {MAX_H} hours")
    return value


def show(h):
    minutes = math.ceil(round(h * 60, 3))
    return f"{minutes // 60}h{minutes % 60:02d}"


def one_sentence(text, name):
    t = (text or "").strip().rstrip(".")
    if len(t.splitlines()) != 1 or re.search(r"[.!?]\s", t) or len(t.split()) < 3 or len(t) > 200:
        die(f"{name} is one sentence of 3 words or more, up to 200 characters")
    return t


def moment(text, name, zone):
    try:
        if len(text) < 13:
            raise ValueError("no hour")
        t = dt.datetime.fromisoformat(text)
        return (t if t.tzinfo else t.replace(tzinfo=zone)).astimezone(zone)
    except (ValueError, OverflowError):
        die(f"{name} needs an ISO date and hour (2026-03-06T16:00), got {text!r}")


# ---- the number ----------------------------------------------------------------------------------

def measured(path):
    """Rows of the history with active_h, each with its wait for people and for the CI. The others calibrate no date."""
    rows = []
    for r in est.read_csv(path):
        value = {k: est.num(r.get(k), 0.0 if not r.get(k) else math.nan) for k in ("active_h", "human_wait_h", "review_wait_h", "ci_wait_h")}
        wrong = [k for k, v in value.items() if not math.isfinite(v) or v < 0]
        if wrong:
            die(f"{path}, row {r.get('id')}: {wrong[0]} is not a number of hours: {r[wrong[0]]!r}")
        value["_waits"] = bool(r.get("human_wait_h") and r.get("review_wait_h"))
        if value["active_h"] > 0:
            rows.append(dict(r, _active=value["active_h"], _human=value["human_wait_h"], _review=value["review_wait_h"],
                             _ci=value["ci_wait_h"], _waits=value["_waits"], _split=bool(r.get("ci_wait_h"))))
    return rows


def of_class(rows, cls):
    """The deliveries that calibrate this one: every one of its class, never the rest of the history. Not only the last
    ones nor those of its risk: on a real history both held the promised number less often."""
    ref = [r for r in rows if r.get("class") == cls]
    return ref if len(ref) >= est.MIN_CLASS else []


def from_history(ref, q):
    """(low, high, people, ci, reasons). The total is the quantile of whole deliveries, so the high ends never add up. The
    slack comes from the deliveries whose waits were measured: a blank is not a zero. Too few of them: people is None."""
    low, high = (est.quantile([r["_active"] for r in ref], at) for at in (.5, q))
    ref = [r for r in ref if r["_waits"]]
    if len(ref) < est.MIN_CLASS:
        return min(low, high), high, None, 0.0, []

    def quant(f):
        return est.quantile([f(r) for r in ref], q)
    slack = max(0.0, quant(lambda r: r["_active"] + r["_human"] + r["_review"] + r["_ci"]) - quant(lambda r: r["_active"]))
    ci = min(slack, quant(lambda r: r["_ci"]))
    why = [k for k, f in (("ok", "_human"), ("review", "_review"), ("ci", "_ci")) if any(r[f] for r in ref)]
    if "review" in why and "ci" not in why and not all(r["_split"] for r in ref):
        why.append("ci")  # an old row keeps the CI inside the wait for the review
    return min(low, high), high, slack - ci, ci, why


def typed_waits(given, profile):
    """{kind: hours} of the --wait options; {} for `none`."""
    if given == ["none"]:
        return {}
    found = {}
    for item in given:
        name, sep, value = item.partition("=")
        if name not in WAITS or name in found or (not sep and name != "ok"):
            die(f"--wait {item!r}: use ok=<hours>, review=<hours>, ci=<hours> or access=<hours>, each once, or none alone")
        if not sep:
            value = est.profile_value(profile, "estimates.wait_per_owner_ok_h") or est.WAIT_OK_H
        found[name] = hours(value, "--wait")
    return found


def promised(profile):
    name = est.profile_value(profile, "estimates.quote") or "P90"
    if name not in ("P50", "P80", "P90"):
        die(f"estimates.quote must be P50, P80 or P90, not {name!r}")
    return int(name[1:]) / 100


def account(a, words):
    """(low, high, people, ci, reason of the slack, source of the number)."""
    path = a.history or est.profile_value(a.profile, "estimates.history")
    if path and not a.cls:
        die("--class is needed: the number comes from the deliveries of the same class")
    path = os.path.expanduser(path or "")
    if path and not a.history and not os.path.exists(path):
        print(f"quote.py: {path} does not exist yet; the first record_actual.py creates it", file=sys.stderr)
        path = ""
    ref = of_class(measured(path), a.cls) if path else []
    if ref and a.work:
        raise Refused(words["typed"].format(n=len(ref), cls=a.cls))
    if ref:
        low, high, people, ci, why = from_history(ref, promised(a.profile))
        source = words["rows"].format(n=len(ref), cls=a.cls)
    else:
        if not a.work:
            raise Refused(words["work"].format(why=words["norows"]))
        ends = a.work.split("-")
        if len(ends) != 2:
            die("--work is a range: <low>-<high>")
        low, high = (hours(x, "--work") for x in ends)
        if low > high:
            die("--work: the low end comes first")
        people, ci, why, source = 0.0, 0.0, [], words["declared"]
    if not a.wait and (not ref or people is None):
        raise Refused(words["wait"])
    if not a.wait:
        names = [words[k] for k in why]
        return low, high, people, ci, words["and"].join(filter(None, (", ".join(names[:-1]), *names[-1:]))), source
    waits = typed_waits(a.wait, a.profile)
    ci = waits.get("ci", 0.0)
    return low, high, sum(waits.values()) - ci, ci, ", ".join(f"{words[k]} {show(waits[k])}" for k in WAITS if k in waits), source


# ---- what the branch and the full check add --------------------------------------------------------

def branches(given):
    """[(worktree, base)] of the --branch options; [] for `none`."""
    if given == ["none"]:
        return []
    found = {}
    for item in given:
        path, _, base = item.rpartition("=")
        if not path or not base:
            die(f"--branch {item!r}: use <worktree>=<remote/branch>, one per worktree, or none alone")
        repo = hr.worktree(os.path.expanduser(path))
        if repo in found:
            die(f"--branch: {path} given twice")
        found[repo] = base
    return list(found.items())


def moved_base(repos, profile, words):
    """Hours to bring the base in: each file in conflict, now, against the base the remote has now."""
    text = est.profile_value(profile, "estimates.per_conflict_min")
    minutes = est.num(text, math.nan) if text else PER_CONFLICT_MIN
    if not 0 <= minutes <= MAX_H:
        die(f"estimates.per_conflict_min must be a number of minutes, not {text!r}")
    files = 0
    for repo, base in repos:
        try:
            hr.base_tip(repo, base)
        except hr.Refused as e:
            raise Refused(words["stale"].format(why=e)) from None
        r = hr.ask("bash", hr.drift_script(), repo, base)
        count = re.search(r"^conflicts=(\d+)$", r.stdout, re.M)
        if r.returncode not in (0, 1) or not count:
            raise Refused(words["stale"].format(why=f"pr_drift.sh, exit {r.returncode}"))
        files += int(count[1])
    return files * minutes / 60


def green_runs(repo, gate):
    """[(hours in the queue, hours of the run)] of the last green runs of this gate on commits of this repository."""
    found = []
    for r in reversed(hr.read_runs(hr.state_dir())):
        if len(found) == RUNS:
            break
        sha = str(r.get("commit", ""))
        if r.get("name") != gate or r.get("exit") != 0 or r.get("moved") or not re.fullmatch(r"[0-9a-f]{40,64}", sha):
            continue
        try:
            queued, start, end = (dt.datetime.fromisoformat(r[k]) for k in ("queued", "start", "end"))
            took = (start - queued).total_seconds() / 3600, (end - start).total_seconds() / 3600
        except (KeyError, TypeError, ValueError):
            continue
        if min(took) >= 0 and hr.git(repo, "cat-file", "-e", sha + "^{commit}").returncode == 0:
            found.append(took)
    return found


def count(text, name, default):
    if text is None:
        return default
    if not re.fullmatch(r"[1-9]\d{0,2}", text):
        die(f"{name} is a whole number from 1 to 999, not {text!r}")
    return int(text)


def full_check(a, repos, words):
    """Hours of the full check: a round per PR, on --slots at once, after one wait in the queue."""
    prs, slots = count(a.prs, "--prs", max(1, len(repos))), count(a.slots, "--slots", 1)
    if prs < len(repos):
        die(f"--prs {prs} is under the {len(repos)} branches given")
    if a.gate is not None and not a.gate.strip():
        die("--gate is the name of the full check in heavy_run.py")
    typed = 0.0 if a.check in (None, "none") else hours(a.check, "--check")
    queue = hours(a.queue, "--queue") if a.queue else None
    if a.check == "none":
        return 0.0
    q, rounds, waits, where = promised(a.profile), [], [], [repo for repo, _ in repos]
    if a.gate and not where:
        where = [hr.worktree(os.getcwd())]
    for repo in where if a.gate else ():
        runs = green_runs(repo, a.gate)
        if runs:
            waits.append(est.quantile([w for w, _ in runs], q))
            rounds.append(est.quantile([t for _, t in runs], q))
        elif a.check:
            rounds.append(typed)
    if waits and a.check and len(waits) == len(where):
        raise Refused(words["measured"].format(gate=a.gate))
    if (a.gate and len(rounds) < len(where)) or not (a.gate or a.check):
        raise Refused(words["check"].format(why=words["noruns"].format(gate=a.gate) if a.gate else ""))
    rounds = rounds or [typed]
    rounds += [max(rounds)] * (prs - len(rounds))
    free = [0.0] * slots
    for one in sorted(rounds, reverse=True):
        heapq.heapreplace(free, free[0] + one)
    return max(free) + (queue if queue is not None else max(waits, default=0.0))


# ---- the date ------------------------------------------------------------------------------------

def add(start, h, window):
    """The moment `h` hours of the window after start. Every hour of the day: real time, right across a clock change."""
    if window[1:] == (0.0, 24.0) and len(window[0]) == 7:
        return (start.astimezone(dt.timezone.utc) + dt.timedelta(hours=h)).astimezone(start.tzinfo)
    return est.add_work_hours(start, h, window) if h else start


def round_up(t):
    past = dt.timedelta(minutes=t.minute % STEP_MIN, seconds=t.second, microseconds=t.microsecond)
    return t if not past else t - past + dt.timedelta(minutes=STEP_MIN)


def tell(a, words, clock):
    zone, start, limit, agents, people_window = clock
    if not a.needed_by:
        raise Refused(words["date"])
    if not a.branch:
        raise Refused(words["branch"])
    repos = branches(a.branch)
    base = moved_base(repos, a.profile, words)
    if not a.senior:
        raise Refused(words["senior"])
    senior = hours(a.senior, "--senior")
    low, high, people, ci, why, source = account(a, words)
    check = full_check(a, repos, words)
    extra = ", ".join(f"{words[k]} {show(v)}" for k, v in (("base", base), ("round", check)) if v)
    if extra and why:
        why = f"{extra}, {why}" if a.wait else f"{extra}; {why} {show(people + ci)}"
    why, slack = why or extra, base + check + people + ci
    total = high + slack
    told = round_up(add(add(start, high + base + check + ci, agents), people, people_window))
    above = total > senior + 1 / 120
    if above and a.why is None:
        raise Refused(words["above"].format(total=show(total), senior=show(senior)))
    over = (told - limit).total_seconds() / 3600 if limit else 0
    date = {"told": told.strftime(words["when"]), "over": show(max(over, 0)),
            "limit": limit.strftime(words["when"]) if limit else ""}
    if over > 0 and a.cut is None:
        raise Refused(words["late"].format(**date))
    span = show(high) if show(low) == show(high) else words["to"].format(a=show(low), b=show(high))
    second = words["l2" if why else "l2none"].format(slack=show(slack), why=why, total=show(total))
    if above:
        second += words["over"].format(senior=show(senior), why=one_sentence(a.why, "--why"))
    third = words["l3"].format(told=date["told"], zone=zone.key)
    if people and not (a.work_hours or est.profile_value(a.profile, "output.work_hours")):
        third += words["office"]
    if over > 0:
        what = words["for"].format(x=" ".join(a.needed_for.split())) if a.needed_for else ""
        third += words["past"].format(what=what, cut=one_sentence(a.cut, "--cut"), **date)
    print("\n".join((words["l1"].format(range=span, source=source), second, third)))


def clock_of(a):
    """(zone, start, limit, window of the agents, window of people): checked before any question."""
    from zoneinfo import ZoneInfo
    name = a.time_zone or est.profile_value(a.profile, "output.time_zone")
    if not name:
        die("no time zone: fill output.time_zone in the profile or give --time-zone")
    try:
        zone = ZoneInfo(name)
    except Exception:  # not a name, a path, a folder of the database
        die(f"time zone not found: {name}")
    people, agents = (est.parse_window(given if given is not None else est.profile_value(a.profile, key)) for given, key in (
        (a.work_hours, "output.work_hours"), (a.agent_hours, "output.agent_hours")))
    if not (a.work_hours or est.profile_value(a.profile, "output.work_hours")):
        people = est.parse_window(OFFICE)
    if max(people[2], agents[2]) > 24:
        die("a window ends at 24:00 or before; leave output.agent_hours empty for agents that work at night")
    start = moment(a.start, "--start", zone) if a.start else dt.datetime.now(zone)
    limit = moment(a.needed_by, "--needed-by", zone) if a.needed_by and a.needed_by != "none" else None
    return zone, start, limit, agents, people


# ---- the precision -------------------------------------------------------------------------------

def precision(a, words):
    """One row per class of the history: what the forecast of each delivery from the older ones was worth."""
    path = a.history or est.profile_value(a.profile, "estimates.history")
    if not path:
        die("--precision needs --history, or estimates.history in the profile")
    path = os.path.expanduser(path)
    rows = sorted(measured(path), key=lambda r: (r.get("closed") or "", r.get("id") or ""))
    print("| " + " | ".join(words["head"]) + " |\n|---|---|---|---|---|")
    for cls in sorted({r["class"] for r in est.read_csv(path) if r.get("class")}):
        mine, errors, inside = [r for r in rows if r.get("class") == cls], [], [0, 0]
        for i, r in enumerate(mine):
            ref = of_class([x for x in mine[:i] if (x.get("closed") or "") < (r.get("closed") or "")], cls)
            if ref:
                errors.append(abs(est.quantile([x["_active"] for x in ref], .5) - r["_active"]) / r["_active"])
                inside = [n + (r["_active"] <= est.quantile([x["_active"] for x in ref], q)) for n, q in zip(inside, (.8, .9))]
        few = len(mine) < est.MIN_CLASS
        error = words["none"] if few else f"{est.quantile(errors, .5):.0%}" if errors else words["unproven"]
        print(f"| {cls} | {len(mine)} | {error} | {' | '.join('-' if few else f'{n}/{len(errors)}' for n in inside)} |")


def main():
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    for name in ("needed-by", "needed-for", "senior", "why", "cut", "history", "work", "start", "time-zone", "work-hours",
                 "agent-hours", "gate", "check", "queue", "prs", "slots"):
        p.add_argument("--" + name)
    p.add_argument("--class", dest="cls", choices=list(est.CLASSES))
    p.add_argument("--wait", action="append", default=[])
    p.add_argument("--branch", action="append", default=[])
    p.add_argument("--profile", default=".agent/profile.md")
    p.add_argument("--lang", choices=sorted(TEXT))
    p.add_argument("--precision", action="store_true")
    a = p.parse_args()
    spoken = (est.profile_value(a.profile, "status.language") or "").lower()
    words = TEXT[a.lang or ("pt" if spoken.startswith(("pt", "port")) else "en")]
    try:
        precision(a, words) if a.precision else tell(a, words, clock_of(a))
    except Refused as e:
        print(e)
        return 3
    except hr.Bad as e:
        die(e)
    except (OSError, OverflowError) as e:
        die(getattr(e, "strerror", None) or e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
