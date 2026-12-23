#!/usr/bin/env python3
"""Merges a pull request only when its CI, its verdict and its reviewer hold for the current head.

Usage: merge-pr.py --repo OWNER/REPO --pr N [--subject TEXT] [--body TEXT | --body-file FILE]
                   [--method squash|merge|rebase] [--dry-run]
                   [--revisor-externo "WHO and LINK"] [--ok-dono "SENTENCE and DATE"]

It reads GitHub by the REST API (gh api) and merges when all of this is true:
  1. the PR is open and not a draft, and every check run and status of the head is green (at least one);
  2. the last review opens with the line APROVADO and has one line `Head: <sha>` with the current head;
     nothing came after it (a CHANGES_REQUESTED review, a comment that opens with MUDANÇAS NECESSÁRIAS);
  3. the reviewer is a local agent with its own transcript: it called review or secure-review, cites this
     PR, its last verdict on this head (the verdict line, then `Head: <sha>`, in one text) is APROVADO, and
     it is neither the author (it edited no file of the PR outside a throwaway clone, and none of its git
     commands made a commit of the PR) nor the main session that launched an author.
The merge is pinned to the checked sha: a push in between makes GitHub refuse it.

Two exits, each written to <state>/merge-exceptions.md, which the owner reads, before the merge:
  --revisor-externo  replaces rule 3: a reviewer in the cloud, on another machine or tool, or a person
                     (needs a link)
  --ok-dono          replaces rules 2 and 3 with the words of the owner (needs a date, dd/mm)
No exit covers a CI that is not green.

Environment: SKILLS_GH (the gh command), SKILLS_TRANSCRIPTS_DIR (folders of transcripts, separated by the
path separator; default $CLAUDE_CONFIG_DIR/projects, else ~/.claude/projects), SKILLS_STATE_DIR.
Exit 0 merged (or --dry-run: would merge); 1 refused, with each reason; 2 usage error, gh or log failure.
"""
import argparse
import datetime as dt
import glob
import json
import mmap
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "harness"))
from agent_state import state_dir  # noqa: E402
from entry_gate import MAKES_COMMITS, repository, temp_folders  # noqa: E402
from shell_words import commands  # noqa: E402

REVIEW_SKILLS = {"review", "secure-review"}
AGAINST = "MUDANÇAS NECESSÁRIAS"
HEAD_LINE = re.compile(r"^Head:\s*([0-9a-f]{40})\s*$", re.M)


class Failure(Exception):
    """A usage error, or something the tool could not read or write: exit 2."""


