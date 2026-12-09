"""Tests of scripts/test_plan.py and scripts/flaky_report.py (fixtures built in a temporary folder).

Run: python3 -I core/quality/test-strategy/tests/test_test_strategy.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAN = os.path.join(HERE, "scripts", "test_plan.py")
FLAKY = os.path.join(HERE, "scripts", "flaky_report.py")
TMP = tempfile.mkdtemp(prefix="test-strategy-")


def write(name, text):
    p = os.path.join(TMP, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


def run(script, *args, stdin=None):
    r = subprocess.run([sys.executable, "-I", script, *args], capture_output=True, text=True, input=stdin, cwd=TMP)
    return r.returncode, r.stdout, r.stderr


def junit(name, results):
    """results: {test_id: 'pass'|'fail'|'error'|'skip'}"""
    cases = []
    for tid, st in results.items():
        cls, _, n = tid.partition("::")
        body = {"pass": "", "fail": "<failure message='boom'/>", "error": "<error message='x'/>",
                "skip": "<skipped/>"}[st]
        cases.append(f'<testcase classname="{cls}" name="{n}">{body}</testcase>')
    return write(name, '<?xml version="1.0"?><testsuites><testsuite name="s">' + "".join(cases) + "</testsuite></testsuites>")


class TestPlan(unittest.TestCase):
    def plan(self, files, *extra):
        p = write("changed.txt", "\n".join(files) + "\n")
        code, out, err = run(PLAN, "--files", p, "--json", *extra)
        return code, (json.loads(out) if code in (0, 1) else None), err

    def test_spec_file_is_tests_not_route(self):
        code, data, _ = self.plan(["src/orders/orders.controller.spec.ts"])
        self.assertEqual(code, 0)
        self.assertEqual([b["area"] for b in data["plan"]], ["tests"])

    def test_dot_folder_kept(self):
        code, data, _ = self.plan(["./.github/workflows/ci.yml"])
        self.assertEqual([b["area"] for b in data["plan"]], ["ci"])

    def test_migration_requires_previous_version_data_and_rollback(self):
        code, data, _ = self.plan(["db/migrations/0042_add_status.sql"])
        types = [t["type"] for t in data["plan"][0]["tests"]]
        self.assertIn("migration on data of the previous version", types)
        self.assertIn("rollback rehearsal on a copy", types)

    def test_design_tokens_are_ui_not_auth(self):
        code, data, _ = self.plan(["src/styles/tokens.css"])
        self.assertEqual([b["area"] for b in data["plan"]], ["ui"])

    def test_r3_adds_mutation_and_charter(self):
        code, data, _ = self.plan(["src/domain/price.py"], "--risk", "R3")
        extra = [t["type"] for t in data["risk_extra"]]
        self.assertIn("mutation on changed files", extra)
        self.assertIn("exploratory charter on the main risk", extra)

    def test_strict_fails_on_unclassified_source(self):
        p = write("u.txt", "weird/thing.py\nnotes.unknownext\n")
        code, out, err = run(PLAN, "--files", p, "--strict")
        self.assertEqual(code, 1)
        self.assertIn("weird/thing.py", out)

    def test_non_strict_lists_unclassified_and_exits_0(self):
        p = write("u2.txt", "weird/thing.py\n")
        code, out, _ = run(PLAN, "--files", p)
        self.assertEqual(code, 0)
        self.assertIn("unclassified", out)

    def test_profile_rules_replace_a_default_area(self):
        rules = write("rules.json", json.dumps({"areas": [
            {"name": "hot-path", "globs": ["src/checkout/*"],
             "tests": [["load test against the SLO", "observability", "p95 under budget"]]}]}))
        code, data, _ = self.plan(["src/checkout/pay.py"], "--rules", rules)
        self.assertEqual(data["plan"][0]["area"], "hot-path")

    def test_stdin(self):
        code, out, _ = run(PLAN, "--files", "-", stdin="README.md\n")
        self.assertEqual(code, 0)
        self.assertIn("docs", out)

    def test_usage_errors(self):
        self.assertEqual(run(PLAN, "--files", "/nonexistent/x")[0], 2)
        self.assertEqual(run(PLAN, "--files", write("e.txt", "\n"))[0], 2)
        self.assertEqual(run(PLAN, "--files", write("f.txt", "a.py\n"), "--risk", "high")[0], 2)
        bad = write("bad.json", json.dumps({"areas": [{"name": "x"}]}))
        code, _, err = run(PLAN, "--files", write("g.txt", "a.py\n"), "--rules", bad)
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)


class Flaky(unittest.TestCase):
    def test_flaky_and_always_failing_are_separated(self):
        r = [junit(f"run{i}.xml", {"a::stable": "pass", "a::flaky": "fail" if i == 1 else "pass",
                                   "a::broken": "error", "a::skipped": "skip"}) for i in range(4)]
        code, out, _ = run(FLAKY, "analyze", *r, "--json")
        self.assertEqual(code, 1)
        found = {x["test"]: x for x in json.loads(out)["findings"]}
        self.assertEqual(found["a::flaky"]["kind"], "flaky")
        self.assertEqual(found["a::flaky"]["failed"], 1)
        self.assertEqual(found["a::broken"]["kind"], "always-failing")
        self.assertNotIn("a::stable", found)
        self.assertNotIn("a::skipped", found)

    def test_all_stable_exits_0(self):
        r = [junit(f"ok{i}.xml", {"a::x": "pass"}) for i in range(3)]
        self.assertEqual(run(FLAKY, "analyze", *r)[0], 0)

    def test_propose_writes_entries_with_expiry(self):
        r = [junit(f"p{i}.xml", {"a::f": "fail" if i else "pass"}) for i in range(3)]
        code, out, _ = run(FLAKY, "analyze", *r, "--propose", "--owner", "team-a", "--tracker", "TRK-1",
                           "--today", "2026-12-01", "--days", "14")
        e = json.loads(out)["entries"][0]
        self.assertEqual((e["test"], e["expires"]), ("a::f", "2026-12-15"))

    def test_too_few_runs_is_usage_error(self):
        r = junit("one.xml", {"a::x": "pass"})
        code, _, err = run(FLAKY, "analyze", r)
        self.assertEqual(code, 2)
        self.assertIn("min-runs", err)

    def test_doctype_refused(self):
        p = write("evil.xml", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><testsuite/>')
        code, _, err = run(FLAKY, "analyze", p, p, p)
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)

    def quarantine(self, entries):
        return write("q.json", json.dumps({"entries": entries}))

    def good(self, **kw):
        e = {"test": "a::f", "owner": "team-a", "tracker": "TRK-1", "cause": "shared clock",
             "added": "2026-12-01", "expires": "2026-12-10"}
        e.update(kw)
        return e

    def test_check_ok(self):
        self.assertEqual(run(FLAKY, "check", self.quarantine([self.good()]), "--today", "2026-12-05")[0], 0)

    def test_check_expired_missing_too_long_duplicate(self):
        q = self.quarantine([self.good(), self.good(), self.good(test="b::g", owner=""),
                             self.good(test="c::h", expires="2027-02-01")])
        code, out, _ = run(FLAKY, "check", q, "--today", "2026-12-11", "--json")
        self.assertEqual(code, 1)
        kinds = sorted({f["kind"] for f in json.loads(out)["findings"]})
        self.assertEqual(kinds, ["duplicate", "expired", "invalid", "too-long"])

    def test_release_candidates(self):
        r = [junit(f"rc{i}.xml", {"a::f": "pass"}) for i in range(3)]
        code, out, _ = run(FLAKY, "check", self.quarantine([self.good()]), "--today", "2026-12-02", "--reports", *r)
        self.assertEqual(code, 0)
        self.assertIn("release-candidate a::f", out)

    def test_usage_errors(self):
        self.assertEqual(run(FLAKY)[0], 2)
        self.assertEqual(run(FLAKY, "check", "/nonexistent/q.json", "--today", "2026-12-01")[0], 2)
        self.assertEqual(run(FLAKY, "check", self.quarantine([]), "--today", "yesterday")[0], 2)
        code, _, err = run(FLAKY, "check", write("nj.json", "not json"), "--today", "2026-12-01")
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)


if __name__ == "__main__":
    unittest.main(verbosity=1)
