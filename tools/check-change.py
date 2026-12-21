#!/usr/bin/env python3
"""Rules about a change, not about the tree: what its commits say and which files move together.

  record      a core skill gained, lost or changed its description: the change also touches the trigger
              eval record (evals/RESULTS.md or evals/trigger-record-*.json). A run that has to wait is one
              line in evals/RESULTS.md that says so
  subject     every commit subject passes the rule of ship/scripts/ship_check.sh, read from that file: a
              Conventional Commit of any lowercase type, or a subject git writes by itself, no final period
  marks       no commit message carries an AI mark (ship/scripts/ai_marks.sh, the rule of the git hooks)
  start-link  every trigger of `fast-lane` Step 2 has its phrase in a slow-lane row of START.md, tied by its
              number in brackets after the phrase ("task back from QA [12]"), once. The rule sees a trigger or a
              phrase that appears, goes away or is renumbered, never what a phrase says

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
SHIP_CHECK = os.path.join(ROOT, "core", "workflow", "ship", "scripts", "ship_check.sh")
LANE = "core/workflow/fast-lane/SKILL.md"
TEST_MERGE = re.compile(r"Merge [0-9a-f]{40} into [0-9a-f]{40}")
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
        # the CI of a pull request checks out a merge that GitHub makes for the run: it is not in the branch
        if len(self.commits) > 1 and TEST_MERGE.fullmatch(self.git("log", "-1", "--format=%s", self.head).strip()):
            self.commits.remove(self.head)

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


def subject_pattern():
    """The one definition of a good subject: the line conv='...' of ship_check.sh."""
    with open(SHIP_CHECK, encoding="utf-8") as f:
        lines = re.findall(r"^conv='(.+)'$", f.read(), re.M)
    if len(lines) != 1:
        raise Failed(f"{len(lines)} lines conv='...' in {os.path.relpath(SHIP_CHECK, ROOT)}, expected 1")
    return re.compile(lines[0])


def subject(change):
    good = subject_pattern()
    for sha in change.commits:
        text = change.git("log", "-1", "--format=%s", sha).rstrip("\n")
        if text and (not good.search(text) or text.endswith(".")):
            yield f"{sha[:7]} \"{text[:80]}\": write \"type(scope): what changed\" (feat, fix, docs ...), with no final period"


def marks(change):
    for sha in change.commits:
        message = change.git("log", "-1", "--format=%x01%n%B", sha)
        for line in command(change.repo, "bash", AI_MARKS, "--commits", stdin=message).splitlines():
            yield f"{sha[:7]} carries an AI mark, \"{line.strip()[:60]}\": take the line out of the message"


def triggers(text):
    """The numbers of the first table of `fast-lane` Step 2, in order."""
    step = re.search(r"^## Step 2\..*?(?=^## |\Z)", text or "", re.M | re.S)
    table = re.search(r"^\| # \| Trigger \|.*\n(?:\|.*\n)+", step[0], re.M) if step else None
    return re.findall(r"^\|\s*(\d+)\s*\|", table[0], re.M) if table else []


def phrases(text):
    """[(number, phrase)] of the slow-lane rows of START.md: the text between one number and the next."""
    found = []
    for line in (text or "").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) > 1 and cells[1].startswith("slow"):
            parts = re.split(r"\[(\d+)\]", cells[0])
            found += [(number, phrase.strip(" ,;")) for phrase, number in zip(parts[::2], parts[1::2])]
    return found


def start_link(change):
    wanted, found = triggers(change.after(LANE)), phrases(change.after("START.md"))
    if not wanted or not found:
        yield f"nothing to compare: {len(wanted)} triggers read in {LANE} Step 2, {len(found)} numbered phrases in the slow-lane rows of START.md"
        return
    for n in wanted:
        mine = [phrase for number, phrase in found if number == n]
        if len(mine) != 1 or not re.search(r"[A-Za-z]{2}", mine[0]):
            have = "an empty phrase" if len(mine) == 1 else f"{len(mine)} phrases"
            yield (f"trigger {n} of `fast-lane` Step 2 has {have} in the slow-lane row of START.md section 2: "
                   f"write it there once, followed by [{n}]")
    for n in sorted({number for number, _ in found} - set(wanted), key=int):
        yield f"START.md section 2 names a trigger [{n}] that `fast-lane` Step 2 does not have"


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
