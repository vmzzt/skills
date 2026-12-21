#!/usr/bin/env python3
"""Deterministic tests of templates/ci/security.yml and templates/pre-commit-config.yaml (no network).

security.yml: every action pinned by a 40-hex commit SHA with the tag in a comment; empty permissions at
the top and `contents: read` in every job; every downloaded binary checked by sha256; each job but
`changes` and `secrets` gated by its path output; and the path rules of the `changes` job, run by bash
on sample file lists, set the right outputs.
pre-commit-config.yaml: gitleaks, detect-private-key and check-added-large-files present with a pinned
rev; the local .env hook blocks a real .env and lets the four template names pass.

Run: python3 -I templates/tests/test_templates.py   (needs PyYAML for the structure checks)
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CI = os.path.join(ROOT, "templates", "ci", "security.yml")
PC = os.path.join(ROOT, "templates", "pre-commit-config.yaml")
fails = []


def check(ok, name):
    print(f"{'OK  ' if ok else 'FAIL'} {name}")
    if not ok:
        fails.append(name)


def main():
    try:
        import yaml
    except ImportError:
        print("FAIL PyYAML missing (pip install pyyaml)")
        return 1
    text = open(CI, encoding="utf-8").read()
    wf = yaml.safe_load(text)
    jobs = wf["jobs"]
    uses = re.findall(r"uses:\s*(\S+)(.*)", text)
    check(uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", u) and re.search(r"#\s*v\d", c)
                       for u, c in uses), f"{len(uses)} uses: pinned by commit SHA with the tag in a comment")
    check(wf.get("permissions") == {}, "top-level permissions are empty")
    check(all(j.get("permissions") == {"contents": "read"} for j in jobs.values()), "every job: contents: read only")
    curls = len(re.findall(r"curl -fsSLo", text))
    check(curls and curls == len(re.findall(r"sha256sum -c -", text)), f"{curls} downloads, each checked by sha256")
    check("${{" not in "".join(s.get("run", "") for j in jobs.values() for s in j.get("steps", [])),
          "no expression inside run: (values pass through env)")
    gated = {k: j.get("if", "") for k, j in jobs.items() if k not in ("changes", "secrets")}
    check(all(f"needs.changes.outputs.{k}" in v or k == "sast" and "outputs.code" in v or k == "actions"
              and "outputs.workflows" in v for k, v in gated.items()), "path jobs gated by their changes output")
    script = next(s["run"] for s in jobs["changes"]["steps"] if s.get("id") == "paths")
    body = script.split("has() {", 1)[1]
    cases = {
        "deps": (["package-lock.json", "svc/requirements-dev.txt", "Cargo.lock", "src/App.csproj"], ["src/package.ts"]),
        "code": (["src/a.ts", "api/main.py", "scripts/x.sh"], ["README.md", "docs/a.png"]),
        "workflows": ([".github/workflows/ci.yml", ".github/actions/setup/action.yml"], ["docs/github.md"]),
        "docker": (["Dockerfile", "api/Dockerfile.prod", "worker.Dockerfile"], ["docs/Dockerfile.md.txt.bak/x"]),
        "iac": (["infra/main.tf", "infra/main.tofu", "infra/main.tf.json", "k8s/deploy.yaml", "docker-compose.yml", "Dockerfile"], ["src/main.ts"]),
    }
    for out, (yes, no) in cases.items():
        for files, want in [([f], "true") for f in yes] + [(no, "false")]:   # each path alone turns the job on
            sh = "files=\"$1\"; base=\"\"\nhas() {" + body.replace('>> "$GITHUB_OUTPUT"', "").split('echo "$files"')[0]
            r = subprocess.run(["bash", "-c", "set -euo pipefail\n" + sh, "x", "\n".join(files)],
                               capture_output=True, text=True)
            got = dict(l.split("=", 1) for l in r.stdout.splitlines() if "=" in l)
            check(got.get(out) == want, f"changes: {out}={want} for {files}")
    pc = yaml.safe_load(open(PC, encoding="utf-8"))
    ids = {h["id"]: r for r in pc["repos"] for h in r["hooks"]}
    check(all(k in ids for k in ("gitleaks", "detect-private-key", "check-added-large-files", "no-real-env-file")),
          "pre-commit: the four hooks are present")
    check(all(re.fullmatch(r"v\d+\.\d+\.\d+", r.get("rev", "")) for r in pc["repos"] if r["repo"] != "local"),
          "pre-commit: every remote repo pinned to a release tag")
    env = next(h for r in pc["repos"] for h in r["hooks"] if h["id"] == "no-real-env-file")
    inc, exc = re.compile(env["files"]), re.compile(env["exclude"])
    blocked = lambda f: bool(inc.search(f)) and not exc.search(f)
    for f in (".env", "app/.env.local", ".env.production"):
        check(blocked(f), f"pre-commit: {f} blocked")
    for f in (".env.example", "app/.env.sample", ".env.template", ".env.dist", ".envrc", "src/env.ts"):
        check(not blocked(f), f"pre-commit: {f} passes")
    print(f"test_templates: {len(fails)} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
