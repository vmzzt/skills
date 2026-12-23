#!/usr/bin/env python3
"""Tests of tools/merge-pr.py: a pull request merges only when CI, verdict and reviewer hold for its head.

Source of every rule: the owner's conductor (21/12, redesign after review 1 of PR 111) and the six cases
that review proved the old gate let through. gh is the one double (a script that answers REST paths from
a file and logs each call); transcripts are synthetic files in the layout of Claude Code.

Run: python3 -I tools/test-merge-pr.py
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "merge-pr.py")
HEAD, OLD = "a" * 40, "b" * 40
OK_BODY = "APROVADO\nHead: %s\n\nNo findings." % HEAD
FAKE_GH = """#!%s
import json, os, sys
a = sys.argv[1:]
open(os.environ["FAKE_LOG"], "a").write(json.dumps(a) + "\\n")
data = json.load(open(os.environ["FAKE_DATA"]))
path = next(x for x in a if x.startswith("repos/"))
key, _, query = path.partition("?")
if key not in data: sys.stderr.write("gh: Not Found (HTTP 404)"); sys.exit(1)
out = data[key]
if "page=" in query and "page=1" not in query.split("&"): out = {"check_runs": []} if isinstance(out, dict) else []
print(json.dumps(out))
""" % sys.executable


class MergePr(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="merge-pr-"))
        self.gh, self.log = os.path.join(self.dir, "gh"), os.path.join(self.dir, "log")
        with open(self.gh, "w") as f:
            f.write(FAKE_GH)
        os.chmod(self.gh, stat.S_IRWXU)
        self.state = os.path.join(self.dir, "state")
        self.pr = {"number": 12, "state": "open", "draft": False, "title": "feat: x", "html_url": "https://github.com/o/r/pull/12",
                   "head": {"sha": HEAD, "ref": "feat/x"}, "merged": False}
        self.checks = [{"name": "verify", "status": "completed", "conclusion": "success"}]
        self.statuses, self.comments = [], []
        self.reviews = [self.review(OK_BODY)]
        self.files = [{"filename": "src/a.py"}]
        self.commits = [{"sha": HEAD, "commit": {"committer": {"date": "2026-12-21T10:00:00Z"}}}]
        self.transcript("rev", self.reviewer())

    @staticmethod
    def review(body, state="COMMENTED", at="2026-12-21T12:00:00Z"):
        return {"body": body, "state": state, "submitted_at": at, "html_url": "https://github.com/o/r/pull/12#r"}

    # --- transcripts ------------------------------------------------------------------------------
    def reviewer(self, skill="review", pr="https://github.com/o/r/pull/12", head=HEAD, verdict="APROVADO"):
        return [("Skill", {"skill": skill}, "ok"), ("Bash", {"command": "gh pr diff " + pr}, "diff of " + head),
                ("Write", {"file_path": "/tmp/v.md", "content": "%s\nHead: %s\n" % (verdict, head)}, "ok")]

    def transcript(self, name, calls, sub=True, at="2026-12-21T11:%02d:00.000Z"):
        folder = os.path.join(self.dir, "projects", "-w", *(["s1", "subagents", "workflows", "wf_1"] if sub else []))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, ("agent-" if sub else "") + name + ".jsonl"), "w") as f:
            # real transcripts hold copies of the request with no timestamp: they are no call of the agent
            f.write(json.dumps({"type": "api-request-blob", "message": {"content": [
                {"type": "tool_use", "id": "b", "name": "Bash", "input": {"command": "git commit -m x"}}]}}) + "\n")
            for n, (tool, data, result) in enumerate(calls):
                f.write(json.dumps({"type": "assistant", "timestamp": at % n, "cwd": "/w/r", "message": {"content": [
                    {"type": "tool_use", "id": "t%d" % n, "name": tool, "input": data}]}}, ensure_ascii=False) + "\n")
                f.write(json.dumps({"type": "user", "timestamp": at % n, "message": {"content": [
                    {"type": "tool_result", "tool_use_id": "t%d" % n, "content": result}]}}) + "\n")

    # --- run ------------------------------------------------------------------------------------------
    def run_tool(self, *args, repo="o/r", pr="12"):
        base, data = "repos/o/r/", os.path.join(self.dir, "data.json")
        with open(data, "w") as f:
            json.dump({base + "pulls/12": self.pr, base + "pulls/12/reviews": self.reviews,
                       base + "issues/12/comments": self.comments, base + "pulls/12/files": self.files,
                       base + "pulls/12/commits": self.commits, base + "commits/%s/check-runs" % HEAD: {"check_runs": self.checks},
                       base + "commits/%s/status" % HEAD: {"statuses": self.statuses},
                       base + "pulls/12/merge": {"merged": True, "sha": "c" * 40}}, f)
        open(self.log, "w").close()
        env = {"PATH": os.environ.get("PATH", ""), "SKILLS_GH": self.gh, "FAKE_DATA": data, "FAKE_LOG": self.log,
               "SKILLS_STATE_DIR": self.state, "SKILLS_TRANSCRIPTS_DIR": os.path.join(self.dir, "projects"),
               "SKILLS_GATE_TEMP": "/tmp"}
        r = subprocess.run([sys.executable, "-I", SCRIPT, "--repo", repo, "--pr", pr, *args], capture_output=True,
                           text=True, env=env)
        self.assertNotIn("Traceback", r.stderr)
        with open(self.log) as f:
            self.puts = [c for c in map(json.loads, f) if "PUT" in c]
        return r

    def merged(self, *args):
        r = self.run_tool(*args)
        self.assertEqual((r.returncode, len(self.puts)), (0, 1), r.stdout + r.stderr)
        return self.puts[0]

    def refused(self, why, *args):
        r = self.run_tool(*args)
        self.assertEqual((r.returncode, self.puts), (1, []), r.stdout + r.stderr)
        self.assertIn(why, r.stdout)

    # --- the good path ----------------------------------------------------------------------------------
    def test_merges_the_checked_head(self):
        put = self.merged()
        self.assertIn("sha=" + HEAD, put)
        self.assertIn("merge_method=squash", put)
        self.assertIn("commit_title=feat: x (#12)", put)
        # an explicit message: the default of GitHub collects co-author lines from the commits
        self.assertTrue(any(a.startswith("commit_message=") for a in put))

    def test_subject_and_body_of_the_squash(self):
        put = self.merged("--subject", "fix: y", "--body", "why it matters")
        self.assertIn("commit_title=fix: y", put)
        self.assertIn("commit_message=why it matters", put)

    def test_dry_run_checks_and_merges_nothing(self):
        r = self.run_tool("--dry-run")
        self.assertEqual((r.returncode, self.puts), (0, []))

    # --- state of the PR and CI ----------------------------------------------------------------------------
    def test_a_closed_or_draft_pr_is_refused(self):
        self.pr["state"] = "closed"
        self.refused("not open")
        self.pr.update(state="open", draft=True)
        self.refused("draft")

    def test_ci_must_be_green_on_the_head(self):
        for bad, why in (([], "no CI"), ([{"name": "v", "status": "in_progress", "conclusion": None}], "v: in_progress"),
                         ([{"name": "v", "status": "completed", "conclusion": "failure"}], "v: failure"),
                         ([{"name": "v", "status": "completed", "conclusion": "skipped"}], "no CI")):
            self.checks = bad
            self.refused(why)
            self.refused(why, "--ok-dono", "pode mesclar, 21/12")  # no exit covers a red CI
        self.checks = [{"name": "v", "status": "completed", "conclusion": "success"}]
        self.statuses = [{"context": "ext", "state": "pending"}]
        self.refused("ext: pending")

    # --- the verdict ------------------------------------------------------------------------------------------
    def test_the_last_review_must_approve_this_head(self):
        for body in ("APROVADO\nHead: " + OLD, "APROVADO\nno head", "APROVADO COM RESSALVAS\nHead: " + HEAD,
                     "MUDANÇAS NECESSÁRIAS\nHead: " + HEAD, "Looks good\nAPROVADO\nHead: " + HEAD,
                     "APROVADO\nHead: %s\nHead: %s" % (OLD, HEAD)):
            self.reviews = [self.review(body)]
            self.refused("last review")
        self.reviews = []
        self.refused("no review")

    def test_nothing_against_it_after_the_approval(self):
        for later in (self.review("MUDANÇAS NECESSÁRIAS\nHead: " + HEAD, at="2026-12-21T13:00:00Z"),
                      self.review("", "CHANGES_REQUESTED", at="2026-12-21T13:00:00Z")):
            self.reviews = [self.review(OK_BODY), later]
            self.refused("last review")
        self.reviews = [self.review(OK_BODY)]
        self.comments = [{"body": "MUDANÇAS NECESSÁRIAS: missed one", "created_at": "2026-12-21T13:00:00Z"}]
        self.refused("after the approval")
        self.comments[0]["created_at"] = self.reviews[0]["submitted_at"]  # the same second: refused
        self.refused("after the approval")
        self.comments[0]["created_at"] = "2026-12-21T09:00:00Z"
        self.merged()

    def test_a_dismissed_approval_is_not_one(self):
        self.reviews = [self.review(OK_BODY, "DISMISSED")]
        self.refused("last review")

    def test_an_empty_review_of_inline_comments_does_not_hide_the_approval(self):
        self.reviews.append(self.review("", at="2026-12-21T13:00:00Z"))
        self.merged()

    # --- who reviewed --------------------------------------------------------------------------------------------
    def only(self, calls, name="x", **kw):
        subprocess.run(["rm", "-r", os.path.join(self.dir, "projects")], check=True)
        self.transcript(name, calls, **kw)

    def test_the_reviewer_needs_its_own_review_of_this_pr(self):
        for calls, why in ((self.reviewer(skill="tdd"), "review"), (self.reviewer(pr="https://github.com/o/r/pull/120"), "cite"),
                           (self.reviewer(verdict="MUDANÇAS NECESSÁRIAS"), "verdict"), (self.reviewer(head=OLD), "no local")):
            self.only(calls)
            self.refused(why)
        for skill in ("secure-review", "plugin:review"):
            self.only(self.reviewer(skill=skill))
            self.merged()
        self.only(self.reviewer(), sub=False)
        self.merged()

    def test_a_verdict_with_the_sha_in_a_variable_says_what_to_write(self):
        """The review was posted with `Head: $H`: GitHub got the sha, the transcript never did. Still refused."""
        for head in ("$H", "${HEAD}", "$(git rev-parse HEAD)", HEAD[:12]):
            calls = self.reviewer()[:2] + [("Bash", {"command": 'gh pr review 12 --body "APROVADO\nHead: %s"' % head}, "ok")]
            with self.subTest(head):
                self.only(calls)
                self.refused("no text it wrote has `Head: <sha>` in full")
                self.refused("never a shell variable")
        self.only(self.reviewer()[:2])      # no verdict at all: the same thing to do
        self.refused("no text it wrote has `Head: <sha>` in full")

    def test_the_verdict_is_for_this_head_in_one_block(self):
        # review 2, finding 3: approved another PR and only looked at this one
        look = ("Bash", {"command": "gh pr view 12 --repo o/r"}, "https://github.com/o/r/pull/12 " + HEAD)
        self.only(self.reviewer(pr="https://github.com/o/r/pull/7", head=OLD) + [look])
        self.refused("did not write an APROVADO verdict")
        # asked for changes on this head; the approval is a fixture it wrote
        fixture = ("Write", {"file_path": "/tmp/t.py", "content": "body = 'APROVADO\\nHead: %s'" % OLD}, "ok")
        self.only(self.reviewer(verdict="MUDANÇAS NECESSÁRIAS") + [fixture])
        self.refused("did not write an APROVADO verdict")
        # the last verdict on this head is the one that counts
        self.only(self.reviewer() + self.reviewer(verdict="MUDANÇAS NECESSÁRIAS"))
        self.refused("did not write an APROVADO verdict")
        self.only(self.reviewer(verdict="MUDANÇAS NECESSÁRIAS") + self.reviewer())
        self.merged()

    def test_the_conductor_of_an_author_is_no_reviewer(self):
        # review 2, finding 4: session S launched the author, then reviews and approves it
        commit = ("Bash", {"command": "cd /w/gone && git commit -qm x"}, "")
        self.only(self.reviewer(), sub=False, name="s1")
        self.transcript("author", [commit], at="2026-12-21T10:%02d:00.000Z")
        self.refused("conductor of an author")
        self.only(self.reviewer(), sub=False, name="s1")
        self.transcript("helper", [("Bash", {"command": "ls"}, "")])
        self.merged()
        # a subagent of that session is still an independent reviewer
        self.only([commit], name="author", at="2026-12-21T10:%02d:00.000Z")
        self.transcript("rev", self.reviewer())
        self.merged()

    def test_a_number_cites_only_its_repository(self):
        def look(flags):
            return [("Skill", {"skill": "review"}, "ok"), ("Bash", {"command": "gh pr view 12" + flags}, HEAD),
                    ("Write", {"file_path": "/tmp/v.md", "content": OK_BODY}, "in o/r")]
        self.only(look(" -R x/y"))
        self.refused("cite")
        for flags in (" -R o/r", " --repo=O/R", ""):
            self.only(look(flags))
            self.merged()

    def test_an_author_never_approves_itself(self):
        commit = ("Bash", {"command": "cd /w/gone && git commit -qm x"}, "")
        # the commit of the PR was made at 10:00:00; this transcript ran git commit at that moment
        self.only([commit] + self.reviewer(), at="2026-12-21T10:%02d:00.000Z")
        self.refused("author")
        self.only(self.reviewer() + [("Edit", {"file_path": "/w/gone/src/a.py"}, "ok")])
        self.refused("author")
        # another file, and a commit at another time (a throwaway clone), are not this PR
        self.only(self.reviewer() + [("Edit", {"file_path": "/w/other/b.py"}, "ok"), commit])
        self.merged()

    def test_a_reviewer_that_edits_a_throwaway_clone_is_no_author(self):
        self.only(self.reviewer() + [("Edit", {"file_path": "/tmp/clone/src/a.py"}, "ok")])
        self.merged()

    # --- the two exits ---------------------------------------------------------------------------------------------
    def exits(self):
        with open(os.path.join(self.state, "merge-exceptions.md"), encoding="utf-8") as f:
            return f.read()

    def test_an_outside_reviewer_is_named_and_logged(self):
        subprocess.run(["rm", "-r", os.path.join(self.dir, "projects")], check=True)
        self.refused("no local")
        self.merged("--revisor-externo", "cloud agent https://example.com/run/1")
        for part in ("o/r#12", HEAD, "https://example.com/run/1", "c" * 40):
            self.assertIn(part, self.exits())
        self.reviews = []  # the verdict is still needed
        self.refused("no review", "--revisor-externo", "cloud agent https://example.com/run/1")

    def test_the_owner_ok_replaces_the_review_and_is_logged(self):
        self.reviews = []
        self.merged("--ok-dono", "pode mesclar o 12 | 21/12")
        self.assertIn("pode mesclar o 12", self.exits())
        self.assertEqual(os.stat(os.path.join(self.state, "merge-exceptions.md")).st_mode & 0o777, 0o600)

    def test_an_exit_that_cannot_be_logged_does_not_merge(self):
        open(self.state, "w").close()
        r = self.run_tool("--ok-dono", "pode mesclar 21/12")
        self.assertEqual((r.returncode, self.puts), (2, []))

    def test_usage(self):
        for args, kw in ((["--ok-dono", "sim"], {}), (["--revisor-externo", "alguém"], {}), ([], {"repo": "o"}), ([], {"pr": "x"}),
                         ([], {"pr": "99"})):
            r = self.run_tool(*args, **kw)
            self.assertEqual((r.returncode, self.puts), (2, []), args)


if __name__ == "__main__":
    unittest.main(verbosity=1)
