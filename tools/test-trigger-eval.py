#!/usr/bin/env python3
"""Tests of tools/trigger-eval.py with a fake judge (no model call, no network): consent to the outside
judge, empty and unparsed replies, skills without F or N rows, the missing `claude` CLI, the threshold.

Usage: tools/test-trigger-eval.py   (no arguments; verify.sh runs it)
Exit 0 when every case passed, 1 when a case failed, 2 on a usage error.
"""
import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("trigger_eval", os.path.join(HERE, "trigger-eval.py"))
te = importlib.util.module_from_spec(spec)
spec.loader.exec_module(te)

CASES_OK = """# cases

| id | request | expected |
|---|---|---|
| F1 | "fix the bug" | fires `alpha` |
| N1 | "write a poem" | does NOT fire |
"""
CASES_NO_N = """# cases

| id | request | expected |
|---|---|---|
| F1 | "fix the bug" | fires `beta` |
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        for name, cases in (("alpha", CASES_OK), ("beta", CASES_OK)):
            self.skill(name, cases.replace("`alpha`", f"`{name}`"))
        os.makedirs(os.path.join(self.d, "install"))
        with open(os.path.join(self.d, "install", "roles.claude-code.yaml"), "w") as f:
            f.write("mechanical: m-small\n")
        self.env = {k: os.environ.pop(k, None) for k in ("TYPESAFE_API_KEY", "SKILLS_EXTERNAL_JUDGE")}
        self.orig = (te.ask, te.ask_jev, te.shutil.which, te.subprocess.run)
        self.calls = []
        te.shutil.which = lambda n: "/bin/claude"

        def fake_claude(model, cat, request, timeout):
            self.calls.append("claude")
            return "alpha" if "bug" in request else "none"

        def fake_jev(model, cat, request, timeout):
            self.calls.append("jev")
            return "alpha" if "bug" in request else "none"
        te.ask, te.ask_jev = fake_claude, fake_jev

    def tearDown(self):
        te.ask, te.ask_jev, te.shutil.which, te.subprocess.run = self.orig
        for k, v in self.env.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
        shutil.rmtree(self.d)

    def skill(self, name, cases):
        sd = os.path.join(self.d, "core", "workflow", name)
        os.makedirs(sd, exist_ok=True)
        with open(os.path.join(sd, "SKILL.md"), "w") as f:
            f.write(f"---\nname: {name}\ndescription: Fixes bugs. Use when asked.\n---\nbody\n")
        os.makedirs(os.path.join(self.d, "evals", name), exist_ok=True)
        with open(os.path.join(self.d, "evals", name, "cases.md"), "w") as f:
            f.write(cases)

    def main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = te.main(["--root", self.d, "--skills", "alpha", *args])
        return rc, out.getvalue(), err.getvalue()


class Consent(Base):
    def test_key_alone_does_not_call_the_outside_judge(self):
        os.environ["TYPESAFE_API_KEY"] = "k"
        rc, out, _ = self.main()
        self.assertEqual(rc, 0)
        self.assertEqual(set(self.calls), {"claude"})
        self.assertIn("judge claude", out)

    def test_opt_in_with_key_uses_the_outside_judge(self):
        os.environ["TYPESAFE_API_KEY"] = "k"
        os.environ["SKILLS_EXTERNAL_JUDGE"] = "jev"
        rc, out, _ = self.main()
        self.assertEqual(rc, 0)
        self.assertEqual(set(self.calls), {"jev"})

    def test_opt_in_without_key_falls_back_to_local(self):
        os.environ["SKILLS_EXTERNAL_JUDGE"] = "jev"
        self.assertEqual(self.main()[0], 0)
        self.assertEqual(set(self.calls), {"claude"})

    def test_explicit_judge_jev_needs_only_the_key(self):
        os.environ["TYPESAFE_API_KEY"] = "k"
        self.assertEqual(self.main("--judge", "jev")[0], 0)
        self.assertEqual(set(self.calls), {"jev"})

    def test_off_blocks_even_an_explicit_judge_jev(self):
        os.environ["TYPESAFE_API_KEY"] = "k"
        os.environ["SKILLS_EXTERNAL_JUDGE"] = "off"
        rc, _, err = self.main("--judge", "jev")
        self.assertEqual(rc, 2)
        self.assertIn("off", err)
        self.assertEqual(self.calls, [])

    def test_off_with_auto_uses_local(self):
        os.environ["TYPESAFE_API_KEY"] = "k"
        os.environ["SKILLS_EXTERNAL_JUDGE"] = "off"
        self.assertEqual(self.main()[0], 0)
        self.assertEqual(set(self.calls), {"claude"})


class Replies(Base):
    def run_claude(self, stdout, code=0):
        te.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, code, stdout, "")
        return self.orig[0]("m", {"alpha": "d"}, "write a poem", 5)

    def test_empty_reply_is_a_failure_not_a_pass(self):
        got = self.run_claude("   \n")
        self.assertTrue(got.startswith("ERROR"))
        for case in ({"mode": "not", "not": "alpha"}, {"mode": "exact", "expect": "alpha"},
                     {"mode": "alt", "alts": ["alpha"]}):
            self.assertFalse(te.judge(case, got))

    def test_unparsed_reply_fails_a_does_not_fire_case(self):
        got = self.run_claude("!!! ???")
        self.assertTrue(got.startswith("UNPARSED"))
        self.assertFalse(te.judge({"mode": "not", "not": "alpha"}, got))

    def test_unparsed_run_fails_the_exit_code(self):
        te.ask = lambda *a, **k: "UNPARSED:garbage"
        self.assertEqual(self.main()[0], 1)

    def test_only_a_whole_reply_names_a_skill(self):
        # the prompt asks for one name only: a sentence that mentions a skill is not that skill
        cat = {"alpha": "d", "beta": "d"}
        te.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 0, "Do not use alpha. Use beta.", "")
        got = self.orig[0]("m", cat, "x", 5)
        self.assertTrue(got.startswith("UNPARSED"), got)
        for reply, want in (("beta", "beta"), ("  `beta`.\n", "beta"), ("None", "none"), ("**alpha**", "alpha")):
            te.subprocess.run = lambda *a, r=reply, **k: subprocess.CompletedProcess(a, 0, r, "")
            self.assertEqual(self.orig[0]("m", cat, "x", 5), want, reply)

    def test_none_is_still_a_pass_for_does_not_fire(self):
        self.assertTrue(te.judge({"mode": "not", "not": "alpha"}, "none"))


class Coverage(Base):
    def test_missing_n_rows_are_reported_and_fail(self):
        self.skill("beta", CASES_NO_N)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = te.main(["--root", self.d, "--skills", "alpha,beta"])
        self.assertEqual(rc, 1)
        self.assertIn("beta", err.getvalue())
        self.assertIn("beta", out.getvalue())

    def test_missing_rows_fail_the_dry_run_too(self):
        self.skill("beta", CASES_NO_N)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(te.main(["--root", self.d, "--skills", "alpha,beta", "--dry-run"]), 1)

    def test_default_threshold_is_the_contract_target(self):
        te.ask = lambda *a, **k: "alpha"  # the N1 case fails: 1 of 2
        self.assertEqual(self.main()[0], 1)
        self.assertIn("98", open(os.path.join(HERE, "..", "CONTRACT.md"), encoding="utf-8").read())
        self.assertAlmostEqual(self._default_min(), 0.98)

    def _default_min(self):
        import argparse
        seen = {}
        orig = argparse.ArgumentParser.parse_args

        def spy(self_, argv=None):
            ns = orig(self_, argv)
            seen["min"] = ns.min
            return ns
        argparse.ArgumentParser.parse_args = spy
        try:
            self.main()
        finally:
            argparse.ArgumentParser.parse_args = orig
        return seen["min"]


class Fingerprint(Base):
    def test_fingerprint_changes_with_a_case_and_prints_without_a_call(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(te.main(["--root", self.d, "--fingerprint"]), 0)
        first = out.getvalue().strip()
        self.assertEqual(len(first), 12)
        self.assertEqual(self.calls, [])
        self.skill("alpha", CASES_OK.replace("write a poem", "write a song"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            te.main(["--root", self.d, "--fingerprint"])
        self.assertNotEqual(first, out.getvalue().strip())


class TreeChangedDuringRun(Base):
    def test_description_edited_during_the_run_publishes_nothing(self):
        path = os.path.join(self.d, "core", "workflow", "alpha", "SKILL.md")

        def judge(model, cat, request, timeout):
            with open(path, "w") as f:
                f.write("---\nname: alpha\ndescription: Another version.\n---\nbody\n")
            return "alpha" if "bug" in request else "none"
        te.ask = judge
        rc, out, err = self.main("--jobs", "1")
        self.assertNotEqual(rc, 0)
        self.assertIn("changed during the run", err)
        self.assertNotIn("fingerprint", out)


class SameBytesForPromptCasesAndHash(Base):
    def test_a_change_after_the_hash_never_reaches_the_judge(self):
        # the tree moves A -> B after the fingerprint is read and back to A before the end: the judge must
        # see the bytes the fingerprint covers (A), or the run must publish nothing
        path = os.path.join(self.d, "core", "workflow", "alpha", "SKILL.md")
        original = open(path).read()
        real_fp, seen = te.fingerprint, []

        def fp(root, layer):
            value = real_fp(root, layer)
            if not seen:
                with open(path, "w") as f:
                    f.write("---\nname: alpha\ndescription: Version B.\n---\nbody\n")
            seen.append(value)
            return value

        def judge(model, cat, request, timeout):
            self.calls.append(cat.get("alpha"))
            with open(path, "w") as f:
                f.write(original)
            return "alpha" if "bug" in request else "none"
        te.fingerprint, te.ask = fp, judge
        try:
            rc, out, err = self.main("--jobs", "1")
        finally:
            te.fingerprint = real_fp
        published = "fingerprint" in out
        self.assertTrue(not published or all(c != "Version B." for c in self.calls), (rc, self.calls, out, err))


class SameFileSetForPromptCasesAndHash(Base):
    def test_a_skill_added_after_the_hash_never_reaches_the_judge(self):
        # a skill created after the fingerprint and removed before the end: the judge must see the set
        # of files the fingerprint covers (a published run would carry a hash of another prompt)
        gamma = os.path.join(self.d, "core", "workflow", "gamma", "SKILL.md")
        real_fp, seen = te.fingerprint, []

        def fp(root, layer):
            value = real_fp(root, layer)
            if not seen:
                os.makedirs(os.path.dirname(gamma), exist_ok=True)
                with open(gamma, "w") as f:
                    f.write("---\nname: gamma\ndescription: Added mid run.\n---\nbody\n")
            seen.append(value)
            return value

        def judge(model, cat, request, timeout):
            self.calls.append(sorted(cat))
            if os.path.exists(gamma):
                os.remove(gamma)
            return "alpha" if "bug" in request else "none"
        te.fingerprint, te.ask = fp, judge
        try:
            rc, out, err = self.main("--jobs", "1")
        finally:
            te.fingerprint = real_fp
        # the catalog the judge saw is the file set the start fingerprint read
        self.assertTrue(self.calls and all("gamma" not in c for c in self.calls), (rc, self.calls, out, err))


class MissingClaude(Base):
    def test_no_claude_cli_exits_2_with_a_message(self):
        te.shutil.which = lambda n: None
        rc, _, err = self.main("--judge", "claude")
        self.assertEqual(rc, 2)
        self.assertIn("claude", err)
        self.assertNotIn("Traceback", err)

    def test_start_failure_is_an_error_not_a_traceback(self):
        def boom(*a, **k):
            raise FileNotFoundError(2, "No such file or directory")
        te.subprocess.run = boom
        got = self.orig[0]("m", {"alpha": "d"}, "x", 5)
        self.assertTrue(got.startswith("ERROR"))


if __name__ == "__main__":
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        sys.exit(0)
    if sys.argv[1:]:
        print("usage: test-trigger-eval.py   (no arguments; see --help)", file=sys.stderr)
        sys.exit(2)
    sys.argv = sys.argv[:1]
    res = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if res.wasSuccessful() else 1)
