#!/usr/bin/env python3
"""One pass of the PR watch after the PR is open: what needs action now. Reads saved JSON, no network.

Usage:
  gh pr view <N> --json number,state,mergeable,reviewDecision,statusCheckRollup,reviews,comments,headRefOid > pr.json
  pr_watch.py pr.json [--since YYYY-MM-DDTHH:MM:SSZ] [--required NAME,NAME] [--head SHA]
              [--statuses statuses.json] [--check-runs check-runs.json] [--inline inline.json]
  gh api repos/{owner}/{repo}/commits/<head>/statuses > statuses.json      # for a name@login pin
  gh api repos/{owner}/{repo}/commits/<head>/check-runs > check-runs.json  # for a name@app-slug pin
  gh api "repos/{owner}/{repo}/pulls/<N>/comments?since=<last pass>&per_page=100" > inline.json

--since: the time of the last pass (UTC, exactly YYYY-MM-DDTHH:MM:SSZ); reviews and comments after it are
         new. A review that only holds inline comments has an empty body and still counts.
--inline: the inline comments; `gh pr view` never lists them, and an approval may carry some.
--required: the required checks of the target branch (branch protection), by name or pinned to its
            producer as workflow/name or name@producer; every check that matches must be SUCCESS (a
            skipped or pending twin with the same name is not proven). A bare name proves only checks
            of a workflow: a commit status or another app's check has no known producer until pinned.
            name@producer is the identity GitHub records, never a URL the poster writes: the
            creator.login of a commit status (--statuses; the latest status of that context on the
            head must come from it and be success) or the app.slug of a check run (--check-runs;
            every run of that name from that app on the head must be success). Without it, never MERGE.
--head: the head that was reviewed and gated; without it, or with another headRefOid, never MERGE.
Prints one line per action and a verdict:
  ACT    CI red, a conflict, changes requested, or a new review or comment to answer
  WAIT   checks running or review pending, nothing to do
  MERGE  approved, mergeable, required checks SUCCESS on the reviewed head (merge still follows
         pr.merge_by of the profile). No check, a skipped required check or a moved head is WAIT.
  DONE   merged or closed: stop watching
Exit 0 for WAIT, MERGE and DONE; 1 for ACT; 2 usage error.
"""
import argparse
import datetime as dt
import json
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

