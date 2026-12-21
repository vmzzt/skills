#!/usr/bin/env python3
"""Rules about a change, not about the tree: what its commits say and which files move together.

  record      a core skill gained, lost or changed its description: the change also touches the trigger
              eval record (evals/RESULTS.md or evals/trigger-record-*.json). A run that has to wait is one
              line in evals/RESULTS.md that says so
  subject     every commit subject is a Conventional Commit of a known type; the subjects git writes by
              itself (merge, revert, autosquash) pass
  marks       no commit message carries an AI mark (ship/scripts/ai_marks.sh, the rule of the git hooks)
  start-link  every trigger of `fast-lane` Step 2 has a word of its own, one no other trigger uses, in a
              slow-lane row of START.md. One word is enough: a trigger that loses one of several is not seen

The change is what the branch adds to BASE, committed or not. On BASE itself with a clean tree (a push to
main) it is the last commit.

Usage: tools/check-change.py [--base REF] [--head REF] [--only RULE,RULE] [--repo DIR]
  --base  default: origin/$GITHUB_BASE_REF in the CI of a pull request, else origin/main
  --head  read this commit instead of the working tree, to try the rules on a past change
Exit 0 with no finding, 1 with findings, 2 on a usage error or a git command that failed.
"""
import argparse
import importlib.util
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AI_MARKS = os.path.join(ROOT, "core", "workflow", "ship", "scripts", "ai_marks.sh")
LANE = "core/workflow/fast-lane/SKILL.md"
TYPES = ("feat", "fix", "docs", "test", "refactor", "perf", "build", "ci", "chore", "style", "revert")
CONVENTIONAL = re.compile(r"(?:%s)(?:\([^()]+\))?!?: \S" % "|".join(TYPES))
WRITTEN_BY_GIT = re.compile(r"Merge (?:branch|branches|remote-tracking branch|pull request|tag|commit) |"
                            r"Merge [0-9a-f]{7,40} into [0-9a-f]{7,40}$|(?:Revert|Reapply) \"|(?:fixup|squash|amend)! ")
CORE_SKILL = re.compile(r"core/[^/]+/([^/]+)/SKILL\.md")
RECORD = re.compile(r"evals/(?:RESULTS\.md|trigger-record-[^/]+\.json)")


class Failed(Exception):
    """A question that could not be answered: never read as a clean change."""


def command(cwd, *cmd, stdin=None):
    r = subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True, text=True)
    if r.returncode:
        raise Failed(f"{' '.join(cmd[:4])}: {(r.stderr.strip() or 'failed').splitlines()[0]}")
    return r.stdout


class Change:
    def __init__(self, repo, base, head):
        self.repo, self.uncommitted = repo, head is None
        self.head = self.commit(head or "HEAD")
        try:
            self.base = self.git("merge-base", self.commit(base), self.head).strip()
        except Failed as e:
            raise Failed(f"{e} (no common history: a shallow clone needs git fetch --unshallow, in CI fetch-depth: 0)") from None
        self.commits = self.git("rev-list", f"{self.base}..{self.head}").split()
        dirty = self.uncommitted and self.git("status", "--porcelain").strip()
        if not self.commits and not dirty:
            self.commits = [self.head]
            parents = self.git("rev-list", "--parents", "-n", "1", self.head).split()[1:]
            self.base = parents[0] if parents else self.git("hash-object", "-t", "tree", os.devnull).strip()

    def git(self, *args):
        return command(self.repo, "git", *args)

    def commit(self, ref):
        try:
            return self.git("rev-parse", "--verify", "--quiet", ref + "^{commit}").strip()
        except Failed:
            raise Failed(f"no commit '{ref}' in {self.repo}") from None

    def files(self):
        if not self.uncommitted:
            return set(self.git("diff", "--name-only", "--no-renames", self.base, self.head).splitlines())
        return set((self.git("diff", "--name-only", "--no-renames", self.base)
                    + self.git("ls-files", "--others", "--exclude-standard")).splitlines())

    def before(self, path):
        return self.at(self.base, path)

    def after(self, path):
        if not self.uncommitted:
            return self.at(self.head, path)
        try:
            with open(os.path.join(self.repo, path), encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def at(self, tree, path):
        listed = self.git("ls-tree", "--name-only", tree, "--", path).strip()
        return self.git("show", f"{tree}:{path}") if listed else None


def load_lint():
    spec = importlib.util.spec_from_file_location("lint_skills", os.path.join(ROOT, "tools", "lint-skills.py"))
    lint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lint)
    return lint


