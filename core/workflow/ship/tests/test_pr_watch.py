#!/usr/bin/env python3
"""pr_watch.py says MERGE only on proof (ship Step 4: "checks green on the current head"; CONTRACT 8a: a
check that did not run is not covered, never green). No check, an empty rollup, a skipped or missing
required check, or a head other than the one reviewed never gives MERGE."""
import json
import os
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "pr_watch.py")
TMP = tempfile.mkdtemp(prefix="pr-watch-")
fails = []
HEAD = "a" * 40


def pr(name, **kw):
    base = {"number": 5, "state": "OPEN", "mergeable": "MERGEABLE", "reviewDecision": "APPROVED",
            "headRefOid": HEAD, "reviews": [], "comments": [],
            "statusCheckRollup": [{"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"}]}
    base.update(kw)
    p = os.path.join(TMP, name + ".json")
    json.dump(base, open(p, "w"))
    return p


def run(*args):
    return subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)


def check(name, r, merge):
    ok = ("verdict=MERGE" in r.stdout) == merge and r.returncode in (0, 1)
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({r.stdout.strip()} {r.stderr.strip()})"))
    if not ok:
        fails.append(name)


j = pr("absent")
d = json.load(open(j)); del d["statusCheckRollup"]; json.dump(d, open(j, "w"))
check("rollup absent is not MERGE", run(j), False)
check("rollup empty is not MERGE", run(pr("empty", statusCheckRollup=[])), False)
check("only a skipped check is not MERGE",
      run(pr("skip", statusCheckRollup=[{"name": "test", "status": "COMPLETED", "conclusion": "SKIPPED"}])), False)
check("a required check missing from the rollup is not MERGE",
      run(pr("req", statusCheckRollup=[{"name": "lint", "status": "COMPLETED", "conclusion": "SUCCESS"}]),
          "--required", "lint,test"), False)
check("a required check skipped is not MERGE",
      run(pr("reqskip", statusCheckRollup=[{"name": "lint", "status": "COMPLETED", "conclusion": "SUCCESS"},
                                         {"name": "test", "status": "COMPLETED", "conclusion": "SKIPPED"}]),
          "--required", "lint,test"), False)
check("head other than the reviewed one is not MERGE", run(pr("head"), "--head", "b" * 40), False)
check("required checks green on the reviewed head is MERGE",
      run(pr("ok", statusCheckRollup=[{"name": "lint", "status": "COMPLETED", "conclusion": "SUCCESS", "workflowName": "ci"},
                                     {"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS", "workflowName": "ci"},
                                     {"name": "docs", "status": "COMPLETED", "conclusion": "SKIPPED"}]),
          "--required", "lint,test", "--head", HEAD), True)
# the reviewed head and the required list are what MERGE is proven against: without them, WAIT
green_pair = [{"name": "lint", "status": "COMPLETED", "conclusion": "SUCCESS"},
         {"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"}]
check("no --head is not MERGE", run(pr("nohead", statusCheckRollup=green_pair), "--required", "lint,test"), False)
check("no --required is not MERGE", run(pr("noreq", statusCheckRollup=green_pair), "--head", HEAD), False)
# two checks with one name (another producer, or a rerun): the green one never hides the other
twin = [{"name": "test", "status": "COMPLETED", "conclusion": "SKIPPED", "workflowName": "fork-ci"},
        {"name": "lint", "status": "COMPLETED", "conclusion": "SUCCESS", "workflowName": "ci"},
        {"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS", "workflowName": "ci"}]
check("a required name with a skipped twin is not MERGE",
      run(pr("twin", statusCheckRollup=twin), "--required", "lint,test", "--head", HEAD), False)
check("a required check pinned to its workflow is MERGE",
      run(pr("pinned", statusCheckRollup=twin), "--required", "ci/lint,ci/test", "--head", HEAD), True)
# the producer of a required check: a context with no workflow can be posted by anyone with write access
anon = [{"name": "lint", "status": "COMPLETED", "conclusion": "SUCCESS", "workflowName": "ci"},
        {"context": "test", "state": "SUCCESS", "targetUrl": "https://ci.example.com/run/7"}]
check("a required check with no producer (a bare status) is not MERGE",
      run(pr("anon", statusCheckRollup=anon), "--required", "lint,test", "--head", HEAD), False)
# the producer of a pinned check is an identity GitHub records, never a URL the poster chooses
# (ship Step 4: a required check proves MERGE only from its known producer)
def api_file(name, obj):
    p = os.path.join(TMP, name + ".json")
    json.dump(obj, open(p, "w"))
    return p


