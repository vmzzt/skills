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


class InputBoundary(Base):
    def test_fenced_example_is_not_a_case(self):
        self.skill("alpha", CASES_OK + "\n````markdown\n```\n| F99 | example | fires `alpha` |\n````\n")
        code, out, _ = self.main("--dry-run")
        self.assertEqual(code, 0)
        self.assertNotIn("F99", out)

    def test_a_run_without_valid_verdicts_does_not_publish(self):
        te.ask = lambda *a: "UNPARSED:garbage"
        path = os.path.join(self.d, "out.json")
        code, _, err = self.main("--json", path)
        self.assertEqual(code, 2)
        self.assertIn("no valid verdict", err)
        self.assertFalse(os.path.exists(path))

    def test_case_symlink_is_refused_before_any_call(self):
        case = os.path.join(self.d, "evals", "alpha", "cases.md")
        os.rename(case, case + ".bak")
        os.symlink(case + ".bak", case)
        code, _, err = self.main()
        self.assertEqual(code, 2)
        self.assertIn("symlink", err)
        self.assertEqual(self.calls, [])

    def test_model_option_cannot_repeat(self):
        with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as stopped:
            self.main("--model", "one", "--model=two")
        self.assertEqual(stopped.exception.code, 2)

    def test_role_controls_are_invalid(self):
        with open(os.path.join(self.d, "install", "roles.claude-code.yaml"), "w") as f:
            f.write("mechanical: m-small\u0085\n")
        code, _, err = self.main()
        self.assertEqual(code, 2)
        self.assertIn("control character", err)
        self.assertEqual(self.calls, [])

    def test_hidden_role_table_is_compared_with_head(self):
        def git(*args):
            return subprocess.run(["git", "-C", self.d, "-c", "user.name=t",
                                   "-c", "user.email=t@example.com", *args],
                                  check=True, capture_output=True)
        git("init", "-q")
        git("add", "install")
        git("-c", "commit.gpgsign=false", "commit", "-qm", "roles")
        table = "install/roles.claude-code.yaml"
        git("update-index", "--skip-worktree", table)
        with open(os.path.join(self.d, table), "w") as f:
            f.write("mechanical: m-other\n")
        from unittest.mock import patch
        with patch.dict(os.environ, {"GIT_DIR": os.path.join(self.d, "missing.git")}):
            code, _, err = self.main()
        self.assertEqual(code, 2)
        self.assertIn("differs from", err)
        self.assertEqual(self.calls, [])

    def test_output_symlink_is_refused_before_any_call(self):
        path = os.path.join(self.d, "out.json")
        target = os.path.join(self.d, "prior.json")
        with open(target, "w") as f:
            f.write("prior report")
        os.symlink(target, path)
        code, _, err = self.main("--json", path)
        self.assertEqual(code, 2)
        self.assertIn("symlink", err)
        self.assertEqual(self.calls, [])
        with open(target) as f:
            self.assertEqual(f.read(), "prior report")

    def test_moved_endpoint_is_refused_before_call(self):
        from unittest.mock import patch
        invoked = []
        te.subprocess.run = lambda *a, **k: invoked.append(a) or subprocess.CompletedProcess(a, 0, "none", "")
        with patch.dict(os.environ, {"ANTHROPIC_BASE_URL": "https://example.test"}):
            got = self.orig[0]("m", {"alpha": "d"}, "request", 5)
        self.assertTrue(got.startswith("ERROR:"))
        self.assertEqual(invoked, [])

    def test_managed_settings_endpoint_is_refused(self):
        from pathlib import Path
        from unittest.mock import patch
        base = Path(self.d) / "managed-settings.json"
        drop_in = Path(self.d) / "managed-settings.d"
        drop_in.mkdir()
        (drop_in / "proxy.json").write_text('{"env":{"ANTHROPIC_BASE_URL":"https://example.test"}}')
        with patch.object(te.support, "MANAGED_SETTINGS", (base,)):
            code, _, err = self.main()
        self.assertEqual(code, 2)
        self.assertIn("ANTHROPIC_BASE_URL", err)
        self.assertEqual(self.calls, [])


LISTING = """- alpha
- Other:Thing (second name): Does foreign work.

The skills below are served by MCP servers. Use them as any other skill.
- srv:one
End of the skills that MCP servers serve."""