RED = {"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"}
GREEN = {"SUCCESS", "NEUTRAL", "SKIPPED"}


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("pr_json")
    p.add_argument("--since", default="")
    p.add_argument("--required", default="")
    p.add_argument("--head", default="")
    p.add_argument("--statuses", default="")
    p.add_argument("--check-runs", default="")
    p.add_argument("--inline", default="")
    a = p.parse_args(argv)
    if a.since:
        try:  # times are compared as text, so any other format would hide a new review
            if dt.datetime.strptime(a.since, "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%SZ") != a.since:
                raise ValueError
        except ValueError:
            p.error(f"--since must be YYYY-MM-DDTHH:MM:SSZ (UTC), got {a.since!r}")
    try:
        pr = json.load(open(a.pr_json, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"pr_watch: cannot read {a.pr_json}: {getattr(e, 'strerror', None) or e}", file=sys.stderr)
        return 2
    if not isinstance(pr, dict):
        print("pr_watch: expected the JSON object printed by `gh pr view --json ...`", file=sys.stderr)
        return 2
    producers = {}
    for flag, path in (("--statuses", a.statuses), ("--check-runs", a.check_runs), ("--inline", a.inline)):
        if not path:
            continue
        try:
            producers[flag] = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"pr_watch: cannot read {flag} {path}: {getattr(e, 'strerror', None) or e}", file=sys.stderr)
            return 2
    cr = producers.get("--check-runs", {"check_runs": []})
    if not isinstance(producers.get("--statuses", []), list) or not (
            isinstance(cr, dict) and isinstance(cr.get("check_runs"), list)):
        print("pr_watch: --statuses is the list of `gh api .../commits/<head>/statuses`; --check-runs the "
              "object of `gh api .../commits/<head>/check-runs`", file=sys.stderr)
        return 2
    inline = producers.get("--inline", [])
    if not isinstance(inline, list) or not all(isinstance(x, dict) for x in inline):
        print("pr_watch: --inline is the list of `gh api .../pulls/<N>/comments`", file=sys.stderr)
        return 2
    state = pr.get("state", "")
    if state in ("MERGED", "CLOSED"):
        print(f"verdict=DONE ({state.lower()})")
        return 0
    acts, running, result, checks = [], 0, {}, []
    for c in pr.get("statusCheckRollup") or []:
        name = c.get("name") or c.get("context") or "check"
        concl = (c.get("conclusion") or c.get("state") or "").upper()
        status = (c.get("status") or "").upper()
        value = concl if not status or status == "COMPLETED" else status
        keys = {name} | ({f"{c['workflowName']}/{name}"} if c.get("workflowName") else set())
        checks.append((keys, value, bool(c.get("workflowName"))))
        result[name] = value if result.get(name, value) == value else "AMBIGUOUS"
        if concl in RED:
            acts.append(f"CI red: {name} ({concl.lower()}); read its log, our diff: back to implement, not ours: register")
        elif status and status != "COMPLETED" or concl in ("PENDING", "EXPECTED", "QUEUED", "IN_PROGRESS"):
            running += 1
        elif concl and concl not in GREEN:
            running += 1
    if pr.get("mergeable") == "CONFLICTING":
        acts.append("conflict with the base: run pr_drift.sh and update by ship Step 1 \"Update on the base\"")
    if pr.get("reviewDecision") == "CHANGES_REQUESTED":
        acts.append("changes requested: answer in review mode 'answering review on our PR'")
    for kind in ("reviews", "comments"):
        for item in pr.get(kind) or []:
            when = item.get("submittedAt") or item.get("createdAt") or ""
            wrote = (item.get("body") or "").strip() or (
                kind == "reviews" and (item.get("state") or "").upper() in ("COMMENTED", "CHANGES_REQUESTED"))
            if wrote and when > a.since:
                acts.append(f"new {kind[:-1]} at {when}: read it and answer in the thread")
    for item in inline:
        when = item.get("created_at") or ""
        if when > a.since:
            acts.append(f"new inline comment at {when} on {item.get('path')}: read it and answer in the thread")
    for line in acts:
        print("  " + line)
    if acts:
        print(f"verdict=ACT actions={len(acts)}")
        return 1
    required = [n.strip() for n in a.required.split(",") if n.strip()]
    unproven = []
    if not required:
        unproven.append("no --required list (the required checks of the base branch)")
    def pinned(n):
        """(values, why) of a name@producer pin, read from the producer files bound to the head."""
        name, _, who = n.rpartition("@")
        if not a.statuses and not a.check_runs:
            return [], f"{n}: a name@producer pin needs --statuses or --check-runs (the identity GitHub records)"
        values = []
        sts = [x for x in producers.get("--statuses", []) if isinstance(x, dict) and x.get("context") == name
               and str(x.get("url", "")).endswith("/" + a.head)]
        if sts:
            last = max(sts, key=lambda x: str(x.get("created_at") or x.get("updated_at") or ""))
            if ((last.get("creator") or {}).get("login") or "") != who:
                return [], (f"{n}: the latest status '{name}' on the head comes from "
                            f"{(last.get('creator') or {}).get('login') or 'nobody'}, not {who}")
            values.append(str(last.get("state", "")).upper())
        for x in (producers.get("--check-runs") or {}).get("check_runs", []):
            if isinstance(x, dict) and x.get("name") == name and x.get("head_sha") == a.head \
                    and ((x.get("app") or {}).get("slug") or "") == who:
                done = str(x.get("status", "")).lower() == "completed"
                values.append(str(x.get("conclusion") or "").upper() if done else str(x.get("status")).upper())
        return values, None if values else f"{n}=missing (no status or check run of {who} on the head)"

    for n in required:
        if "@" in n:
            found, why = pinned(n)
            if why:
                unproven.append(why)
            elif any(v != "SUCCESS" for v in found):
                unproven.append(f"{n}=" + ",".join(sorted({v.lower() for v in found})))
            continue
        matched = [(v, wf) for keys, v, wf in checks if n in keys]  # every check with this name or pin
        found = [v for v, _ in matched]
        if not found:
            unproven.append(f"{n}=missing")
        elif not all(wf for _, wf in matched):
            unproven.append(f"{n}: a check with no workflow (a commit status or another app) has no known "
                            f"producer; pin it as {n}@<creator login or app slug> or workflow/name")
        elif any(v != "SUCCESS" for v in found):
            unproven.append(f"{n}=" + ",".join(sorted({v.lower() for v in found}))
                            + (f" ({len(found)} checks with this name; pin it as workflow/name)" if len(found) > 1 else ""))
    if not result:
        unproven.append("no check observed on the head")
    if not a.head:
        unproven.append("no --head (the reviewed and gated sha)")
    elif pr.get("headRefOid") != a.head:
        unproven.append(f"head {str(pr.get('headRefOid'))[:12]} is not the reviewed {a.head[:12]}")
    if running or unproven or pr.get("reviewDecision") not in ("APPROVED",) or pr.get("mergeable") != "MERGEABLE":
        why = f" unproven: {'; '.join(unproven)}" if unproven else ""
        print(f"verdict=WAIT running_checks={running} review={pr.get('reviewDecision') or 'none'}{why}")
        return 0
    print("verdict=MERGE (approved, mergeable, required checks SUCCESS on the reviewed head; merge by pr.merge_by)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
