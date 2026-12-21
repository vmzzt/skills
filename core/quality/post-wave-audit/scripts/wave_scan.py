#!/usr/bin/env python3
"""List the merges of an integrated range and the files more than one merge touched.

Usage: wave_scan.py --repo DIR --base REF [--head REF] [--json]
  --base  the tag or SHA before the wave (exclusive); --head defaults to HEAD.
Reads only (git log, git diff). Exit 0 with the report; exit 2 on a usage error (bad ref, no repo).
Facts only: whether an interaction is a bug is the reviewer's judgment (SKILL.md Step 3).
"""
import json
import re
import subprocess
import sys

SENSITIVE = re.compile(r"(^|/)(migrations?|schema|db)/|\.sql$|(^|/)(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|"
                       r"Cargo\.lock|poetry\.lock|go\.sum|Gemfile\.lock)$|(^|/)\.github/workflows/|(^|/)\.agent/")
PR = re.compile(r"\(#(\d+)\)\s*$|^Merge pull request #(\d+)")


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if r.returncode:
        print(f"wave_scan: git {' '.join(args[:2])} failed: {r.stderr.strip() or 'bad repo'}", file=sys.stderr)
        sys.exit(2)
    return r.stdout


def scan(repo, base, head):
    for ref in (base, head):
        ok = subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "-q", ref + "^{commit}"], capture_output=True)
        if ok.returncode:
            print(f"wave_scan: unknown ref {ref}", file=sys.stderr)
            sys.exit(2)
    log = git(repo, "log", "--first-parent", "--reverse", "--format=%H%x09%s", f"{base}..{head}")
    merges, touched = [], {}
    for line in filter(None, log.splitlines()):
        sha, subject = line.split("\t", 1)
        m = PR.search(subject)
        pr = (m.group(1) or m.group(2)) if m else sha[:7]
        files = [f for f in git(repo, "diff", "--name-only", f"{sha}^1", sha).splitlines() if f]
        merges.append({"sha": sha[:12], "pr": pr, "subject": subject, "files": len(files)})
        for f in files:
            touched.setdefault(f, []).append(pr)
    shared = {f: p for f, p in sorted(touched.items()) if len(set(p)) > 1}
    return {
        "range": f"{base}..{head}",
        "merges": merges,
        "shared": shared,
        "reverts": [m["pr"] for m in merges if m["subject"].lower().startswith("revert")],
        "duplicate_subjects": sorted({m["subject"] for m in merges if [x["subject"] for x in merges].count(m["subject"]) > 1}),
        "sensitive": {f: p for f, p in sorted(touched.items()) if SENSITIVE.search(f)},
        "changelog_prs": [p for f, ps in touched.items() if f.lower().endswith("changelog.md") for p in ps],
    }


def text(d):
    out = [f"range {d['range']}: {len(d['merges'])} merge(s)"]
    if len(d["merges"]) > 3:
        out.append("batch over 3 tickets: audit mandatory before push")
    out += [f"  #{m['pr']} {m['sha']} {m['subject']} ({m['files']} files)" for m in d["merges"]]
    out.append(f"files touched by more than one merge: {len(d['shared'])}")
    out += [f"  {f}: " + " ".join(f"#{p}" for p in ps) for f, ps in d["shared"].items()]
    if d["reverts"]:
        out.append("reverts: " + " ".join(f"#{p}" for p in d["reverts"]))
    if d["duplicate_subjects"]:
        out.append("same subject twice: " + "; ".join(d["duplicate_subjects"]))
    out.append("schema, lockfile, workflow or profile files touched: " + (", ".join(d["sensitive"]) or "none"))
    out.append("changelog touched by: " + (" ".join(f"#{p}" for p in d["changelog_prs"]) or "no merge"))
    return "\n".join(out)


def usage(msg=""):
    print((msg + "\n" if msg else "") + "usage: wave_scan.py [--repo DIR] --base REF [--head REF] [--json]", file=sys.stderr)
    return 2


def main():
    argv = sys.argv[1:]
    if argv in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    opts, i, as_json = {}, 0, False
    while i < len(argv):
        a = argv[i]
        if a == "--json":
            as_json = True
        elif a in ("--repo", "--base", "--head") and i + 1 < len(argv):
            if a in opts:
                return usage(f"{a} given twice")
            opts[a] = argv[i + 1]
            i += 1
        else:
            return usage(f"unknown or incomplete option {a}")
        i += 1
    if "--base" not in opts:
        return usage("--base is required")
    d = scan(opts.get("--repo", "."), opts["--base"], opts.get("--head", "HEAD"))
    print(json.dumps(d, indent=2) if as_json else text(d))
    return 0


if __name__ == "__main__":
    sys.exit(main())