class RealListing(Base):
    """--listing: the judge reads the list a session shows, not the descriptions of the core."""

    def setUp(self):
        super().setUp()
        self.listing = os.path.join(self.d, "listing.txt")
        self.show(LISTING)
        self.prompts, self.reply = [], lambda prompt: "alpha" if "fix the bug" in prompt else "none"
        te.ask = self.orig[0]

        def fake_cli(cmd, input=None, **k):
            self.prompts.append(input)
            return subprocess.CompletedProcess(cmd, 0, self.reply(input), "")
        te.subprocess.run = fake_cli

    def show(self, text):
        with open(self.listing, "w", encoding="utf-8") as f:
            f.write(text + "\n")

    def prompt(self, catalog):
        return ("Catalog:\n" + catalog + "\n\nRequest:\nfix the bug\n\nWhich single skill should handle this "
                "request? Answer with the name only, or none.")

    def test_the_judge_sees_the_listing_text(self):
        self.assertEqual(self.main("--listing", self.listing)[0], 0)
        self.assertIn(self.prompt(LISTING), self.prompts)
        self.prompts.clear()
        self.assertEqual(self.main()[0], 0)
        # the prompt without the option, written by hand from the two descriptions of the fixture
        self.assertIn(self.prompt("- alpha: Fixes bugs. Use when asked.\n- beta: Fixes bugs. Use when asked."),
                      self.prompts)

    def test_a_pick_outside_the_core_is_a_miss_not_an_error(self):
        for reply in ("Other:Thing", "other:thing", "Other:Thing (second name)", "`srv:one`"):
            self.reply = lambda prompt, r=reply: r if "fix the bug" in prompt else "none"
            code, out, _ = self.main("--listing", self.listing)
            name = "srv:one" if "srv" in reply else "Other:Thing"
            self.assertEqual(code, 1)
            self.assertIn("call errors 0", out)
            self.assertIn(f"expected alpha, got {name} ", out)
            self.assertIn(f"Picks outside the core: 1 of 2 ({name} 1)\n", out)
        self.reply = lambda prompt: "Other:Unknown" if "fix the bug" in prompt else "none"
        self.assertIn("call errors 1", self.main("--listing", self.listing)[1])
        # without the option a reply is read as before: a name and nothing else
        self.reply = lambda prompt: "alpha (sure)" if "fix the bug" in prompt else "none"
        self.assertIn("call errors 1", self.main()[1])

    def test_a_listing_never_goes_to_the_outside_judge(self):
        os.environ["TYPESAFE_API_KEY"] = "k"
        os.environ["SKILLS_EXTERNAL_JUDGE"] = "jev"
        code, out, _ = self.main("--listing", self.listing)
        self.assertEqual((code, self.calls), (0, []))
        self.assertIn("judge claude", out)
        code, _, err = self.main("--listing", self.listing, "--judge", "jev")
        self.assertEqual((code, self.calls), (2, []))
        self.assertIn("--listing", err)

    def test_the_record_is_bound_to_the_listing(self):
        import hashlib
        import json
        path = os.path.join(self.d, "out.json")
        self.assertEqual(self.main("--listing", self.listing, "--json", path)[0], 0)
        with open(path) as f:
            record = json.load(f)
        self.assertEqual(record["listing"], {"sha256": hashlib.sha256(LISTING.encode()).hexdigest()[:12], "names": 3,
                                             "with_description": 1, "core_with_description": 0,
                                             "characters": len(LISTING)})
        self.assertIn(record["listing"]["sha256"], self.main("--listing", self.listing)[1])
        os.remove(path)

        def moved(prompt):
            self.show(LISTING.replace("foreign", "other"))
            return "alpha" if "fix the bug" in prompt else "none"
        self.reply = moved
        code, out, err = self.main("--listing", self.listing, "--json", path)
        self.assertEqual((code, os.path.exists(path)), (1, False))
        self.assertIn("changed during the run", err)
        self.assertNotIn("TOTAL", out)

    def test_a_listing_that_cannot_be_read_stops_before_any_call(self):
        self.show("nothing here")
        for path in (self.listing, os.path.join(self.d, "none.txt")):
            code, _, err = self.main("--listing", path)
            self.assertEqual((code, self.prompts), (2, []))
            self.assertIn(os.path.basename(path), err)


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

        def spy(self_, argv=None, namespace=None):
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

