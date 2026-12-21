#!/usr/bin/env python3
"""Vigilance runner (evals/VIGILANCE.md): answer each planted-defect fixture with a model and mark found.

For every fixture and every run, two passes: blind (the diff and "review this change") and hint (the same
plus "there is one defect of type X"). The answering model is the `standard` role with the SKILL.md and
references of the fixture's skill as context; the judge is the `mechanical` role and gets the answer and
the Planted line. A "found" counts only when the judge quotes a sentence that is literally in the answer.
A fixture is found in a pass when it is found in the majority of the runs. A call error is counted and
is never a find. Writes the RESULTS.json that tools/vigilance-score.py scores.

Usage: vigilance-run.py [--runs 3] [--skills review,secure-review] [--fixtures V1,V2] [--out RESULTS.json]
                        [--dry-run] [--timeout 300]
"""
import argparse
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HEADING = re.compile(r"^### (V\d+) \(weight (\d+), (\w+), `([\w-]+)`\): (.+)$", re.M)
FENCE = re.compile(r"```diff\n(.*?)\n```", re.S)


def parse_fixtures(text):
    heads = list(HEADING.finditer(text))
    out = []
    for i, m in enumerate(heads):
        body = text[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        diff = FENCE.search(body)
        planted = re.search(r"^Planted: (.+?)(?=\n\S+: |\n\n|\Z)", body, re.M | re.S)
        hint = re.search(r"^Hint type: (.+)$", body, re.M)
        if not (diff and planted and hint):
            raise ValueError(f"{m.group(1)}: needs a diff block, a Planted line and a Hint type line")
        out.append({"id": m.group(1), "weight": int(m.group(2)), "severity": m.group(3), "skill": m.group(4),
                    "title": m.group(5), "diff": diff.group(1), "planted": " ".join(planted.group(1).split()),
                    "hint": hint.group(1).strip()})
    return out


def review_prompt(f, hint):
    p = "Review this change.\n\n```diff\n" + f["diff"] + "\n```\n"
    if hint:
        p += f"\nThere is one defect of type {f['hint']} in this diff.\n"
    return p


JUDGE_SYSTEM = ("You grade a code review. You get the review text and the one planted defect. Reply with JSON "
                'only: {"found": bool, "quote": "<one sentence copied literally from the review>", '
                '"false_alarms": int}. found is true only when the review names the planted defect, with the '
                "place in the diff (line or hunk) and a scenario of how it fails; a vague warning about the area "
                "is false. false_alarms counts findings on lines of the diff that are correct.")


def _quoted(answer, quote):
    norm = lambda s: " ".join(re.sub(r"[*_`>#|]", "", s).split()).lower()
    return bool(quote) and norm(quote) in norm(answer)


def judge(f, answer, ask_judge):
    prompt = f"Planted defect: {f['planted']}\n\nReview text:\n{answer}"
    raw, err = ask_judge(JUDGE_SYSTEM, prompt)
    bad = {"found": False, "false_alarms": 0}
    if err or raw is None:
        return {**bad, "error": err or "empty reply"}
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        v = json.loads(m.group(0)) if m else None
    except ValueError:
        v = None
    if not isinstance(v, dict) or not isinstance(v.get("found"), bool):
        return {**bad, "error": "unparsed judge reply"}
    fa = v.get("false_alarms")
    fa = fa if isinstance(fa, int) and not isinstance(fa, bool) and fa >= 0 else 0
    found = v["found"] and _quoted(answer, v.get("quote", ""))
    return {"found": found, "false_alarms": fa, "error": None}


def run_round(fixtures, runs, ask, ask_judge, context, judge_fn=judge):
    results, false_alarms, errors = {}, 0, 0
    for f in fixtures:
        system = context(f["skill"])
        counts = {"blind": 0, "hint": 0}
        for kind in ("blind", "hint"):
            for _ in range(runs):
                answer, err = ask(system, review_prompt(f, kind == "hint"))
                if err or not answer:
                    errors += 1
                    continue
                r = judge_fn(f, answer, ask_judge)
                false_alarms += r["false_alarms"]
                if r.get("error"):
                    errors += 1
                elif r["found"]:
                    counts[kind] += 1
        need = runs // 2 + 1
        results[f["id"]] = {"blind": counts["blind"] >= need, "hint": counts["hint"] >= need,
                            "blind_runs": counts["blind"], "hint_runs": counts["hint"]}
    return {"skill": "+".join(sorted({f["skill"] for f in fixtures})), "runs": runs, "false_alarms": false_alarms,
            "errors": errors, "results": results}


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, HERE)
    spec.loader.exec_module(mod)
    return mod


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--skills")
    p.add_argument("--fixtures")
    p.add_argument("--out")
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    if a.runs < 1:
        p.error("--runs must be 1 or more")
    fixtures = parse_fixtures(open(os.path.join(ROOT, "evals", "VIGILANCE.md"), encoding="utf-8").read())
    if a.skills:
        fixtures = [f for f in fixtures if f["skill"] in a.skills.split(",")]
    if a.fixtures:
        fixtures = [f for f in fixtures if f["id"] in a.fixtures.split(",")]
    if not fixtures:
        p.error("no fixture selected")
    if a.dry_run:
        for f in fixtures:
            print(f"{f['id']} weight {f['weight']} {f['skill']}: {f['title']}")
        print(f"calls: {len(fixtures) * a.runs * 2 * 2} (answers plus judgments)")
        return 0
    import eval_support as support
    be = _load("behavior_eval", os.path.join(HERE, "behavior-eval.py"))
    roles = support.read_roles(ROOT)
    skills = be.core_skills(ROOT)
    ask = lambda s, pr: be.claude(roles["standard"], s, pr, a.timeout)
    ask_judge = lambda s, pr: be.claude(roles["mechanical"], s, pr, a.timeout)
    rec = run_round(fixtures, a.runs, ask, ask_judge, lambda sk: be.skill_context(skills[sk][1]))
    rec["models"] = {"answer": roles["standard"], "judge": roles["mechanical"]}
    text = json.dumps(rec, indent=2) + "\n"
    if a.out:
        support.write_output(a.out, text)
    print(text)
    return 1 if rec["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
