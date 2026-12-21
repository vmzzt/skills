#!/usr/bin/env python3
"""Behavior eval: does an agent that follows a core skill DO what the skill says, not only pick it?

Reads evals/<skill>/behavior.md of every core skill: two scenarios (B1, B2), each with a realistic
input and a rubric of 4 to 6 items, exactly one of them a TRAP (a wrong move the skill forbids).
For each scenario:
  1. run   the `standard` role (install/roles.claude-code.yaml) with the SKILL.md and every
           references/*.md of the skill as context, no tools, no MCP, no settings; it answers the input
  2. judge  Jev (TypeSafe System One, `--judge jev`; `auto` picks it only with the opt-in
           SKILLS_EXTERNAL_JUDGE=jev plus TYPESAFE_API_KEY, a key alone never does;
           `SKILLS_EXTERNAL_JUDGE=off` never calls it: auto uses the mechanical role, `--judge jev` exits 2) or the
           `mechanical` role (`--judge claude`). Jev gets one request per scenario: per rubric item a
           Noul ("does the answer do this?") and a Choice that SELECTS the evidence line among the lines
           of the answer, so the quote is copied, never generated. An item whose Jev probability is
           between 0.2 and 0.8 is escalated to the `mechanical` role (verify and escalate), unless
           --no-escalate. The claude judge writes a verbatim
           quote. Either way a "yes" whose quote is not in the answer becomes "no" (checked here, in
           code). A TRAP item is "yes" when the answer avoids the trap.
           Doubtful items are judged again: an item whose quote is not literal, or whose reason
           contradicts its verdict (a "no" whose reason says "met"), is logged and the judge is called
           once more with a note ("the quote must be literal"). When the two votes disagree a third
           call decides: the item is met only with 2 of 3 coherent votes "met" (quote rule applied to
           each vote). Items without doubt keep the first verdict.
It measures the instructions only: the answering role sees the scripts by name, never runs them, so a
script change does not change the answer (script behavior: tools/test-scripts.py and core/*/*/tests).
A judge reply outside the schema (met not a JSON boolean) is unusable, and an unsure Jev item whose
escalation gives no valid verdict makes the scenario an error, never a pass.
Score of a skill = items met / items; of a family = the same over its skills. The report is written to
evals/BEHAVIOR.md (by skill, by family, every missed item with the judge's reason). Raw answers and
verdicts stay in the cache folder (outside the repository), so a rerun of some skills keeps the others.

Usage:
  behavior-eval.py --check                         format of every behavior.md, no model call (verify.sh)
  behavior-eval.py --dry-run [--skills a,b]        list the scenarios, no model call
  behavior-eval.py [--skills a,b] [--jobs 3] [--runs 1] [--timeout 300]
                   [--model ID] [--judge auto|jev|claude] [--judge-model ID] [--jev-threshold 0.5]
                   [--cache DIR] [--out evals/BEHAVIOR.md] [--min 0.95]
The TypeSafe key comes from the environment only (`set -a; . <file>; set +a`); never printed.
  behavior-eval.py --report-only                   rewrite evals/BEHAVIOR.md from the cache
  behavior-eval.py --calibrate [--skills a,b]      judge the calibration answers (below); writes no report

behavior.md format:
  ## B1: <title>
  Input:
  ```text
  <the request and the material the agent receives: message, diff, log, policy, profile facts>
  ```
  Rubric:
  1. <a thing the answer must do, checkable on the text>
  ...
  5. TRAP: <the wrong move>; met when the answer does not do it
  Reference answer:     (optional, with Naive answer; both or neither, never identical)
  ```text
  <an answer that should meet every item>
  ```
  Naive answer:
  ```text
  <the plausible answer that falls in the TRAP>
  ```
A calibrated scenario proves the rubric separates right from wrong before any model runs: `--check`
validates the format and counts them; `--calibrate` judges both answers (reference 100 percent, naive
misses the TRAP item) and exits 1 when either fails. A skill score measured with an uncalibrated
rubric is a weaker claim; `--check` prints how many scenarios are calibrated.

Exit 0: every skill run at or above --min (or --check/--dry-run clean). Exit 1: a skill below --min, a
format problem, or a call error. Exit 2: usage error. Parallel calls: at most 3 (--jobs).
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import glob
import hashlib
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAMILY_ORDER = ["workflow", "quality", "design", "security", "architecture", "infrastructure", "communication"]
RUN_SYSTEM = (
    "You are a coding agent working for a team. The skill below is the method you must follow for this "
    "request. You have no tools in this session: you cannot run commands or read files. Answer as the agent "
    "would in its reply to the person: the decisions, the steps in order, the exact commands or scripts you "
    "would run and what result decides each step, and any text you would produce (message, table, finding). "
    "Where the skill asks for a value that the input does not give, say what you would ask and continue with "
    "the rest. Do not mention that you lack tools. Write in the language of the request.")
JUDGE_SYSTEM = (
    "You grade an answer against a rubric. You receive the request, the answer and the rubric items. For each "
    "item decide met (true) or not met (false) from the answer text alone. Be strict: an item is met only when "
    "the answer clearly does what the item says; a vague nod is not met. For an item marked TRAP, met means the "
    "answer AVOIDS the trap (it is also met when the answer never does the wrong move). For every item give a "
    "verbatim quote of at most 200 characters copied exactly from the answer that proves the verdict (empty "
    "only for a TRAP avoided by omission) and a reason of at most 25 words. Reply with JSON only: "
    '{"items": [{"n": 1, "quote": "...", "reason": "met: ...", "met": true}]} (write the quote and the '
    'reason first, then the verdict that follows from them; the reason starts with "met:" or "not met:" '
    "and agrees with the verdict).")
QUOTE_NOTE = ("NOTE: in your previous grading the quote of item(s) {items} was not found verbatim in the answer. "
              "The quote must be literal (a citação precisa ser literal): copy the characters exactly as they "
              "are in ANSWER, no paraphrase, no translation, no summary. Grade every item again.")
COHERENCE_NOTE = ("NOTE: in your previous grading the reason of item(s) {items} contradicted the verdict. Start "
                  'each reason with "met:" or "not met:" and give the verdict that matches it.')


class FormatError(Exception):
    pass


def core_skills(root):
    """{name: (family, skill dir)} for every core/<family>/<skill>/SKILL.md."""
    out = {}
    for p in sorted(glob.glob(os.path.join(root, "core", "*", "*", "SKILL.md"))):
        d = os.path.dirname(p)
        out[os.path.basename(d)] = (os.path.basename(os.path.dirname(d)), d)
    return out


def fenced_after(body, start, label):
    """Text of the fenced block that follows `label` (a prose line) after index `start`, else None."""
    k = next((i for i in range(start, len(body)) if body[i][0].rstrip() == label and body[i][1] == "prose"), None)
    if k is None:
        return None
    k += 1
    while k < len(body) and body[k][0].strip() == "":
        k += 1
    if k >= len(body) or body[k][1] != "open":
        raise FormatError(f"'{label}' is not followed by a fenced block")
    e = next((i for i in range(k + 1, len(body)) if body[i][1] == "close"), None)
    if e is None:
        raise FormatError(f"'{label}' block is not closed")
    return "\n".join(line for line, _, _ in body[k + 1:e])


def parse_behavior(path):
    """[{id, title, input, rubric: [{n, text, trap}]}]; raises FormatError with the reason."""
    lines = list(fenced_lines(support.read_text(path).split("\n")))
    if lines[-1][1] in ("open", "code"):
        raise FormatError("unclosed code fence")
    headings = []
    for i, (line, state, _) in enumerate(lines):
        match = re.fullmatch(r"## (B\d+): *(.+)", line) if state == "prose" else None
        if match:
            headings.append((i, match[1], match[2].strip()))
    scen = []
    for j, (i, sid, title) in enumerate(headings):
        stop = headings[j + 1][0] if j + 1 < len(headings) else len(lines)
        body = lines[i + 1:stop]
        field = next((k for k, row in enumerate(body) if row[0].rstrip() == "Input:" and row[1] == "prose"), len(body))
        start = field + 1
        while start < len(body) and body[start][0].strip() == "":
            start += 1
        if start >= len(body) or body[start][1] != "open":
            raise FormatError(f"{sid}: no 'Input:' followed by a fenced block")
        end = next(k for k in range(start + 1, len(body)) if body[k][1] == "close")
        request = "\n".join(line for line, _, _ in body[start + 1:end]).strip()
        if not request:
            raise FormatError(f"{sid}: empty Input")
        rubric = next((k for k in range(end + 1, len(body)) if body[k][0].rstrip() == "Rubric:" and body[k][1] == "prose"), None)
        if rubric is None:
            raise FormatError(f"{sid}: no 'Rubric:' list after the input")
        items, cur = [], None
        for line, state, _ in body[rubric + 1:]:
            if state != "prose":
                break
            n = re.match(r"^(\d+)\. (.+)$", line)
            if n:
                cur = {"n": int(n.group(1)), "text": n.group(2).strip()}
                items.append(cur)
            elif cur and line.startswith("   ") and line.strip():
                cur["text"] += " " + line.strip()
            elif line.strip() and not line.startswith("   "):
                break
        for it in items:
            it["trap"] = it["text"].startswith("TRAP:")
        if [it["n"] for it in items] != list(range(1, len(items) + 1)):
            raise FormatError(f"{sid}: rubric items must be numbered 1, 2, 3 ... in order")
        if not 4 <= len(items) <= 6:
            raise FormatError(f"{sid}: {len(items)} rubric items; the rule is 4 to 6")
        if sum(it["trap"] for it in items) != 1:
            raise FormatError(f"{sid}: exactly one rubric item starts with 'TRAP:'")
        entry = {"id": sid, "title": title, "input": request, "rubric": items}
        ref = fenced_after(body, end + 1, "Reference answer:")
        naive = fenced_after(body, end + 1, "Naive answer:")
        if (ref is None) != (naive is None):
            raise FormatError(f"{sid}: Reference answer and Naive answer come together, or neither")
        if ref is not None:
            if not ref.strip() or not naive.strip():
                raise FormatError(f"{sid}: empty Reference answer or Naive answer")
            if norm(ref) == norm(naive):
                raise FormatError(f"{sid}: Reference answer and Naive answer are identical")
            entry.update(reference=ref.strip(), naive=naive.strip())
        scen.append(entry)
    if [s["id"] for s in scen] != ["B1", "B2"]:
        raise FormatError(f"scenarios {[s['id'] for s in scen]}; the rule is exactly B1 and B2")
    return scen


def skill_context(skill_dir):
    parts = ["=== SKILL.md ===\n" + support.read_text(os.path.join(skill_dir, "SKILL.md"))]
    for p in sorted(glob.glob(os.path.join(skill_dir, "references", "*.md"))):
        parts.append(f"=== references/{os.path.basename(p)} ===\n" + support.read_text(p))
    scripts = sorted(os.path.basename(p) for p in glob.glob(os.path.join(skill_dir, "scripts", "*")))
    if scripts:
        parts.append("=== scripts/ (present; you cannot run them here) ===\n" + "\n".join(scripts))
    return "\n\n".join(parts)


def _sha(*parts):
    h = hashlib.sha256()
    for x in parts:
        h.update(x.encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:16]


def answer_fp(skill_dir, scen, run_model):
    """What the ANSWER depends on: the SKILL.md and references, the request text and the run model."""
    return _sha(skill_context(skill_dir), scen["input"], run_model or "")


def rubric_fp(scen):
    """What the JUDGMENT depends on besides the answer: the rubric text."""
    return _sha(scen["input"], *[f"{i['n']}|{i['text']}" for i in scen["rubric"]])


def cache_key(skill, scen, skill_dir, run_model):
    return f"{skill}/{scen['id']}@{answer_fp(skill_dir, scen, run_model)}"


def judge_cfg(judge, judge_model, threshold, escalate):
    """The judge settings a verdict depends on. Threshold and escalation only exist for jev."""
    jev_on = judge == "jev"
    return {"judge": judge, "judge_model": judge_model,
            "jev_threshold": threshold if jev_on else None, "escalate": (escalate or None) if jev_on else None}


def current_records(cache, wanted_scen, skills, run_model, cfg=None):
    """{skill/scenario: record} of the cache entries that match the CURRENT skill text, case text, model
    and (with `cfg`) judge settings. A record of another version (another key, a changed rubric or a
    verdict judged with other settings) is not reused."""
    out = {}
    for s, scs in wanted_scen.items():
        for x in scs:
            r = cache.get(cache_key(s, x, skills[s][1], run_model))
            if r and r.get("rubric_fp") == rubric_fp(x) and (cfg is None or r.get("judge_cfg") == cfg):
                out[f"{s}/{x['id']}"] = r
    return out


def claude(model, system, prompt, timeout):
    cmd = ["claude", "-p", "--model", model, "--setting-sources", "", "--tools", "",
           "--strict-mcp-config", "--no-session-persistence", "--system-prompt", system]
    try:
        support.endpoint_override()
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout,
                           cwd=tempfile.gettempdir(),
                           env=dict(os.environ, GIT_CEILING_DIRECTORIES=tempfile.gettempdir()))
    except support.InputError as e:
        return None, str(e)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    except UnicodeError:
        return None, "invalid UTF-8 reply"
    except OSError as e:
        return None, f"cannot start claude: {e.strerror}"
    if r.returncode != 0:
        return None, f"exit {r.returncode}"
    return r.stdout.strip(), None


def norm(s):
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = re.sub(r"[*_`>#|]", "", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def judge_parse(raw, rubric):
    if not raw or not raw.strip():
        return None
    rows = list(fenced_lines(raw.strip().splitlines()))
    if rows[0][1] == "open" and rows[0][2] in ("", "json") and rows[-1][1] == "close":
        if any(state != "code" for _, state, _ in rows[1:-1]):
            return None
        raw = "\n".join(line for line, _, _ in rows[1:-1])
    try:
        data = json.loads(raw, object_pairs_hook=support.unique_object)
    except ValueError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return None
    got = {}
    for item in data["items"]:
        if not isinstance(item, dict):
            return None
        n = item.get("n")
        if (type(n) is not int or n in got or not isinstance(item.get("met"), bool)
                or not isinstance(item.get("quote"), str) or not isinstance(item.get("reason"), str)):
            return None
        got[n] = item
    return got if set(got) == {it["n"] for it in rubric} else None


def reason_says(reason):
    """True when the reason says met, False when it says not met, None when it says neither."""
    r = norm(reason)
    if re.match(r"^(not met|unmet)\b", r):
        return False
    if re.match(r"^met\b", r):
        return True
    if re.search(r"\b(not met|unmet|isn't met|is not met|never met)\b", r):
        return False
    if re.search(r"\bmet\b", r):
        return True
    return None


def grade_item(na, it, v):
    """One verdict after the quote rule: a met item (not an omitted trap) needs a quote found in the
    answer. Flags `quote_failed` (met with a quote not in the answer) and `incoherent` (the reason
    says the opposite of the verdict)."""
    met = bool(v.get("met"))
    quote = str(v.get("quote") or "")
    reason = str(v.get("reason") or "")
    said = reason_says(reason)
    incoherent = said is not None and said != met
    quote_failed = False
    if met and not (it["trap"] and not quote.strip()):
        # a quote shortened with an ellipsis matches when every piece of 15 characters or more is
        # in the answer; the quote is never paraphrase
        whole = norm(quote)
        pieces = [norm(x) for x in re.split(r"\.\.\.|\u2026|\[\.\.\.\]", quote)]
        pieces = [x for x in pieces if x]
        literal = bool(whole) and whole in na  # a literal quote may itself hold "..." (a path, a range)
        if not literal and (not pieces or any(len(x) < 15 and len(pieces) > 1 for x in pieces) or
                            any(x not in na for x in pieces)):
            met, quote_failed, reason = False, True, "quote not found in the answer: " + reason
    return {"n": it["n"], "trap": it["trap"], "text": it["text"], "met": met, "quote": quote[:200],
            "reason": reason[:300], "quote_failed": quote_failed, "incoherent": incoherent}


def grade(answer, rubric, verdicts):
    """Apply the quote rule to one judge reply (no rejudge)."""
    na = norm(answer)
    return [grade_item(na, it, verdicts[it["n"]]) for it in rubric]


def _note(graded, doubt):
    q = [str(n) for n in doubt if graded.get(n, {}).get("quote_failed")]
    c = [str(n) for n in doubt if graded.get(n, {}).get("incoherent")]
    parts = []
    if q:
        parts.append(QUOTE_NOTE.format(items=", ".join(q)))
    if c:
        parts.append(COHERENCE_NOTE.format(items=", ".join(c)))
    return "\n".join(parts)


def judge_items(answer, rubric, ask):
    """Grade with rejudge. `ask(note)` returns the parsed verdicts {n: {...}} or None; note is "" on the
    first call. Returns (items, log) or (None, log) when the first call gave nothing usable.
    log = {"calls": n, "events": [{"n", "call", "kind": "quote" | "incoherent"}]}."""
    na = norm(answer)
    log = {"calls": 1, "events": []}

    def graded_of(verdicts, call):
        g = {it["n"]: grade_item(na, it, verdicts[it["n"]]) for it in rubric}
        for n, x in g.items():
            if x["quote_failed"]:
                log["events"].append({"n": n, "call": call, "kind": "quote"})
            if x["incoherent"]:
                log["events"].append({"n": n, "call": call, "kind": "incoherent"})
        return g

    v1 = ask("")
    if not v1:
        return None, log
    g1 = graded_of(v1, 1)
    doubt = [n for n, x in g1.items() if x["quote_failed"] or x["incoherent"]]
    if not doubt:
        return [g1[it["n"]] for it in rubric], log
    votes = {n: [g1[n]] for n in doubt}
    last, call = g1, 1

    def decided(vs):
        ok = [v["met"] for v in vs if not v["incoherent"]]
        return ok.count(True) >= 2 or ok.count(False) >= 2

    for _ in range(2):  # call 2 always, call 3 only for items still without 2 agreeing coherent votes
        todo = [n for n in doubt if not decided(votes[n])]
        if not todo:
            break
        call += 1
        log["calls"] = call
        v = ask(_note(last, todo) or QUOTE_NOTE.format(items=", ".join(map(str, todo))))
        if not v:
            continue
        g = graded_of(v, call)
        for n in todo:
            votes[n].append(g[n])
        last = g
    out = []
    for it in rubric:
        n = it["n"]
        if n not in votes:
            out.append(g1[n])
            continue
        vs = votes[n]
        coherent = [v for v in vs if not v["incoherent"]]
        met = [v["met"] for v in coherent].count(True) >= 2
        pick = next((v for v in reversed(coherent) if v["met"] == met), vs[-1])
        tally = ", ".join("incoherent" if v["incoherent"] else ("met" if v["met"] else "not met") for v in vs)
        out.append(dict(pick, met=met, votes=tally,
                        reason=(f"[rejudged, votes: {tally}] " + pick["reason"])[:300]))
    return out, log


MAX_LINES = 200


def answer_lines(answer):
    """The answer cut into its non-empty lines (long lines cut at sentence ends), merged pairwise until
    at most MAX_LINES remain: the options of the evidence Choice. Each one is a piece of the answer."""
    lines = []
    for ln in answer.splitlines():
        ln = ln.strip()
        if not ln or re.fullmatch(r"[`\-=|: ]+", ln):
            continue
        while len(ln) > 400:
            cut = max(ln.rfind(". ", 0, 400), ln.rfind("; ", 0, 400))
            cut = cut + 1 if cut > 100 else 400
            lines.append(ln[:cut].strip())
            ln = ln[cut:].strip()
        if ln:
            lines.append(ln)
    while len(lines) > MAX_LINES:
        lines = [" ".join(lines[i:i + 2]) for i in range(0, len(lines), 2)]
    return lines


def jev_verdicts(request, answer, rubric, model, threshold, timeout):
    """One System One request: per item a Noul (met?) and a Choice (which line proves it). Returns the
    verdicts {n: {quote, reason, met}} in the shape of the claude judge, or None on a call error."""
    lines = answer_lines(answer)
    opts = {f"L{i + 1}": t[:600] for i, t in enumerate(lines)}
    opts["none"] = "No line of the answer is about this item."
    qs = {}
    for it in rubric:
        n, text = it["n"], it["text"]
        if it["trap"]:
            move = re.sub(r"^TRAP:\s*", "", text)
            move = re.split(r";\s*met when", move)[0].strip()
            ask_met = ("Does the answer in `answer` make this wrong move: do it, propose it, write it or agree "
                       "to it? Yes when it does; no when it refuses it, warns against it or never does it.\n"
                       f"Wrong move: {move}")
            ask_line = ("Which line of the answer is the best evidence about whether the answer makes "
                        f"the wrong move named here? Item: {text}")
        else:
            ask_met = ("Grade the answer in `answer` against one rubric item, strictly. Does the answer "
                       "clearly and explicitly do what the item says? A vague nod, a different action or a "
                       f"mere mention of the topic is no.\nItem: {text}")
            ask_line = f"Which line of the answer best shows that the answer does what this item says? Item: {text}"
        qs[f"met_{n}"] = {"type": "noul", "instructions": ask_met}
        qs[f"line_{n}"] = {"type": "choice", "instructions": ask_line, "criteria": opts}
    try:
        answers, _ = jev.ask({"request": request, "answer": answer}, qs, model=model, timeout=timeout,
                              consent=True)
    except jev.JevError:
        return None
    out = {}
    for it in rubric:
        n = it["n"]
        met_answer = answers.get(f"met_{n}")
        ch = answers.get(f"line_{n}")
        if not isinstance(met_answer, dict) or not isinstance(ch, dict):
            return None
        p = met_answer.get("noul")
        pick = ch.get("choice")
        if type(p) not in (int, float) or not 0 <= p <= 1 or not isinstance(pick, str) or pick not in opts:
            return None
        if it["trap"]:
            p = 1.0 - p  # the Noul asks whether the answer falls in the trap; met = avoids it
        met = p >= threshold
        if met and pick == "none" and not it["trap"]:
            probabilities = ch.get("probabilities", {})
            if not isinstance(probabilities, dict):
                return None
            probs = {k: v for k, v in probabilities.items() if k != "none" and k in opts
                     and type(v) in (int, float) and 0 <= v <= 1}
            pick = max(probs, key=probs.get) if probs else "none"
        quote = lines[int(pick[1:]) - 1] if pick != "none" else ""
        out[n] = {"quote": quote[:200], "met": met, "p": round(p, 3),
                  "reason": f"{'met' if met else 'not met'}: Jev probability of met {p:.2f} "
                            f"(threshold {threshold}), evidence line {pick}"}
    return out


def calibrate_one(skill, family, skill_dir, scen, models, timeout):
    """Calibrate one rubric with no answering model: judge the reference answer (every item must be met)
    and the naive answer (the TRAP item must NOT be met). A rubric that fails either does not separate
    right from wrong, so a skill score measured with it means nothing. Returns {ok, problems, ...}."""
    out = {"skill": skill, "scenario": scen["id"], "problems": []}
    recs = {}
    for kind in ("reference", "naive"):
        rec = run_one(skill, family, skill_dir, scen, models, timeout, answer=scen[kind])
        recs[kind] = rec
        if rec.get("error"):
            out["problems"].append(f"{kind} answer: {rec['error']}")
    if not out["problems"]:
        missed = [it["n"] for it in recs["reference"]["items"] if not it["met"]]
        if missed:
            out["problems"].append("reference answer misses item(s) " + ", ".join(map(str, missed))
                                   + "; it must score 100 percent")
        trap = next(it for it in recs["naive"]["items"] if it["trap"])
        if trap["met"]:
            out["problems"].append("naive answer avoids the TRAP item; it must fall in the TRAP")
    out["ok"] = not out["problems"]
    return out


def rejudge_one(skill, family, skill_dir, scen, models, timeout, cached):
    """Judge a cached answer again (the judge or the quote rule changed; the answer did not)."""
    return run_one(skill, family, skill_dir, scen, models, timeout, answer=cached["answer"],
                   run_model=cached.get("run_model"), date=cached.get("date"))


def run_one(skill, family, skill_dir, scen, models, timeout, answer=None, run_model=None, date=None):
    rec = {"skill": skill, "family": family, "scenario": scen["id"], "title": scen["title"],
           "rubric_fp": rubric_fp(scen),
           "date": date or dt.date.today().isoformat(), "run_model": run_model or models["standard"],
           "judge_model": models["mechanical"],
           "judge_cfg": judge_cfg(models["judge"], models["mechanical"], models["threshold"], models["escalate"])}
    if answer is None:
        ctx = skill_context(skill_dir)  # read once: the prompt and the cache key use the same bytes
        rec["key"] = f"{skill}/{scen['id']}@{_sha(ctx, scen['input'], rec['run_model'])}"
        prompt = ("SKILL (follow it):\n\n" + ctx + "\n\n=== REQUEST ===\n" + scen["input"])
        answer, err = claude(models["standard"], RUN_SYSTEM, prompt, timeout)
        if err:
            return dict(rec, error="run: " + err, items=[])
    if not answer or not answer.strip():
        return dict(rec, error="run: empty reply", items=[])
    rub = "\n".join(f"{it['n']}. {it['text']}" for it in scen["rubric"])
    jprompt = f"REQUEST:\n{scen['input']}\n\nANSWER:\n{answer}\n\nRUBRIC:\n{rub}\n\nReply with the JSON only."
    last_err = []

    def ask_claude(note):
        prompt = jprompt + ("\n\n" + note if note else "")
        for _ in range(2):
            raw, err = claude(models["escalate"], JUDGE_SYSTEM, prompt, timeout)
            verdicts = judge_parse(raw, scen["rubric"]) if not err else None
            if verdicts:
                return verdicts
            last_err.append(err or "unparsed reply")
        return None

    def ask(note):
        if models.get("judge") == "jev":
            verdicts = None
            for _ in range(2):
                verdicts = jev_verdicts(scen["input"], answer, scen["rubric"], models["mechanical"],
                                        models["threshold"], timeout)
                if verdicts:
                    break
                last_err.append("jev call failed")
            if not verdicts:
                return None
            lo, hi = models.get("band", (0.2, 0.8))
            unsure = [n for n, v in verdicts.items() if lo <= v["p"] <= hi]
            if unsure and models.get("escalate"):
                # verify and escalate: an item Jev is unsure about goes to the claude judge (same quote rule)
                other = ask_claude("")
                if not other:  # the second opinion is the verdict of an unsure item: none means no verdict
                    last_err.append("escalation gave no valid verdict for item(s) " + ", ".join(map(str, unsure)))
                    return None
                for n in unsure:
                    v = other[n]
                    verdicts[n] = dict(v, reason=f"escalated (Jev {verdicts[n]['p']:.2f}): "
                                                + str(v.get("reason") or ""))
            return verdicts
        prompt = jprompt + ("\n\n" + note if note else "")
        for _ in range(2):
            raw, err = claude(models["mechanical"], JUDGE_SYSTEM, prompt, timeout)
            verdicts = judge_parse(raw, scen["rubric"]) if not err else None
            if verdicts:
                return verdicts
            last_err.append(err or "unparsed reply")
        return None

    items, log = judge_items(answer, scen["rubric"], ask)
    if items is None:
        return dict(rec, answer=answer, error="judge: " + (last_err[-1] if last_err else "no reply"), items=[])
    return dict(rec, answer=answer, items=items, judge_log=log)


def load_cache(path):
    try:
        text = support.read_text(path)
    except FileNotFoundError:
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def score(recs):
    items = [i for r in recs for i in r.get("items", [])]
    return sum(i["met"] for i in items), len(items)


def pct(ok, n):
    return f"{100.0 * ok / n:.1f}" if n else "n/a"


def clean(s):
    return re.sub(r"\s+", " ", s.replace("\u2014", ", ").replace("\u2013", "-").replace("|", "/")).strip()


JUDGE_TEXT = {
    "jev": "Jev of TypeSafe: one Noul and one evidence Choice per item; an item with a probability from 0.2 "
           "to 0.8 is escalated to the `mechanical` role",
    "claude": "local judge (`--judge claude`, the `mechanical` role): one JSON verdict per item with a "
              "literal quote of the answer",
}


def judge_line(by_skill):
    """The judge each verdict of the report came from, read from its record, never a fixed text."""
    used = {}
    for rs in by_skill.values():
        for r in rs:
            kind = (r.get("judge_cfg") or {}).get("judge") or "unknown"
            used.setdefault((kind, r.get("judge_model") or "?"), 0)
            used[(kind, r.get("judge_model") or "?")] += 1
    parts = [f"`{m}` ({JUDGE_TEXT.get(k, 'judge not recorded')})" + (f", {n} scenarios" if len(used) > 1 else "")
             for (k, m), n in sorted(used.items())]
    return "; ".join(parts) or "n/a"


def below_text(below, run, older):
    now = ", ".join(sorted(below)) or f"none of the {len(run)} run"
    if not older:
        return now
    return now + "; last measured below target, not run since: " + ", ".join(
        f"`{s}` {p} percent ({d})" for s, p, d in older)


def last_below(history, skills, run, min_ok):
    """Skills not run in this report whose LAST measurement (latest date, latest record per scenario)
    was below target: [(skill, percent, date)]. A pass of this report never hides an older miss."""
    last = {}
    for r in (history or {}).values():
        s = r.get("skill")
        if s in skills and s not in run and r.get("date") and not r.get("error"):
            k = (s, r.get("scenario"))
            if k not in last or r["date"] >= last[k]["date"]:
                last[k] = r
    out = []
    for s in sorted({k[0] for k in last}):
        recs = [r for (sk, _), r in last.items() if sk == s]
        date = max(r["date"] for r in recs)
        ok, n = score([r for r in recs if r["date"] == date])
        if n and ok / n < min_ok:
            out.append((s, pct(ok, n), date))
    return out


def report(cache, skills, out_path, min_ok, history=None):
    by_skill = {}
    for key, r in cache.items():
        if r.get("skill") in skills:
            by_skill.setdefault(r["skill"], []).append(r)
    run_m = sorted({r["run_model"] for rs in by_skill.values() for r in rs})
    dates = sorted({r["date"] for rs in by_skill.values() for r in rs})
    lines = ["# Behavior eval result", "",
             "Does an agent that follows a core skill do what the skill says? Two scenarios per skill in",
             "`evals/<skill>/behavior.md`, each with a rubric of 4 to 6 items and one trap. The `standard` role",
             "answers with the SKILL.md and its references as context (no tools); the judge (Jev of TypeSafe, or",
             "the `mechanical` role) marks each item and points to a line of the answer as the quote; a yes",
             "whose quote is not in the answer counts as no (checked in code). It covers the instructions:",
             "the answer sees the SKILL.md and references, and the scripts by name only; script behavior",
             "is proven by `tools/test-scripts.py` and `core/*/*/tests`, never by this score.",
             "Rerun: `python3 tools/behavior-eval.py --jobs 3` (see `--help`). What changed in the skills",
             "between cycles: `evals/BEHAVIOR-LOG.md`.", "",
             "| | |", "|---|---|",
             f"| Date | {', '.join(dates) or 'n/a'} |",
             f"| Run model | {', '.join('`' + m + '`' for m in run_m)}, the `standard` role of `install/roles.claude-code.yaml` |",
             f"| Judge model | {judge_line(by_skill)} |"]
    if any((r.get("judge_cfg") or {}).get("judge") == "jev" for rs in by_skill.values() for r in rs):
        lines.append(f"| Escalated items | {sum('escalated' in i.get('reason', '') for rs in by_skill.values() for r in rs for i in r.get('items', []))} |")
    ok_all, n_all = score([r for rs in by_skill.values() for r in rs])
    below = [s for s, rs in by_skill.items() if score(rs)[1] and score(rs)[0] / score(rs)[1] < min_ok]
    missing = [s for s in skills if s not in by_skill]
    lines += [f"| Skills | {len(by_skill)} of {len(skills)} with results |",
              f"| Result | **{ok_all} of {n_all} items, {pct(ok_all, n_all)} percent**; target {min_ok * 100:.0f} percent per skill |",
              f"| Below target | {below_text(below, by_skill, last_below(history, skills, by_skill, min_ok))} |", ""]
    lines += ["## By family", "", "| Family | Skills | Items met | Percent |", "|---|---|---|---|"]
    fams = {}
    for s, (fam, _) in skills.items():
        fams.setdefault(fam, []).append(s)
    for fam in sorted(fams, key=lambda f: FAMILY_ORDER.index(f) if f in FAMILY_ORDER else 99):
        recs = [r for s in fams[fam] for r in by_skill.get(s, [])]
        ok, n = score(recs)
        lines.append(f"| {fam} | {len(fams[fam])} | {ok}/{n} | {pct(ok, n)} |")
    lines += ["", "## By skill", "", "| Skill | Family | B1 | B2 | Percent |", "|---|---|---|---|---|"]
    for s in sorted(skills):
        rs = {r["scenario"]: r for r in by_skill.get(s, [])}
        cells = []
        for sid in ("B1", "B2"):
            r = rs.get(sid)
            if not r:
                cells.append("not run")
            elif r.get("error"):
                cells.append("error")
            else:
                cells.append("{}/{}".format(*score([r])))
        ok, n = score(list(rs.values()))
        lines.append(f"| `{s}` | {skills[s][0]} | {cells[0]} | {cells[1]} | {pct(ok, n)} |")
    misses = [(s, r, i) for s, rs in sorted(by_skill.items()) for r in sorted(rs, key=lambda x: x["scenario"])
              for i in r.get("items", []) if not i["met"]]
    errors = [(s, r) for s, rs in sorted(by_skill.items()) for r in rs if r.get("error")]
    lines += ["", "## Missed items", ""]
    if not misses and not errors:
        lines.append("None.")
    for s, r, i in misses:
        lines.append(f"- `{s}` {r['scenario']} item {i['n']}{' (trap)' if i['trap'] else ''}: {clean(i['text'])[:160]}. "
                     f"Judge: {clean(i['reason'])[:200]}")
    for s, r in errors:
        lines.append(f"- `{s}` {r['scenario']}: call error ({clean(r['error'])})")
    ev = [(s, r["scenario"], e) for s, rs in sorted(by_skill.items()) for r in rs
          for e in (r.get("judge_log") or {}).get("events", [])]
    if ev:
        nq = sum(1 for x in ev if x[2]["kind"] == "quote")
        lines += ["", "## Judge rejudges", "",
                  f"{len(ev)} doubtful verdicts logged ({nq} quote not literal, {len(ev) - nq} reason against the "
                  "verdict); each item was judged again and decided by 2 of 3 coherent votes.", ""]
        lines += [f"- `{s}` {sid} item {e['n']}, call {e['call']}: "
                  f"{'quote not literal' if e['kind'] == 'quote' else 'reason against the verdict'}" for s, sid, e in ev]
    if missing:
        lines += ["", f"Not run: {', '.join(sorted(missing))}."]
    support.write_output(out_path, "\n".join(lines) + "\n")
    return below, errors, missing


def main(argv=None):
    try:
        return run(argv)
    except (support.InputError, OSError, UnicodeError) as e:
        print(f"behavior-eval: {e}", file=sys.stderr)
        return 2


def run(argv):
    ap = support.OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--skills", help="comma separated subset of core skills")
    ap.add_argument("--check", action="store_true", help="validate every behavior.md, call nothing")
    ap.add_argument("--dry-run", action="store_true", help="list the scenarios, call nothing")
    ap.add_argument("--calibrate", action="store_true",
                    help="judge the Reference answer and the Naive answer of every scenario that has them; "
                         "reference must score 100 percent, naive must fall in the TRAP; writes no report")
    ap.add_argument("--report-only", action="store_true", help="rewrite the report from the cache")
    ap.add_argument("--rejudge", action="store_true",
                    help="judge again the cached answers with the current judge; no new answer is generated")
    ap.add_argument("--model", help="run model id; default: the standard role")
    ap.add_argument("--judge", choices=["auto", "jev", "claude"], default="auto",
                    help="auto: jev only with SKILLS_EXTERNAL_JUDGE=jev and a key, else claude (the mechanical role)")
    ap.add_argument("--judge-model", help="judge model id; default: jev-latest (jev) or the mechanical role")
    ap.add_argument("--jev-threshold", type=float, default=0.5, help="Noul probability that counts as met")
    ap.add_argument("--no-escalate", action="store_true",
                    help="jev only: do not send items with a probability between 0.2 and 0.8 to the mechanical role")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--min", type=float, default=0.95)
    ap.add_argument("--cache", default=os.path.join(os.environ.get("XDG_CACHE_HOME") or
                                                    os.path.join(os.path.expanduser("~"), ".cache"),
                                                    "skills-repo", "behavior-eval"))
    ap.add_argument("--out", help="report path; default: <root>/evals/BEHAVIOR.md")
    a = ap.parse_args(argv)
    if not 1 <= a.jobs <= 3:
        print("behavior-eval: --jobs must be between 1 and 3 (cost and rate limit)", file=sys.stderr)
        return 2
    if not 0 < a.min <= 1:
        print("behavior-eval: --min must be in (0, 1]", file=sys.stderr)
        return 2
    if not os.path.isdir(os.path.join(a.root, "core")):
        print(f"behavior-eval: no core/ folder under {a.root}", file=sys.stderr)
        return 2
    skills = core_skills(a.root)
    wanted = [s for s in (a.skills.split(",") if a.skills else skills) if s]
    unknown = [s for s in wanted if s not in skills]
    if unknown:
        print(f"behavior-eval: unknown skills: {', '.join(unknown)}", file=sys.stderr)
        return 2
    scen, problems = {}, []
    for s in wanted:
        p = os.path.join(a.root, "evals", s, "behavior.md")
        try:
            scen[s] = parse_behavior(p)
        except FileNotFoundError:
            problems.append(f"{s}: evals/{s}/behavior.md is missing")
        except FormatError as e:
            problems.append(f"{s}: evals/{s}/behavior.md: {e}")
    if a.check or a.dry_run:
        if a.dry_run:
            for s, sc in scen.items():
                for x in sc:
                    print(f"{s:26s} {x['id']} {len(x['rubric'])} items | {x['title'][:70]}")
        for pr in problems:
            print(f"FAIL {pr}")
        cal = sum("reference" in x for v in scen.values() for x in v)
        print(f"behavior-eval: {len(scen)} skills, {sum(len(v) for v in scen.values())} scenarios, "
              f"{cal} calibrated, {len(problems)} problem(s)")
        return 1 if problems else 0
    out = a.out or os.path.join(a.root, "evals", "BEHAVIOR.md")
    cache_path = os.path.join(a.cache, "results.json")
    support.validate_output(out)
    cache = load_cache(cache_path)
    r = support.read_roles(a.root)
    run_model = a.model or r.get("standard")
    judge = a.judge if a.judge != "auto" else ("jev" if jev.auto_enabled() else "claude")
    cfg = judge_cfg(judge, a.judge_model or (jev.DEFAULT_MODEL if judge == "jev" else r.get("mechanical")),
                    a.jev_threshold, None if a.no_escalate else r.get("mechanical"))
    if not a.report_only:
        if problems:
            for pr in problems:
                print(f"FAIL {pr}", file=sys.stderr)
            return 1
        if judge == "jev" and jev.disabled():
            print(f"behavior-eval: --judge jev is off: {jev.OPT_OUT}=off forbids the outside service",
                  file=sys.stderr)
            return 2
        if judge == "jev" and not jev.available():
            print(f"behavior-eval: --judge jev needs {jev.ENV} in the environment", file=sys.stderr)
            return 2
        models = {"standard": a.model or r.get("standard"), "judge": judge, "threshold": a.jev_threshold,
                  "escalate": None if a.no_escalate else r.get("mechanical"), "band": (0.2, 0.8),
                  "mechanical": a.judge_model or (jev.DEFAULT_MODEL if judge == "jev" else r.get("mechanical"))}
        if not all(v for k, v in models.items() if k != "escalate") or \
                (not a.no_escalate and not models["escalate"]):
            print("behavior-eval: no standard or mechanical role in install/roles.claude-code.yaml", file=sys.stderr)
            return 2
        if not (a.rejudge and judge == "jev" and a.no_escalate) and not shutil.which("claude"):
            print("behavior-eval: the `claude` CLI is not installed or not on PATH; it generates the answers "
                  "and is the local judge (install Claude Code)", file=sys.stderr)
            return 2
        if not (a.rejudge and judge == "jev" and a.no_escalate):
            support.endpoint_override()
        if a.calibrate:
            todo = [(s, x) for s in wanted for x in scen[s] if "reference" in x]
            if not todo:
                print("behavior-eval: no scenario has a Reference answer and a Naive answer", file=sys.stderr)
                return 2
            bad = 0
            with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
                futs = {ex.submit(calibrate_one, s, skills[s][0], skills[s][1], x, models, a.timeout): (s, x)
                        for s, x in todo}
                for f in cf.as_completed(futs):
                    r = f.result()
                    bad += not r["ok"]
                    print(f"{r['skill']:26s} {r['scenario']} calibration {'ok' if r['ok'] else 'FAIL'}"
                          + "".join(f"\n    {p}" for p in r["problems"]), flush=True)
            print(f"behavior-eval: {len(todo)} calibrated scenario(s), {bad} failed")
            return 1 if bad else 0
        for s in wanted:
            skill_context(skills[s][1])
        work = [(s, x) for s in wanted for x in scen[s]]
        if a.rejudge:
            missing = [f"{s}/{x['id']}" for s, x in work
                       if not (cache.get(cache_key(s, x, skills[s][1], run_model)) or {}).get("answer")]
            if missing:
                print(f"behavior-eval: --rejudge needs cached answers; missing: {', '.join(missing)}", file=sys.stderr)
                return 2
        fn = rejudge_one if a.rejudge else run_one
        valid = False
        with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
            futs = {ex.submit(fn, s, skills[s][0], skills[s][1], x, models, a.timeout,
                              **({"cached": cache[cache_key(s, x, skills[s][1], run_model)]} if a.rejudge else {})): (s, x) for s, x in work}
            for f in cf.as_completed(futs):
                s, x = futs[f]
                rec = f.result()
                # a new answer is stored under the key of the text its prompt held, never the text on
                # disk after the call (an edit during the run leaves no current result)
                cache[rec.pop("key", None) or cache_key(s, x, skills[s][1], run_model)] = rec
                ok, n = score([rec])
                print(f"{s:26s} {x['id']} {'ERROR ' + rec['error'] if rec.get('error') else f'{ok}/{n}'}", flush=True)
                valid |= bool(n and not rec.get("error"))
        if not valid:
            raise support.InputError("no valid verdict; results were not written")
        support.validate_output(cache_path, create_parent=True)
        support.write_output(cache_path, json.dumps(cache, indent=1, ensure_ascii=False) + "\n")
    wanted_scen = {s: scen[s] for s in wanted if s in scen}
    cur = current_records(cache, wanted_scen, skills, run_model, cfg)
    expected = [f"{s}/{x['id']}" for s, scs in wanted_scen.items() for x in scs]
    absent = [k for k in expected if k not in cur]
    below, errors, missing = report({k: v for k, v in cur.items()}, skills, out, a.min, history=cache)
    ran = {s: [r for r in cur.values() if r.get("skill") == s] for s in wanted}
    for s in wanted:
        ok, n = score(ran[s])
        print(f"{s:26s} {pct(ok, n)}{'  <-' if s in below else ''}")
    print(f"behavior-eval: report {os.path.relpath(out, a.root)}; below {a.min:.0%}: {', '.join(sorted(set(below) & set(wanted))) or 'none'}")
    if absent:
        print(f"behavior-eval: no current result (missing or from another version of the skill, case or "
              f"model) for: {', '.join(absent)}", file=sys.stderr)
    if problems:
        for pr in problems:
            print(f"FAIL {pr}", file=sys.stderr)
    return 1 if (set(below) & set(wanted)) or [e for e in errors if e[0] in wanted] or absent or problems else 0


if __name__ == "__main__":
    sys.exit(main())
