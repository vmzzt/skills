#!/usr/bin/env python3
"""One pass of the PR watch after the PR is open: what needs action now. Reads saved JSON, no network.

Usage:
  gh pr view <N> --json number,state,mergeable,reviewDecision,statusCheckRollup,reviews,comments,headRefOid > pr.json
  pr_watch.py pr.json [--since YYYY-MM-DDTHH:MM:SSZ] [--required NAME,NAME] [--head SHA]

--since: the time of the last pass; reviews and comments after it are new.
--required: the required checks of the target branch (branch protection), by name or pinned to its
            producer as workflow/name or name@host (host of its details or target URL); every check
            that matches must be SUCCESS (a skipped or pending twin with the same name is not
            proven). A bare name proves only checks of a workflow: a commit status or another app's
            check has no known producer until pinned as name@host. Without it, never MERGE.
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
import json
import sys
import urllib.parse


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
    a = p.parse_args(argv)
    try:
        pr = json.load(open(a.pr_json, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"pr_watch: cannot read {a.pr_json}: {getattr(e, 'strerror', None) or e}", file=sys.stderr)
        return 2
    if not isinstance(pr, dict):
        print("pr_watch: expected the JSON object printed by `gh pr view --json ...`", file=sys.stderr)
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
        url = c.get("detailsUrl") or c.get("targetUrl") or ""
        host = urllib.parse.urlsplit(url).hostname or ""
        keys = {name} | ({f"{c['workflowName']}/{name}"} if c.get("workflowName") else set()) \
            | ({f"{name}@{host.lower()}"} if host else set())
        checks.append((keys, value, bool(c.get("workflowName"))))
        result[name] = value if result.get(name, value) == value else "AMBIGUOUS"
        if concl in RED:
            acts.append(f"CI red: {name} ({concl.lower()}); read its log, our diff: back to implement, not ours: register")
        elif status and status != "COMPLETED" or concl in ("PENDING", "EXPECTED", "QUEUED", "IN_PROGRESS"):
            running += 1
        elif concl and concl not in GREEN:
            running += 1
    if pr.get("mergeable") == "CONFLICTING":
        acts.append("conflict with the base: run pr_drift.sh and update by ship step 1.5")
    if pr.get("reviewDecision") == "CHANGES_REQUESTED":
        acts.append("changes requested: answer in review mode 'answering review on our PR'")
    for kind in ("reviews", "comments"):
        for item in pr.get(kind) or []:
            when = item.get("submittedAt") or item.get("createdAt") or ""
            if (item.get("body") or "").strip() and when > a.since:
                acts.append(f"new {kind[:-1]} at {when}: read it and answer in the thread")
    for line in acts:
        print("  " + line)
    if acts:
        print(f"verdict=ACT actions={len(acts)}")
        return 1
    required = [n.strip() for n in a.required.split(",") if n.strip()]
    unproven = []
    if not required:
        unproven.append("no --required list (the required checks of the base branch)")
    for n in required:
        matched = [(v, wf) for keys, v, wf in checks if n in keys]  # every check with this name or pin
        found = [v for v, _ in matched]
        if not found:
            unproven.append(f"{n}=missing")
        elif "@" not in n and not all(wf for _, wf in matched):
            unproven.append(f"{n}: a check with no workflow (a commit status or another app) has no known "
                            f"producer; pin it as {n}@<host of its URL> or workflow/name")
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
