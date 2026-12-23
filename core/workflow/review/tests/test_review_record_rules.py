#!/usr/bin/env python3
"""review_record.py refuses what the rules of review do not allow: fewer than three reviewers at R3,
an R3 with no repository, a second round that holds for a reason outside the list, a follow-up with no owner, a fix
confirmed by someone who did not ask for it. Nothing is written in `.git` when the folder is outside it.

Run: python3 -I core/workflow/review/tests/test_review_record_rules.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
RECORD = os.path.join(SCRIPTS, "review_record.py")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
           GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")


class Rules(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.d = os.path.join(self.t.name, "records")
        self.wt = os.path.join(self.t.name, "wt")
        os.mkdir(self.wt)
        self.git("init", "-q", "-b", "main")
        self.commit(0)
        self.git("checkout", "-q", "-b", "feat")
        os.mkdir(self.d)
        with open(os.path.join(self.d, "reviews.jsonl"), "w", encoding="utf-8") as f:    # round 2 comes after a round 1
            f.write('{"hash": "first", "verdict": "merge-with-fixes", "round": 1, "risk": "R2"}\n')

    def git(self, *args):
        return subprocess.run(["git", "-C", self.wt, *args], check=True, capture_output=True, text=True, env=ENV).stdout

    def commit(self, n):
        with open(os.path.join(self.wt, "report.py"), "w") as f:
            f.write("".join(f"row_{i} = {i}\n" for i in range(n)) or "\n")
        self.git("add", "-A")
        self.git("commit", "-qm", f"{n} rows")

    def run_it(self, *args):
        r = subprocess.run([sys.executable, "-I", RECORD, self.d, *args], capture_output=True, text=True, env=ENV)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout + r.stderr

    def record(self, *extra, h="h1", verdict="merge", rnd="1", risk="R3", repo=True):
        where = ("--repo", self.wt, "--base", "main") if repo else ()
        return self.run_it("record", "--hash", h, "--verdict", verdict, "--round", rnd, "--risk", risk, *where, *extra)

    def saved(self):
        path = os.path.join(self.d, "reviews.jsonl")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return [x for x in map(json.loads, f) if x["hash"] != "first"]

    def test_r3_needs_three_different_reviewers(self):
        self.commit(61)
        for names in ("r1", "r1,r2", "r1,r1,r1", ""):     # three seats are three different reviewers
            with self.subTest(names=names):
                code, out = self.record("--reviewers", names)
                self.assertEqual(code, 3, out)
                self.assertIn("3 different --reviewers", out)
                self.assertEqual(self.saved(), [])
        code, out = self.record("--reviewers", "spec,guard,security")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.saved()[-1]["seats"], "3")

    def test_an_excepted_path_never_lowers_the_seats_of_r3(self):
        """Three read the code; what comes later under an --except path is new code for three readers too."""
        for globs, name, text in ((("src/**",), "src/app.py", "import os\nos.system(charge())\n"),
                                  ((".github/**",), ".github/workflows/a.yml", "permissions:\n  contents: write\n"),
                                  (("tests/**", "docs/**"), "docs/server/app.js", "route('/admin', allUsers);\n"),
                                  (("tests/**", "docs/**"), "tests/t.py", "assert True\n")):
            with self.subTest(name=name, globs=globs):
                self.d = os.path.join(self.t.name, name.replace("/", "-"))
                self.git("checkout", "-q", "-B", "feat", "main")
                self.commit(5)
                excepts = ("--owner-ok", "22/12 20:00", *[x for g in globs for x in ("--except", g)])
                self.assertEqual(self.record("--reviewers", "spec,guard,security", *excepts)[0], 0)
                os.makedirs(os.path.join(self.wt, os.path.dirname(name)), exist_ok=True)
                with open(os.path.join(self.wt, name), "w") as f:
                    f.write(text)
                self.git("add", "-A")
                self.git("commit", "-qm", "later")
                check = ("check", "--hash", "h2", "--repo", self.wt, "--base", "main")
                code, out = self.record("--reviewers", "r1", *excepts, h="h2", rnd="2")
                self.assertEqual(code, 3, out)
                self.assertNotEqual(self.run_it(*check)[0], 0)
                self.assertEqual(self.record("--reviewers", "spec,guard,security", *excepts, h="h2", rnd="2")[0], 0)
                self.assertEqual(self.run_it(*check)[0], 0)

    def test_r3_without_the_repository_is_refused(self):
        """Nothing was measured: neither one name, nor three, nor a held round is a record of R3."""
        for extra in (("--reviewers", "r1"), (), ("--reviewers", "spec,guard,security"), ("--patch-id", "a" * 40)):
            with self.subTest(extra=extra):
                code, out = self.record(*extra, repo=False)
                self.assertEqual(code, 3, out)
                self.assertIn("--repo <worktree> --base <base-ref>", out)
                self.assertEqual(self.saved(), [])

    def test_a_record_below_r3_and_an_old_one_are_as_before(self):
        self.commit(61)
        self.assertEqual(self.record("--reviewers", "r1", risk="R2")[0], 0)
        self.assertNotIn("seats", self.saved()[-1])
        self.assertEqual(self.record("--reviewers", "r1", h="h3", risk="R2", repo=False), (0, "recorded: round 1 merge for h3\n"))
        with open(os.path.join(self.d, "reviews.jsonl"), "a", encoding="utf-8") as f:   # written before this rule
            f.write('{"hash": "h2", "verdict": "merge", "round": 1, "risk": "R3", "owner_ok": "08/12 11:00"}\n')
        self.assertEqual(self.run_it("check", "--hash", "h2"), (0, "review valid: round 1 merge R3 for h2\n"))

    def test_a_critical_holds_in_any_round_and_is_never_a_follow_up(self):
        """review Step 3: Block is any Critical, also one that round 1 did not see."""
        self.commit(5)
        code, out = self.record("--holds", "critical", rnd="2", verdict="block", risk="R2")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.saved()[-1]["holds"], "critical")
        for item in ("Important: retry-after header - ana", "Optional: critical path is slow - ana"):
            with self.subTest(item=item):
                self.assertEqual(self.record("--follow-up", item, rnd="2", risk="R2")[0], 0)
        kept = len(self.saved())
        for item in ("Critical: x - ana", "[Critical] x - ana", "**Critical** x - ana", "**Critical**: x - ana", "Critical - rce in import - ana",
                     "Crítico - vaza dado - ana", "CRITICAL rce in import - ana", "Severity: Critical, rce - ana",
                     "severidade: crítica, vaza dado - ana", "1. Critical: x - ana", "Critical (rce) in import - ana", "P0 x - ana",
                     "import route (crítico) - ana", "rename the helper - ana", "important x - ana", "Importantly: x - ana"):
            for rnd in ("1", "2"):
                with self.subTest(rnd=rnd, item=item):
                    code, out = self.record("--follow-up", item, rnd=rnd, risk="R2")
                    self.assertEqual(code, 3, out)
                    for form in ("Important: <item> - <owner>", "Optional: <item> - <owner>", "--holds critical"):
                        self.assertIn(form, out)
                    self.assertEqual(len(self.saved()), kept)

    def test_round_two_holds_only_for_the_named_reasons(self):
        self.commit(5)
        for verdict in ("block", "merge-with-fixes"):
            with self.subTest(verdict=verdict):
                code, out = self.record(rnd="2", verdict=verdict, risk="R2")
                self.assertEqual(code, 3, out)
                for reason in ("critical", "regression", "data", "fix-failed", "--follow-up"):
                    self.assertIn(reason, out)
                self.assertEqual(self.saved(), [])
        for reason in ("regression", "data", "fix-failed"):
            self.assertEqual(self.record("--holds", reason, rnd="2", verdict="block", risk="R2")[0], 0)
            self.assertEqual(self.saved()[-1]["holds"], reason)
        self.assertEqual(self.record("--holds", "naming", rnd="2", verdict="block", risk="R2")[0], 2)
        self.assertEqual(self.record("--holds", "data", rnd="2", risk="R2")[0], 2, "a merge holds nothing")
        self.assertEqual(self.record("--holds", "data", verdict="block", risk="R2")[0], 2, "round 1 has its own verdict table")
        self.assertEqual(self.record(verdict="block", risk="R2")[0], 0)
        self.assertEqual(self.record(rnd="3", risk="R2")[0], 3)

    def test_a_follow_up_names_its_owner(self):
        self.commit(5)
        for text in ("Optional: rename the helper", "Optional: rename the helper - ", "Optional: - platform team"):
            with self.subTest(text=text):
                code, out = self.record("--follow-up", text, rnd="2", risk="R2")
                self.assertEqual(code, 2, out)
                self.assertIn("owner", out)
                self.assertEqual(self.saved(), [])
        kept = ["Optional: rename the helper - platform team", "Important: retry-after header - api owner"]
        self.assertEqual(self.record("--follow-up", kept[0], "--follow-up", kept[1], rnd="2", risk="R2")[0], 0)
        code, out = self.run_it("check", "--hash", "h1", "--repo", self.wt, "--base", "main")
        self.assertEqual(code, 0, out)
        for text in kept:
            self.assertIn(f"follow-up: {text}", out)

    def test_the_fix_is_confirmed_by_the_same_reviewer(self):
        self.commit(61)
        three = ("--reviewers", "spec,guard,security")
        held = "held-hash" + "0" * 55
        self.assertEqual(self.record(*three, "--holds", "fix-failed", h=held, rnd="2", verdict="block")[0], 0)
        self.commit(62)
        code, out = self.record("--reviewers", "guard", "--confirms", held, h="h9", rnd="1")
        self.assertEqual(code, 2, out)                      # the confirmation is a step of round 2
        code, out = self.record("--reviewers", "fresh", "--confirms", held, h="h9", rnd="2")
        self.assertEqual(code, 3, out)
        self.assertIn("guard", out)                         # says who can confirm
        for other in ("other", "held", "held-hash-2"):      # a short piece of a hash names nothing
            self.assertEqual(self.record("--reviewers", "guard", "--confirms", other, h="h9", rnd="2")[0], 3)
        self.assertEqual(len(self.saved()), 1)
        code, out = self.record("--reviewers", "guard", "--confirms", held[:12], "--owner-ok", "22/12 20:30", h="h9", rnd="2")  # as `record` prints it
        self.assertEqual(code, 0, out)
        self.assertEqual((self.saved()[-1]["round"], self.saved()[-1]["confirms"]), (2, held[:12]))
        self.assertTrue(self.saved()[-1]["seats"].startswith("3"), self.saved()[-1])
        code, out = self.record("--reviewers", "guard", "--confirms", "h9", h="h10", rnd="2")
        self.assertEqual(code, 3, "a merge verdict holds nothing to confirm")

    def test_round_one_does_not_merge_with_an_important_open(self):
        """review Step 3: Merge is only Optional; an Important is fixed in this PR, or it blocks (audit of 22/12)."""
        self.commit(5)
        item = "Important: refund runs twice on retry - bob"
        code, out = self.record("--reviewers", "a", "--follow-up", item, risk="R2")
        self.assertEqual((code, self.saved()), (3, []), out)
        for way in ("merge-with-fixes", "block", "round 1"):
            self.assertIn(way, out)
        self.assertEqual(self.record("--follow-up", "Optional: rename - bob", "--follow-up", item, risk="R2")[0], 3)
        self.assertEqual(self.record("--follow-up", "Optional: rename - bob", risk="R2")[0], 0)
        self.assertEqual(self.record("--follow-up", item, verdict="merge-with-fixes", risk="R2")[0], 0)
        self.assertEqual(self.record("--follow-up", item, rnd="2", risk="R2")[0], 0)

    def test_round_two_comes_after_a_round_one(self):
        self.commit(5)
        os.remove(os.path.join(self.d, "reviews.jsonl"))
        for verdict, extra in (("merge", ()), ("block", ("--holds", "data"))):
            code, out = self.record(*extra, rnd="2", verdict=verdict, risk="R2")
            self.assertEqual((code, self.saved()), (3, []), out)
            self.assertIn("no round 1", out)
            self.assertIn(self.d, out)
        self.assertEqual(self.record(verdict="merge-with-fixes", risk="R2")[0], 0)
        self.assertEqual(self.record(h="h2", rnd="2", risk="R2")[0], 0)

    def test_a_records_folder_outside_leaves_git_untouched(self):
        self.commit(5)
        before = self.git_folder(stale=True)
        self.assertEqual(self.record(risk="R1")[0], 0)
        self.assertEqual(self.run_it("check", "--hash", "h2", "--repo", self.wt, "--base", "main")[0], 0)
        self.assertEqual(self.git_folder(), before)

    def git_folder(self, stale=False):
        """name -> bytes of every file under .git; stale: git would refresh its index on the next look."""
        if stale:
            path = os.path.join(self.wt, "report.py")
            os.utime(path, (1000000000, 1000000000))
        found = {}
        for top, _, names in os.walk(os.path.join(self.wt, ".git")):
            for name in names:
                with open(os.path.join(top, name), "rb") as f:
                    found[os.path.join(top, name)] = f.read()
        return found


if __name__ == "__main__":
    unittest.main(verbosity=1)