def gh(*args):
    try:
        r = subprocess.run([os.environ.get("SKILLS_GH") or "gh", "api", *args], capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            return json.loads(r.stdout)
        why = r.stderr.strip()
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        why = type(e).__name__
    raise Failure(f"gh api {args[0]}: {why[:300]}")


def pages(path, key=None):
    out, page = [], 1
    while True:
        data = gh(f"{path}?per_page=100&page={page}")
        part = data[key] if key else data
        out += part
        if len(part) < 100:
            return out
        page += 1


def when(text):
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


# --- rule 1 -------------------------------------------------------------------------------------------
def ci_problems(base, head):
    runs = pages(f"{base}/commits/{head}/check-runs", "check_runs")
    statuses = pages(f"{base}/commits/{head}/status", "statuses")
    results = [(r["name"], r["conclusion"] or r["status"]) for r in runs] + [(s["context"], s["state"]) for s in statuses]
    if all(result in ("neutral", "skipped") for _, result in results):
        return ["no CI result on the head"]
    return [f"CI is not green, {name}: {result}" for name, result in results
            if result not in ("success", "neutral", "skipped")]


# --- rule 2 -------------------------------------------------------------------------------------------
def verdict_problems(base, number, head):
    reviews = [r for r in pages(f"{base}/pulls/{number}/reviews")
               if r["state"] != "PENDING" and (r["body"] or r["state"] != "COMMENTED")]
    if not reviews:
        return ["no review with a verdict"]
    last = sorted(reviews, key=lambda r: r["submitted_at"])[-1]
    body = (last["body"] or "").replace("\r\n", "\n")
    if last["state"] in ("CHANGES_REQUESTED", "DISMISSED") or body.split("\n")[0].rstrip() != "APROVADO":
        return [f"the last review does not open with the line APROVADO (state {last['state']}): {last['html_url']}"]
    if set(HEAD_LINE.findall(body)) != {head}:
        return [f"the last review does not approve this head (needs one line \"Head: {head}\"): {last['html_url']}"]
    later = [c for c in pages(f"{base}/issues/{number}/comments")
             if c["created_at"] >= last["submitted_at"] and (c["body"] or "").lstrip().startswith(AGAINST)]
    return [f"a comment after the approval asks for changes ({len(later)})"] if later else []


# --- rule 3 -------------------------------------------------------------------------------------------
def strings(value):
    if isinstance(value, str):
        yield value
    for v in value.values() if isinstance(value, dict) else value if isinstance(value, list) else ():
        yield from strings(v)


def git_verb(words):
    if os.path.basename(words[0]) != "git":
        return ""
    return next((w for w in words[1:] if w in MAKES_COMMITS), "")


def cites_by_number(words, repo, number):
    """"yes" for `gh pr <verb> N` with this repository, "maybe" with none named, "" for anything else."""
    if os.path.basename(words[0]) != "gh" or words[1:2] != ["pr"] or str(number) not in words[2:]:
        return ""
    named = [w.split("=", 1)[1] if "=" in w else "".join(words[i + 1:i + 2]) for i, w in enumerate(words)
             if w in ("-R", "--repo") or w.startswith("--repo=")]
    return "maybe" if not named else "yes" if named[-1].lower() == repo.lower() else ""


def read_transcript(path, repo, number, head, files, commit_times):
    """What one transcript did about the PR: {"author": why or "", "problem": why it is no reviewer or ""}."""
    link = re.compile(rf"{re.escape(repo)}/pulls?/{number}(?!\d)", re.I)
    verdict = re.compile(rf"(?:^|[\n'\"])(APROVADO|{AGAINST})(?:\s|\\n)+Head:\s*{head}")
    called = cites = numbered = names_repo = wrote_head = False
    last_verdict = ""
    git_calls, author = {}, ""
    with open(path, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            cites = cites or bool(link.search(raw))
            names_repo = names_repo or repo.lower() in raw.lower()
            try:
                entry = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(entry, dict) or entry.get("type") not in ("assistant", "user"):
                continue
            content = (entry.get("message") or {}).get("content")
            for block in content if isinstance(content, list) else ():
                if not isinstance(block, dict):
                    continue
                if entry.get("type") == "assistant" and block.get("type") in ("text", "tool_use"):
                    for text in strings(block.get("input") or block.get("text")):
                        last_verdict = (verdict.findall(text) or [last_verdict])[-1]
                        wrote_head |= bool(re.search(r"Head:\s*[0-9a-f]{40}", text))
                if block.get("type") == "tool_result" and block.get("tool_use_id") in git_calls:
                    start = git_calls.pop(block["tool_use_id"])
                    if any(start - 1 <= t <= when(entry["timestamp"]) + 1 for t in commit_times):
                        author = "made a commit of this PR"
                if block.get("type") != "tool_use":
                    continue
                name, data = block.get("name"), block.get("input") or {}
                if name == "Skill":
                    called = called or str(data.get("skill")).rsplit(":", 1)[-1] in REVIEW_SKILLS
                elif name in ("Write", "Edit", "NotebookEdit"):
                    file = str(data.get("file_path") or data.get("notebook_path"))
                    if any(file.endswith("/" + f) for f in files) and not throwaway(file):
                        author = "edited a file of this PR"
                elif name == "Bash":
                    text = str(data.get("command"))
                    run = [c.words for c in commands(text, None)] if "git" in text or "gh" in text else []
                    how = {cites_by_number(words, repo, number) for words in run}
                    cites, numbered = cites or "yes" in how, numbered or "maybe" in how
                    if any(map(git_verb, run)):
                        git_calls[block.get("id")] = when(entry["timestamp"])
    problem = author and f"is an author: it {author}"
    return {"author": author, "problem": review_problem(called, cites or numbered and names_repo, wrote_head, last_verdict) or problem}


def review_problem(called, cites, wrote_head, last_verdict):
    """What its review of this head lacks, or ""."""
    if not called:
        return "never called review or secure-review"
    if not cites:
        return "does not cite this PR"
    if not wrote_head:
        return ("called the skill and cites this PR, but no text it wrote has `Head: <sha>` in full: the reviewer writes the"
                " verdict again with the 40 digits typed out, never a shell variable")
    return "" if last_verdict == "APROVADO" else "did not write an APROVADO verdict for this head"


def throwaway(file):
    folder = os.path.realpath(os.path.dirname(file))
    in_temp = any(folder == t or folder.startswith(t + os.sep) for t in temp_folders())
    return in_temp and not repository(folder)


def local_reviewer_problems(base, repo, number, head):
    default = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "projects")
    roots = (os.environ.get("SKILLS_TRANSCRIPTS_DIR") or default).split(os.pathsep)
    commit_times = [when(c["commit"]["committer"]["date"]) for c in pages(f"{base}/pulls/{number}/commits")]
    files = [f["filename"] for f in pages(f"{base}/pulls/{number}/files")]
    since, notes = max(commit_times), []
    for path in sorted(p for root in roots for p in glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True)):
        if os.path.getsize(path) == 0 or os.path.getmtime(path) < since:
            continue
        with open(path, "rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as data:
            if data.find(head.encode()) < 0:
                continue
        pr = (repo, number, head, files, commit_times)
        why = read_transcript(path, *pr)["problem"]
        # a main session is no reviewer of what its own subagents wrote
        launched = [] if why else glob.glob(os.path.join(path[:-6], "subagents", "**", "*.jsonl"), recursive=True)
        if any(read_transcript(p, *pr)["author"] for p in launched if os.path.getmtime(p) >= min(commit_times)):
            why = "is the conductor of an author"
        if not why:
            return []
        notes.append(f"{os.path.basename(path)[:-6]} {why}")
    return ["no local transcript is an independent reviewer of this head"
            + (": " + "; ".join(notes[:8]) if notes else "")]


# --- merge ---------------------------------------------------------------------------------------------
def log_exit(repo, number, head, kind, text, result):
    file = os.path.join(state_dir(), "merge-exceptions.md")
    cells = [dt.datetime.now().astimezone().isoformat(timespec="minutes"), f"{repo}#{number}", head, kind, text, result]
    try:
        os.makedirs(os.path.dirname(file), mode=0o700, exist_ok=True)
        new = not os.path.exists(file)
        with os.fdopen(os.open(file, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as fh:
            if new:
                fh.write("| When | PR | Head | Exit | Text | Result |\n|---|---|---|---|---|---|\n")
            fh.write("| " + " | ".join(re.sub(r"\s+", " ", c).replace("|", "/") for c in cells) + " |\n")
    except OSError as e:
        raise Failure(f"cannot write the log of exits {file}: {type(e).__name__}") from None


def merge(args, pr, head):
    base = f"repos/{args.repo}"
    exits = [(k, v) for k, v in (("revisor-externo", args.revisor_externo), ("ok-dono", args.ok_dono)) if v]
    for kind, text in exits:
        log_exit(args.repo, args.pr, head, kind, text, "merging")
    done = gh(f"{base}/pulls/{args.pr}/merge", "-X", "PUT", "-f", "sha=" + head, "-f", "merge_method=" + args.method,
              "-f", "commit_title=" + (args.subject or f"{pr['title']} (#{args.pr})"),
              "-f", "commit_message=" + (args.body or "Pull request: " + pr["html_url"]))
    if not done.get("merged"):
        raise Failure(f"GitHub did not merge: {done.get('message')}")
    for kind, text in exits:
        log_exit(args.repo, args.pr, head, kind, text, "merged as " + done["sha"])
    print(f"merged {args.repo}#{args.pr} at {head} as {done['sha']}")


def parse(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--pr", required=True, type=int)
    ap.add_argument("--subject")
    ap.add_argument("--body")
    ap.add_argument("--body-file")
    ap.add_argument("--method", choices=["squash", "merge", "rebase"], default="squash")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--revisor-externo")
    ap.add_argument("--ok-dono")
    args = ap.parse_args(argv)
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo):
        ap.error("--repo is OWNER/REPO")
    if args.revisor_externo is not None and not re.search(r"\S+\s+.*https?://\S+|https?://\S+\s+\S+", args.revisor_externo):
        ap.error("--revisor-externo names who reviewed and has a link")
    if args.ok_dono is not None and not re.search(r"\b\d{1,2}/\d{1,2}\b", args.ok_dono):
        ap.error("--ok-dono has the sentence of the owner and its date (dd/mm)")
    if args.body_file:
        try:
            with open(args.body_file, encoding="utf-8") as fh:
                args.body = fh.read().strip()
        except OSError as e:
            ap.error(f"--body-file: {type(e).__name__}")
    return args


def main(argv):
    args = parse(argv)
    base = f"repos/{args.repo}"
    try:
        pr = gh(f"{base}/pulls/{args.pr}")
        head = pr["head"]["sha"]
        problems = ["the PR is not open"] if pr["state"] != "open" else []
        problems += ["the PR is a draft"] if pr["draft"] else []
        problems += ci_problems(base, head)
        if args.ok_dono is None:
            problems += verdict_problems(base, args.pr, head)
            if args.revisor_externo is None:
                problems += local_reviewer_problems(base, args.repo, args.pr, head)
        if problems:
            print(f"refused {args.repo}#{args.pr} at {head}:\n" + "\n".join("  - " + p for p in problems))
            return 1
        if args.dry_run:
            print(f"would merge {args.repo}#{args.pr} at {head}")
            return 0
        merge(args, pr, head)
        return 0
    except Failure as e:
        print(f"merge-pr: {e}", file=sys.stderr)
    except (KeyError, TypeError) as e:
        print(f"merge-pr: unexpected data ({type(e).__name__}: {e})", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