def status(login, state="success", sha=HEAD, url="https://ci.example.com/run/7", at="2026-12-16T10:00:00Z"):
    return {"context": "test", "state": state, "target_url": url, "created_at": at,
            "url": f"https://api.github.com/repos/o/r/statuses/{sha}", "creator": {"login": login}}


real = api_file("st-real", [status("ci-bot")])
check("a status pinned to its creator login is MERGE",
      run(pr("anonpin", statusCheckRollup=anon), "--required", "lint,test@ci-bot", "--statuses", real,
          "--head", HEAD), True)
forged = api_file("st-forged", [status("intruder", at="2026-12-16T11:00:00Z"), status("ci-bot")])
check("a later status from another login, with the URL of the real host, is not MERGE",
      run(pr("anonforged", statusCheckRollup=anon), "--required", "lint,test@ci-bot", "--statuses", forged,
          "--head", HEAD), False)
check("a host pin is no producer: the poster writes the URL",
      run(pr("anonhost", statusCheckRollup=anon), "--required", "lint,test@ci.example.com", "--statuses", forged,
          "--head", HEAD), False)
check("a pin without --statuses or --check-runs is not MERGE",
      run(pr("anonnofile", statusCheckRollup=anon), "--required", "lint,test@ci-bot", "--head", HEAD), False)
stale = api_file("st-stale", [status("ci-bot", sha="b" * 40)])
check("a status of another commit is not MERGE",
      run(pr("anonstale", statusCheckRollup=anon), "--required", "lint,test@ci-bot", "--statuses", stale,
          "--head", HEAD), False)
runs = {"check_runs": [{"name": "test", "status": "completed", "conclusion": "success", "head_sha": HEAD,
                        "app": {"slug": "quality-app"}}]}
app_rollup = [anon[0], {"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"}]
check("a check run pinned to its app slug is MERGE",
      run(pr("apppin", statusCheckRollup=app_rollup), "--required", "lint,test@quality-app",
          "--check-runs", api_file("cr-ok", runs), "--head", HEAD), True)
runs_other = {"check_runs": [dict(runs["check_runs"][0], app={"slug": "other-app"})]}
check("a check run of another app is not MERGE",
      run(pr("appother", statusCheckRollup=app_rollup), "--required", "lint,test@quality-app",
          "--check-runs", api_file("cr-other", runs_other), "--head", HEAD), False)


# ship Step 4: a new review is an action even when all its text is in inline comments (empty body)
def says(name, r, verdict, code):
    ok = f"verdict={verdict}" in r.stdout and r.returncode == code
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({r.returncode} {r.stdout.strip()} {r.stderr.strip()})"))
    if not ok:
        fails.append(name)


def rev(state, at="2026-12-21T10:00:00Z", body=""):
    return [{"body": body, "state": state, "submittedAt": at}]


LAST = ("--since", "2026-12-21T09:00:00Z")
says("a new review with inline comments only is ACT", run(pr("inl", reviews=rev("COMMENTED")), *LAST), "ACT", 1)
says("the same review before the last pass is not new",
     run(pr("inlold", reviews=rev("COMMENTED", "2026-12-21T08:00:00Z")), *LAST), "WAIT", 0)
says("a bare approval is no action", run(pr("appr", reviews=rev("APPROVED")), *LAST), "WAIT", 0)
new = [{"path": "src/a.ts", "line": 4, "created_at": "2026-12-21T10:00:00Z", "user": {"login": "lead"}}]
says("an inline comment under an approval is ACT",
     run(pr("apprinl", reviews=rev("APPROVED")), *LAST, "--inline", api_file("inline", new)), "ACT", 1)
says("an old inline comment is not new",
     run(pr("oldinl"), *LAST, "--inline", api_file("inlineold", [dict(new[0], created_at="2026-12-21T08:00:00Z")])),
     "WAIT", 0)
for bad in ("yesterday", "21/12/2026 09:00", "2026-12-21", "2026-13-40T09:00:00Z"):
    r = run(pr("since", reviews=rev("COMMENTED", body="why?")), "--since", bad)
    ok = r.returncode == 2 and "YYYY-MM-DDTHH:MM:SSZ" in r.stderr and "Traceback" not in r.stderr
    print(("OK   " if ok else "FAIL ") + f"--since {bad} is a usage error" + ("" if ok else f" ({r.returncode} {r.stdout})"))
    if not ok:
        fails.append(bad)
r = run(pr("badinl"), "--inline", api_file("inlinebad", {"message": "Not Found"}))
if r.returncode != 2:
    print("FAIL --inline that is not a list is a usage error"); fails.append("badinl")
r = run(pr("confl", mergeable="CONFLICTING"))
if "Update on the base" not in r.stdout:
    print("FAIL a conflict names the ship item, never its number", r.stdout); fails.append("confl")
sys.exit(1 if fails else 0)