def record(change):
    frontmatter = load_lint().frontmatter

    def description(text):
        fields = frontmatter(text)[0] if text else None
        return " ".join(fields.get("description", "").split()) if fields else None

    files = change.files()
    moved = sorted(m[1] for m in map(CORE_SKILL.fullmatch, files)
                   if m and description(change.before(m[0])) != description(change.after(m[0])))
    if moved and not any(RECORD.fullmatch(f) for f in files):
        yield (f"the description of {', '.join(moved)} changed and no eval record did. Run tools/trigger-eval.py "
               f"--skills {','.join(moved)} and write the result in evals/RESULTS.md, or write there that the run is pending")


def subject(change):
    for sha in change.commits:
        text = change.git("log", "-1", "--format=%s", sha).rstrip("\n")
        if not (CONVENTIONAL.match(text) or WRITTEN_BY_GIT.match(text)):
            yield f"{sha[:7]} \"{text[:80]}\": write \"type(scope): what changed\", with a type of {', '.join(TYPES)}"


def marks(change):
    for sha in change.commits:
        message = change.git("log", "-1", "--format=%x01%n%B", sha)
        for line in command(change.repo, "bash", AI_MARKS, "--commits", stdin=message).splitlines():
            yield f"{sha[:7]} carries an AI mark, \"{line.strip()[:60]}\": take the line out of the message"


def words(text):
    """Words that carry meaning: four letters or more, or an acronym (QA, CI, API)."""
    return {w.lower() for w in re.findall(r"[A-Za-z0-9]+", text) if len(w) > 3 or (len(w) > 1 and w.isupper())}


def triggers(text):
    """{number: name} of the first table of `fast-lane` Step 2."""
    step = re.search(r"^## Step 2\..*?(?=^## |\Z)", text or "", re.M | re.S)
    table = re.search(r"^\| # \| Trigger \|.*\n(?:\|.*\n)+", step[0], re.M) if step else None
    return dict(re.findall(r"^\|\s*(\d+)\s*\|([^|]+)\|", table[0], re.M)) if table else {}


def start_link(change):
    names = {n: words(name) for n, name in triggers(change.after(LANE)).items()}
    rows = [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in (change.after("START.md") or "").splitlines() if line.startswith("|")]
    slow = words(" ".join(r[0] for r in rows if len(r) > 1 and r[1].startswith("slow")))
    if not names or not slow:
        yield f"nothing to compare: {len(names)} triggers read in {LANE} Step 2, {len(slow)} words in the slow-lane rows of START.md"
        return
    same = lambda a, b: a == b or (min(len(a), len(b)) > 3 and (a.startswith(b) or b.startswith(a)))
    for n, own in names.items():
        own = own - set().union(*(other for m, other in names.items() if m != n))
        if not any(same(a, b) for a in own for b in slow):
            yield (f"trigger {n} of `fast-lane` Step 2 has no counterpart in the slow-lane rows of START.md section 2: "
                   f"add it there with one of its own words ({', '.join(sorted(own))})")


RULES = {"record": record, "subject": subject, "marks": marks, "start-link": start_link}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base", default="origin/" + (os.environ.get("GITHUB_BASE_REF") or "main"))
    p.add_argument("--head")
    p.add_argument("--only", default=",".join(RULES))
    p.add_argument("--repo", default=ROOT)
    a = p.parse_args(argv)
    picked = a.only.split(",")
    unknown = sorted(set(picked) - set(RULES))
    if unknown:
        p.error(f"unknown rule {', '.join(unknown)}; the rules are {', '.join(RULES)}")
    try:
        change = Change(a.repo, a.base, a.head)
        found = [f"FAIL {name}: {message}" for name in picked for message in RULES[name](change)]
    except (Failed, OSError) as e:
        print(f"check-change: {e}", file=sys.stderr)
        return 2
    print("\n".join(found + [f"change rules: {len(found)} findings, {len(change.commits)} commits since {change.base[:7]}"]))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