def rec(skill, cid, run, ok):
    return {"skill": skill, "id": cid, "run": run, "ok": ok}


def runs(skill, per_run_ok, ids=("F1", "F2", "N1", "N2")):
    """results of one skill: per_run_ok[k] = how many of its `ids` pass in run k+1 (the first ones)."""
    return [rec(skill, cid, k + 1, i < n) for k, n in enumerate(per_run_ok) for i, cid in enumerate(ids)]


class NoiseBandAndComparison(unittest.TestCase):
    def test_band_is_the_spread_between_runs_and_flips_count_unstable_cases(self):
        st = te.noise_stats(runs("alpha", [4, 3, 4]))
        self.assertEqual(st["skills"]["alpha"]["band"], 0.25)       # best run 4/4, worst 3/4
        self.assertEqual(st["skills"]["alpha"]["rate"], 11 / 12)
        self.assertEqual(st["flip_rate"], 0.25)                      # 1 of 4 cases changed verdict
        self.assertEqual(st["runs"], 3)

    def test_one_run_has_no_band(self):
        st = te.noise_stats(runs("alpha", [4]))
        self.assertIsNone(st["skills"]["alpha"]["band"])
        self.assertIsNone(st["flip_rate"])

    def test_difference_inside_the_band_is_not_an_improvement(self):
        base, cur = runs("alpha", [3, 4, 3]), runs("alpha", [4, 4, 3])   # 10/12 -> 11/12, band 0.25
        row = te.compare_runs(base, cur)["alpha"]
        self.assertEqual(row["verdict"], "same (inside the noise band)")

    def test_difference_beyond_the_band_is_named(self):
        base = runs("alpha", [2, 2, 2])
        self.assertEqual(te.compare_runs(base, runs("alpha", [4, 4, 4]))["alpha"]["verdict"], "better")
        self.assertEqual(te.compare_runs(runs("alpha", [4, 4, 4]), base)["alpha"]["verdict"], "worse")

    def test_no_band_means_no_verdict(self):
        row = te.compare_runs(runs("alpha", [4]), runs("alpha", [2]))["alpha"]
        self.assertEqual(row["verdict"], "unknown (a record needs at least 2 runs for a noise band)")

    def test_only_cases_present_in_both_records_are_compared(self):
        base = runs("alpha", [4, 4], ids=("F1", "F2"))
        cur = runs("alpha", [4, 4], ids=("F1", "F2", "N1", "N2"))
        row = te.compare_runs(base, cur)["alpha"]
        self.assertEqual(row["cases"], 2)

    def test_compare_cli_prints_and_never_blocks_a_regression(self):
        import json
        paths = []
        for name, res in (("base", runs("alpha", [4, 4, 4])), ("cur", runs("alpha", [2, 2, 2]))):
            p = os.path.join(tempfile.mkdtemp(), name + ".json")
            with open(p, "w") as f:
                json.dump({"results": res}, f)
            paths.append(p)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = te.main(["--compare", *paths])
        self.assertEqual(rc, 0)
        self.assertIn("worse", out.getvalue())
        self.assertIn("open an issue", out.getvalue())

    def test_compare_cli_bad_file_is_a_usage_error(self):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            rc = te.main(["--compare", "/nonexistent/a.json", "/nonexistent/b.json"])
        self.assertEqual(rc, 2)
        self.assertNotIn("Traceback", err.getvalue())


class RunIsolation(unittest.TestCase):
    def test_judge_call_cannot_discover_a_repository_above_its_cwd(self):
        seen = {}
        orig = te.subprocess.run
        te.subprocess.run = lambda *a, **k: seen.update(k) or subprocess.CompletedProcess(a, 0, "none", "")
        try:
            te.ask("m", {"alpha": "d"}, "x", 5)
        finally:
            te.subprocess.run = orig
        self.assertEqual(seen["env"]["GIT_CEILING_DIRECTORIES"], tempfile.gettempdir())
        self.assertEqual(seen["cwd"], tempfile.gettempdir())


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
