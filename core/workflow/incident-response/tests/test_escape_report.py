"""Tests of scripts/escape_report.py: escape rate per risk level and review type.

Expected values come from the rule of the skill (incident-response Step 7: every production bug traced
to its PR, rate = escapes / merged PRs of the cell, a cell above the threshold keeps human review, a
cell with too few PRs is not decided, an escape outside the log is listed, never dropped), computed by
hand here, never from the script's output.

Run: python3 -I core/workflow/incident-response/tests/test_escape_report.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "escape_report.py")


def merged(pr, level, review, date="2026-11-10", sha=None):
    return {"date": date, "ticket": f"TRK-{pr}", "pr": f"https://git.example.com/a/b/pull/{pr}",
            "merge_sha": sha or f"sha{pr}", "level_final": level, "review": {"type": review}, "result": "merged"}


def esc(bug, pr=None, sha=None, date="2026-12-01", traced="bisect", evidence="first bad commit"):
    return {"date": date, "bug": bug, "pr": f"https://git.example.com/a/b/pull/{pr}" if pr else None,
            "origin_sha": sha, "traced_by": traced, "evidence": evidence}


class EscapeReport(unittest.TestCase):
    def run_report(self, log, escapes, *extra):
        with tempfile.TemporaryDirectory() as t:
            lp, ep = os.path.join(t, "log.jsonl"), os.path.join(t, "esc.jsonl")
            for path, rows in ((lp, log), (ep, escapes)):
                with open(path, "w", encoding="utf-8") as f:
                    f.writelines(json.dumps(r) + "\n" for r in rows)
            r = subprocess.run([sys.executable, "-I", SCRIPT, "--escapes", ep, "--log", lp, *extra],
                               capture_output=True, text=True)
            return r.returncode, r.stdout + r.stderr

    def test_rate_per_cell_and_decision(self):
        # Wilson 95% by hand: 8 of 40 -> 10.5% to 34.8% (lower bound above 5%: recommend);
        # 0 of 100 -> 0.0% to 3.7% (upper bound under 5%: holds); 1 of 10 is not conclusive (next test)
        log = [merged(i, "R2", "agent") for i in range(1, 41)]
        log += [merged(i, "R1", "agent") for i in range(41, 141)]
        log += [merged(i, "R2", "both") for i in range(141, 151)]
        log += [merged(i, "R0", "agent") for i in range(151, 154)]
        escapes = [esc(f"bug-{i}", pr=i) for i in range(1, 8)] + [esc("bug-sha", sha="sha8", traced="blame")]
        escapes.append(esc("bug-both", pr=141))
        code, out = self.run_report(log, escapes)
        self.assertEqual(code, 0, out)
        self.assertIn("| R2 | agent | 40 | 8 | 20.0% | 10.5% to 34.8% | recommend to the owner: human review at this level |", out)
        self.assertIn("| R1 | agent | 100 | 0 | 0.0% | 0.0% to 3.7% | agent review holds; keep measuring |", out)
        self.assertIn("| R2 | both | 10 | 1 | 10.0% |", out)
        self.assertIn("| R0 | agent | 3 | 0 | 0.0% | 0.0% to 56.2% | too few PRs to decide |", out)

    def test_one_escape_among_ten_is_not_evidence(self):
        code, out = self.run_report([merged(i, "R2", "agent") for i in range(1, 11)], [esc("bug-a", pr=1)])
        self.assertEqual(code, 0, out)
        self.assertNotIn("recommend to the owner:", out.split("|---|")[-1])
        self.assertIn("not conclusive; keep measuring", out)

    def test_reopened_line_counts_as_merged(self):
        log = [merged(i, "R1", "agent") for i in range(1, 11)]
        log[0]["result"] = "reopened"
        code, out = self.run_report(log, [esc("bug-a", pr=1)], "--min-prs", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("| R1 | agent | 10 | 1 | 10.0% |", out)

    def test_later_reopened_line_keeps_the_first_merge_date(self):
        # merged 2026-12-01, bug seen 2026-12-05, the ticket reopened 2026-12-06: still one escape of that PR
        log = [merged(i, "R1", "agent") for i in range(1, 11)]
        log[0]["date"] = "2026-12-01"
        again = dict(log[0], date="2026-12-06", result="reopened")
        code, out = self.run_report(log + [again], [esc("bug-a", pr=1, date="2026-12-05")], "--min-prs", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("| R1 | agent | 10 | 1 | 10.0% |", out)

    def test_escape_outside_the_log_is_listed_not_dropped(self):
        code, out = self.run_report([merged(1, "R1", "agent")], [esc("bug-x", pr=99), esc("bug-y", traced="unknown", evidence="")])
        self.assertEqual(code, 0, out)
        self.assertIn("not in the wave log (level and review unknown): 1", out)
        self.assertIn("bug-x -> https://git.example.com/a/b/pull/99", out)
        self.assertIn("origin unknown: 1", out)

    def test_traced_without_evidence_fails(self):
        code, out = self.run_report([merged(1, "R1", "agent")], [esc("bug-a", pr=1, evidence="")])
        self.assertEqual(code, 1, out)
        self.assertIn("needs the evidence line", out)

    def test_pr_merged_after_the_bug_is_refused(self):
        code, out = self.run_report([merged(1, "R1", "agent", date="2026-12-05")], [esc("bug-a", pr=1, date="2026-12-01")])
        self.assertEqual(code, 1, out)
        self.assertIn("after the bug was seen", out)

    def test_window_counts_only_merges_inside_it(self):
        log = [merged(1, "R0", "agent", date="2026-10-01"), merged(2, "R0", "agent", date="2026-11-15")]
        code, out = self.run_report(log, [], "--since", "2026-11-01", "--min-prs", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("| R0 | agent | 1 | 0 | 0.0% |", out)

    def test_two_bugs_of_one_pr_are_one_escape(self):
        # the rate is PRs that escaped over merged PRs: 4 bugs of PR 1 in 20 PRs is 1/20 = 5.0%, no recommendation
        code, out = self.run_report([merged(i, "R2", "agent") for i in range(1, 21)], [esc(f"bug-{i}", pr=1) for i in range(4)])
        self.assertEqual(code, 0, out)
        self.assertIn("| R2 | agent | 20 | 1 | 5.0% |", out)
        self.assertIn("not conclusive; keep measuring |", out)

    def test_more_bugs_than_prs_is_not_a_traceback(self):
        code, out = self.run_report([merged(1, "R2", "agent")], [esc("bug-a", pr=1), esc("bug-b", pr=1)])
        self.assertEqual(code, 0, out)
        self.assertIn("| R2 | agent | 1 | 1 | 100.0% |", out)

    def test_pr_merged_before_the_window_is_not_missing_from_the_log(self):
        log = [merged(1, "R1", "agent", date="2026-11-20"), merged(2, "R1", "agent", date="2026-12-05")]
        code, out = self.run_report(log, [esc("bug-a", pr=1, date="2026-12-10")], "--since", "2026-12-01", "--until", "2026-12-31")
        self.assertEqual(code, 0, out)
        self.assertIn("not in the wave log (level and review unknown): 0", out)
        self.assertIn("merged outside the window: 1", out)
        self.assertIn("(merged 2026-11-20)", out)
        self.assertIn("| R1 | agent | 1 | 0 | 0.0% |", out)

    def test_broken_level_outside_the_window_does_not_stop_the_report(self):
        old = dict(merged(1, "R1", "agent", date="2025-01-01"), level_final=None)
        code, out = self.run_report([old, merged(2, "R1", "agent", date="2026-12-05")], [], "--since", "2026-12-01")
        self.assertEqual(code, 0, out)

    def test_short_origin_sha_joins_the_full_merge_sha(self):
        full = "4be19a0" + "c" * 33
        code, out = self.run_report([merged(1, "R1", "agent", sha=full)], [esc("bug-a", sha="4be19a0")])
        self.assertEqual(code, 0, out)
        self.assertIn("| R1 | agent | 1 | 1 | 100.0% |", out)

    def test_ambiguous_short_sha_is_listed_apart(self):
        log = [merged(i, "R1", "agent", sha="4be19a0" + str(i) * 33) for i in (1, 2)]
        code, out = self.run_report(log, [esc("bug-a", sha="4be19a0")])
        self.assertEqual(code, 0, out)
        self.assertIn("not in the wave log (level and review unknown): 1", out)

    def test_wrong_types_are_invalid_records_never_a_traceback(self):
        good = merged(1, "R1", "agent")
        for log, escapes in (([dict(good, review="agent")], []), ([dict(good, pr=["x"])], []),
                             ([good], [dict(esc("bug-a"), pr=["x"])]), ([good], [esc("bug-a", sha=1234567)])):
            code, out = self.run_report(log, escapes)
            self.assertEqual(code, 1, out)
            self.assertNotIn("Traceback", out)
            self.assertIn("FAIL ", out)

    def test_usage_errors(self):
        code, out = self.run_report([], [], "--since", "01/11/2026")
        self.assertEqual(code, 2, out)
        r = subprocess.run([sys.executable, "-I", SCRIPT, "--escapes", "/nonexistent", "--log", "/nonexistent"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stderr)


class EscapeCommands(unittest.TestCase):
    """references/escape.md: the bisect and the commit to PR commands, run as written on a repository
    where commit GUILTY of PR 2 broke app.txt and the regression test was written later."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="escape-cmd-")
        self.repo = os.path.join(self.dir, "repo")
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        self.commit("start", {"app.txt": "ok\n", "tests/reg.sh": "true\n"})
        self.git("tag", "good")
        self.pr(1, [("innocent 1", {"i1": "x"}), ("innocent 1b", {"i1": "y"})])
        self.pr(2, [("GUILTY", {"app.txt": "bug\n"}), ("after guilty", {"i2": "x", "tests/reg.sh": "true # touched\n"})])
        self.pr(3, [("innocent 3", {"i3": "x"})])
        self.commit("feat: squash (#4)", {"sq": "x"})
        self.git("tag", "bad")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "-C", self.repo, *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, subject, files):
        for name, text in files.items():
            p = os.path.join(self.repo, name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.write(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", subject)

    def pr(self, n, commits):
        self.git("checkout", "-q", "-b", f"b{n}")
        for subject, files in commits:
            self.commit(subject, files)
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", f"Merge pull request #{n} from t/b{n}", f"b{n}")

    def block(self, word, values):
        doc = open(os.path.join(HERE, "references", "escape.md"), encoding="utf-8").read()
        found = [b for b in re.findall(r"```bash\n(.*?)```", doc, re.S) if word in b]
        self.assertEqual(len(found), 1, f"one block with {word}")
        text = found[0]
        for k, v in values.items():
            text = text.replace(f"<{k}>", v)
        self.assertNotRegex(text, r"<[a-z][^>]*>")
        r = subprocess.run(["bash", "-c", text], cwd=self.repo, capture_output=True, text=True)
        return r.stdout + r.stderr

    def sha(self, subject):
        return self.git("log", "bad", "--format=%H", f"--grep=^{subject}$")

    def test_bisect_names_the_guilty_commit(self):
        # once with the test in a file old commits already track, once in a file that did not exist
        reg = os.path.join(self.dir, "saved_test")
        with open(reg, "w") as f:
            f.write("grep -q ok app.txt\n")
        for n, path in enumerate(("tests/reg.sh", "tests/new.sh")):
            out = self.block("git bisect run", {"bad tag": "bad", "last good tag": "good", "saved test": reg, "test path": path,
                                                "build": "true", "run only that test": f"sh {path}", "worktree": f"../bisect{n}"})
            self.assertRegex(out, self.sha("GUILTY") + " is the first '?bad'? commit", path)  # newer git quotes the term

    def test_origin_older_than_the_last_good_tag_maps_to_its_own_pr(self):
        # git blame can land before the tag taken as good: the first PR after that tag is innocent
        self.git("tag", "later-good", self.git("log", "bad", "--format=%H", "--grep=^Merge pull request #1 "))
        out = self.block("--first-parent", {"origin sha": self.sha("innocent 1"), "last good tag": "later-good", "bad tag": "bad"})
        self.assertIn("Merge pull request #1 ", out)

    def test_every_origin_commit_maps_to_its_pr(self):
        for subject, want in (("innocent 1", "Merge pull request #1 "), ("innocent 1b", "Merge pull request #1 "),
                              ("GUILTY", "Merge pull request #2 "), ("innocent 3", "Merge pull request #3 "),
                              ("feat: squash (#4)", "feat: squash (#4)")):
            out = self.block("--first-parent", {"origin sha": self.sha(subject), "last good tag": "good", "bad tag": "bad"})
            self.assertIn(want, out + " ", subject)


if __name__ == "__main__":
    unittest.main(verbosity=1)
