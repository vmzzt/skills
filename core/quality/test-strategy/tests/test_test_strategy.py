"""Tests of scripts/test_plan.py and scripts/flaky_report.py (fixtures built in a temporary folder).

Run: python3 -I core/quality/test-strategy/tests/test_test_strategy.py
"""
import json
import os
import re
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


def runs(reports, ids=None, commits=None, commit="abc1234"):
    """runs.json of analyze: one entry per rerun with the id the executor gave it and the commit it ran."""
    ids = ids or [f"ci-{i}" for i in range(len(reports))]
    commits = commits or [commit] * len(reports)
    entries = [{"id": i, "commit": c, "report": r} for i, c, r in zip(ids, commits, reports)]
    return write(f"runs-{len(os.listdir(TMP))}.json", json.dumps({"commit": commit, "runs": entries}))


def junit(name, results):
    """results: {test_id: 'pass'|'fail'|'error'|'skip'}; the file name stamps the suite, one report per rerun."""
    cases = []
    for tid, st in results.items():
        cls, _, n = tid.partition("::")
        body = {"pass": "", "fail": "<failure message='boom'/>", "error": "<error message='x'/>",
                "skip": "<skipped/>"}[st]
        cases.append(f'<testcase classname="{cls}" name="{n}">{body}</testcase>')
    return write(name, '<?xml version="1.0"?><testsuites><testsuite name="s" timestamp="' + name + '">' + "".join(cases) + "</testsuite></testsuites>")


class TestPlan(unittest.TestCase):
    def plan(self, files, *extra):
        p = write("changed.txt", "\n".join(files) + "\n")
        if "--base-rules" not in extra:
            extra = extra + ("--base-rules", "none")  # the target branch has no rules file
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

    def areas(self, path):
        return [b["area"] for b in self.plan([path])[1]["plan"]]

    def test_dependency_manifest_is_never_docs(self):
        # SKILL step 3: a dependency change needs the dependency gate, not "commands in the docs run"
        for path in ("requirements.txt", "requirements-dev.txt", "requirements/base.txt", "dev-requirements.txt",
                     "requirements_test.txt",
                     "CMakeLists.txt"):
            with self.subTest(path=path):
                self.assertEqual(self.areas(path), ["dependency"])

    def test_spec_of_an_api_is_contract_wherever_it_lives(self):
        for path in ("openapi/spec/orders.yaml", "spec/openapi.yaml", "openapi_spec.yaml", "docs/openapi_spec.json", "docs/openapi.yaml", "docs/api/swagger.json",
                     "config/initializers/swagger.rb"):
            with self.subTest(path=path):
                self.assertEqual(self.areas(path), ["contract"])

    def test_name_that_only_ends_in_test_is_production_code(self):
        for path in ("src/latest/price.py", "src/contest/rank.ts", "src/latest_prices.py"):
            with self.subTest(path=path):
                self.assertEqual(self.areas(path), ["domain-logic"])

    def test_test_folders_and_files_of_each_stack_are_tests(self):
        for path in ("tests/test_a.py", "src/test/java/OrderTest.java", "src/Orders.Tests/ChargeTests.cs",
                     "integration-tests/pay.ts", "e2e_tests/pay.py", "app/src/androidTest/PayTest.kt",
                     "src/__tests__/a.ts", "pkg/b_test.go", "pkg/b_test.ts", "spec/models/user_spec.rb", "spec/factories/user.rb",
                     "src/a.spec.ts", "tests/fixtures/openapi.json",
                     "MyAppTests/LoginFlow.swift", "MyAppUITests/LoginFlow.swift", "src/integrationTest/java/OrderIT.java",
                     "shared/src/commonTest/kotlin/PayCase.kt", "OrdersTests/Charge.cs", "spec/FooSpec.php"):
            with self.subTest(path=path):
                self.assertEqual(self.areas(path), ["tests"])

    def test_prose_is_docs(self):
        for path in ("README.md", "docs/setup.rst", "notes.txt", "docs/swagger-guide.md", "docs/requirements.md"):
            with self.subTest(path=path):
                self.assertEqual(self.areas(path), ["docs"])

    def test_strict_fails_on_an_unclassified_shell_script(self):
        code, _, err = run(PLAN, "--base-rules", "none", "--files", write("sh.txt", "ops/deploy.sh\n"), "--strict")
        self.assertEqual(code, 1, err)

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
        code, out, err = run(PLAN, "--base-rules", "none", "--files", p, "--strict")
        self.assertEqual(code, 1)
        self.assertIn("weird/thing.py", out)

    def test_non_strict_lists_unclassified_and_exits_0(self):
        p = write("u2.txt", "weird/thing.py\n")
        code, out, _ = run(PLAN, "--base-rules", "none", "--files", p)
        self.assertEqual(code, 0)
        self.assertIn("unclassified", out)

    def test_profile_rules_replace_a_default_area(self):
        rules = write("rules.json", json.dumps({"areas": [
            {"name": "hot-path", "globs": ["src/checkout/*"],
             "tests": [["load test against the SLO", "observability", "p95 under budget"]]}]}))
        code, data, _ = self.plan(["src/checkout/pay.py"], "--rules", rules)
        self.assertEqual(data["plan"][0]["area"], "hot-path")

    def test_profile_rule_never_drops_the_default_tests_of_a_file(self):
        # profile rules extend the defaults; a migration keeps its migration tests (SKILL step 3)
        rules = write("rules-b06.json", json.dumps({"areas": [
            {"name": "docs-local", "globs": ["*"], "tests": [["review", "review", "read"]]}]}))
        code, data, _ = self.plan(["migrations/001.sql"], "--rules", rules, "--strict")
        types = [t["type"] for b in data["plan"] for t in b["tests"]]
        self.assertIn("migration on data of the previous version", types)
        self.assertIn("rollback rehearsal on a copy", types)

    def test_profile_area_with_a_default_name_keeps_the_default_tests(self):
        rules = write("rules-b06b.json", json.dumps({"areas": [
            {"name": "migration", "globs": ["*migrations/*"], "tests": [["lock time on a copy", "data-evolution", "under 1 s"]]}]}))
        code, data, _ = self.plan(["migrations/001.sql"], "--rules", rules)
        types = [t["type"] for b in data["plan"] for t in b["tests"]]
        self.assertIn("rollback rehearsal on a copy", types)
        self.assertIn("lock time on a copy", types)

    def test_rules_of_the_target_branch_still_apply_when_the_change_edits_them(self):
        # SKILL step 3: rules come from the target branch; the change cannot drop a test of its area
        base = write("rules-base.json", json.dumps({"areas": [
            {"name": "ledger", "globs": ["db/ledger/*"], "tests": [["replay of the ledger", "data-evolution", "same totals"]]}]}))
        local = write("rules-local.json", json.dumps({"areas": [
            {"name": "ledger", "globs": ["db/other/*"], "tests": [["review", "review", "read"]]}]}))
        code, data, _ = self.plan(["db/ledger/001.sql"], "--rules", local, "--base-rules", base)
        types = [t["type"] for b in data["plan"] for t in b["tests"]]
        self.assertIn("replay of the ledger", types)


    def test_without_the_target_rules_the_plan_is_refused(self):
        # the branch deleted its rules file: omitting both --rules and --base-rules must not drop the
        # areas the target branch defines (SKILL Step 3: the target rules keep their areas)
        code, _, err = run(PLAN, "--files", write("nobase.txt", "migrations/odd.ext\n"))
        self.assertEqual(code, 2, err)
        self.assertIn("--base-rules", err)
    def test_local_rules_need_the_target_rules(self):
        local = write("rules-local2.json", json.dumps({"areas": [
            {"name": "x", "globs": ["*"], "tests": [["review", "review", "read"]]}]}))
        code, _, err = run(PLAN, "--files", write("i.txt", "a.py\n"), "--rules", local)
        self.assertEqual(code, 2)
        self.assertIn("--base-rules", err)

    def test_profile_area_without_tests_is_refused(self):
        rules = write("rules-b06c.json", json.dumps({"areas": [{"name": "x", "globs": ["*"], "tests": []}]}))
        code, _, err = run(PLAN, "--files", write("h.txt", "a.py\n"), "--rules", rules, "--base-rules", "none")
        self.assertEqual(code, 2)
        self.assertIn("tests", err)

    def test_repeated_risk_flag_is_refused(self):
        # a repeated flag never lowers the risk
        code, _, err = run(PLAN, "--base-rules", "none", "--files", write("r.txt", "migrations/001.sql\n"), "--risk", "R3", "--risk", "R0")
        self.assertEqual(code, 2)
        self.assertIn("--risk", err)

    def test_stdin(self):
        code, out, _ = run(PLAN, "--base-rules", "none", "--files", "-", stdin="README.md\n")
        self.assertEqual(code, 0)
        self.assertIn("docs", out)

    def test_usage_errors(self):
        self.assertEqual(run(PLAN, "--base-rules", "none", "--files", "/nonexistent/x")[0], 2)
        self.assertEqual(run(PLAN, "--base-rules", "none", "--files", write("e.txt", "\n"))[0], 2)
        self.assertEqual(run(PLAN, "--base-rules", "none", "--files", write("f.txt", "a.py\n"), "--risk", "high")[0], 2)
        bad = write("bad.json", json.dumps({"areas": [{"name": "x"}]}))
        code, _, err = run(PLAN, "--files", write("g.txt", "a.py\n"), "--rules", bad, "--base-rules", "none")
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)


class Flaky(unittest.TestCase):
    def test_flaky_and_always_failing_are_separated(self):
        r = [junit(f"run{i}.xml", {"a::stable": "pass", "a::flaky": "fail" if i == 1 else "pass",
                                   "a::broken": "error", "a::skipped": "skip"}) for i in range(5)]
        code, out, _ = run(FLAKY, "analyze", "--runs", runs(r), "--json")
        self.assertEqual(code, 1)
        found = {x["test"]: x for x in json.loads(out)["findings"]}
        self.assertEqual(found["a::flaky"]["kind"], "flaky")
        self.assertEqual(found["a::flaky"]["failed"], 1)
        self.assertEqual(found["a::broken"]["kind"], "always-failing")
        self.assertNotIn("a::stable", found)
        self.assertEqual(found["a::skipped"]["kind"], "inconclusive")  # never ran: no evidence (CONTRACT 8a)

    def test_skipped_in_every_run_is_not_clean(self):
        # five reports where the only test was skipped are no analysis
        r = [junit(f"sk{i}.xml", {"a::x": "skip"}) for i in range(5)]
        code, out, err = run(FLAKY, "analyze", "--runs", runs(r))
        self.assertNotEqual(code, 0)
        self.assertIn("inconclusive", out + err)

    def test_same_run_twice_is_not_a_rerun(self):
        # one run listed twice (same id, or the same report file) is not an independent rerun
        green, red = junit("g0.xml", {"a::x": "pass"}), junit("r0.xml", {"a::x": "fail"})
        reps = [junit(f"g{i}.xml", {"a::x": "pass"}) for i in range(1, 4)] + [red]
        code, _, err = run(FLAKY, "analyze", "--runs", runs(reps + [green], ids=["a", "b", "c", "d", "a"]))
        self.assertEqual(code, 2)
        self.assertIn("run id", err)
        code, _, err = run(FLAKY, "analyze", "--runs", runs([green] * 4 + [red]))
        self.assertEqual(code, 2)
        self.assertIn("same report", err)

    def test_runs_of_another_commit_are_refused(self):
        reps = [junit(f"c{i}.xml", {"a::x": "pass" if i else "fail"}) for i in range(5)]
        code, _, err = run(FLAKY, "analyze", "--runs", runs(reps, commits=["abc1234"] * 4 + ["def5678"]))
        self.assertEqual(code, 2)
        self.assertIn("commit", err)

    def test_identical_reports_of_independent_runs_count(self):
        # a deterministic JUnit (no clock) is the same bytes in five real reruns: five runs, not one
        body = open(junit("same0.xml", {"a::x": "pass"}), encoding="utf-8").read()
        reps = [write(f"same-run{i}.xml", body) for i in range(5)]
        code, out, err = run(FLAKY, "analyze", "--runs", runs(reps))
        self.assertEqual(code, 0, out + err)

    def test_positional_reports_without_run_ids_are_refused(self):
        reps = [junit(f"pos{i}.xml", {"a::x": "pass"}) for i in range(5)]
        code, _, err = run(FLAKY, "analyze", *reps)
        self.assertEqual(code, 2)

    def test_default_minimum_is_five_reruns(self):
        r = [junit(f"m{i}.xml", {"a::x": "pass"}) for i in range(4)]
        code, _, err = run(FLAKY, "analyze", "--runs", runs(r))
        self.assertEqual(code, 2)
        self.assertIn("min-runs 5", err)

    def test_all_stable_exits_0(self):
        r = [junit(f"ok{i}.xml", {"a::x": "pass"}) for i in range(5)]
        self.assertEqual(run(FLAKY, "analyze", "--runs", runs(r))[0], 0)

    def test_propose_writes_entries_with_expiry(self):
        r = [junit(f"p{i}.xml", {"a::f": "fail" if i else "pass"}) for i in range(5)]
        code, out, _ = run(FLAKY, "analyze", "--runs", runs(r), "--propose", "--owner", "team-a", "--tracker", "TRK-1",
                           "--today", "2026-12-01", "--days", "14")
        e = json.loads(out)["entries"][0]
        self.assertEqual((e["test"], e["expires"]), ("a::f", "2026-12-15"))

    def test_too_few_runs_is_usage_error(self):
        r = junit("one.xml", {"a::x": "pass"})
        code, _, err = run(FLAKY, "analyze", "--runs", runs([r]))
        self.assertEqual(code, 2)
        self.assertIn("min-runs", err)

    def test_doctype_refused(self):
        p = write("evil.xml", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><testsuite/>')
        code, _, err = run(FLAKY, "analyze", "--runs", runs([write(f"evil{i}.xml", open(p).read()) for i in range(5)]))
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
        self.assertEqual(run(FLAKY, "check", self.quarantine([self.good()]), "--today", "2026-12-05", "--first")[0], 0)

    def test_check_expired_missing_too_long_duplicate(self):
        q = self.quarantine([self.good(), self.good(), self.good(test="b::g", owner=""),
                             self.good(test="c::h", expires="2027-02-01")])
        code, out, _ = run(FLAKY, "check", q, "--today", "2026-12-11", "--first", "--json")
        self.assertEqual(code, 1)
        kinds = sorted({f["kind"] for f in json.loads(out)["findings"]})
        self.assertEqual(kinds, ["duplicate", "expired", "invalid", "too-long"])

    def test_future_added_date_is_invalid(self):
        # an entry cannot start in the future to dodge the 14 day limit
        q = self.quarantine([self.good(added="2027-12-01", expires="2027-12-15")])
        code, out, _ = run(FLAKY, "check", q, "--today", "2026-12-15", "--first")
        self.assertEqual(code, 1)
        self.assertIn("future", out)

    def test_renewed_entry_against_the_previous_file_fails(self):
        # expired means fix or delete, never a new expiry (references/quarantine.md item 4)
        prev = write("q-prev.json", json.dumps({"entries": [self.good()]}))
        q = self.quarantine([self.good(added="2026-12-09", expires="2026-12-20")])
        code, out, _ = run(FLAKY, "check", q, "--today", "2026-12-11", "--previous", prev)
        self.assertEqual(code, 1)
        self.assertIn("renewed", out)
        code, out, _ = run(FLAKY, "check", self.quarantine([self.good()]), "--today", "2026-12-05", "--previous", prev)
        self.assertEqual(code, 0, out)

    def test_previous_file_that_cannot_be_read_as_entries_is_refused(self):
        # a renewal is judged against the target file; an entry of it that is not readable hides one
        g = self.good()
        for prev in ({"entries": [{"test": 7, "added": "2026-12-01", "expires": "2026-12-10"}]},
                     {"entries": [{"test": "a::f", "added": "2026-12-01"}]}, {"entries": ["a::f"]},
                     {"entries": [dict(g, added="2026-12-01x")]},
                     {"entries": [dict(g, added="2026-11-20", expires="2026-12-01"), g]}):
            with self.subTest(prev=prev):
                p = write("q-prev-bad.json", json.dumps(prev))
                q = self.quarantine([self.good(added="2026-12-09", expires="2026-12-20")])
                code, out, err = run(FLAKY, "check", q, "--today", "2026-12-11", "--previous", p)
                self.assertEqual(code, 2, out + err)

    def test_check_needs_the_previous_file_or_first(self):
        q = self.quarantine([self.good()])
        code, _, err = run(FLAKY, "check", q, "--today", "2026-12-05", "--no-previous-check")
        self.assertEqual(code, 2)
        code, _, err = run(FLAKY, "check", q, "--today", "2026-12-05")
        self.assertEqual(code, 2)
        self.assertIn("--previous", err)
        self.assertEqual(run(FLAKY, "check", q, "--today", "2026-12-05", "--first")[0], 0)

    def test_release_candidates(self):
        r = [junit(f"rc{i}.xml", {"a::f": "pass"}) for i in range(3)]
        code, out, _ = run(FLAKY, "check", self.quarantine([self.good()]), "--today", "2026-12-02", "--first", "--reports", *r)
        self.assertEqual(code, 0)
        self.assertIn("release-candidate a::f", out)

    def test_usage_errors(self):
        self.assertEqual(run(FLAKY)[0], 2)
        self.assertEqual(run(FLAKY, "check", "/nonexistent/q.json", "--today", "2026-12-01", "--first")[0], 2)
        self.assertEqual(run(FLAKY, "check", self.quarantine([]), "--today", "yesterday", "--first")[0], 2)
        code, _, err = run(FLAKY, "check", write("nj.json", "not json"), "--today", "2026-12-01", "--first")
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)


class Texts(unittest.TestCase):
    """SKILL.md and references/: the commands run as written and no reference is an orphan."""

    def texts(self):
        refs = os.path.join(HERE, "references")
        return {f: open(p, encoding="utf-8").read() for f, p in
                [("SKILL.md", os.path.join(HERE, "SKILL.md"))] + [(f, os.path.join(refs, f)) for f in sorted(os.listdir(refs))]}

    def test_every_reference_is_cited_by_the_skill_or_another_reference(self):
        t = self.texts()
        orphans = [f for f in t if f != "SKILL.md" and not any(f in body for g, body in t.items() if g != f)]
        self.assertEqual(orphans, [])

    def test_every_check_command_of_the_gate_has_its_required_options(self):
        n = 0
        for f, body in self.texts().items():
            for m in re.finditer(r"flaky_report\.py\"? check (<[^`]*)`", body):
                n += 1
                self.assertIn("--today", m.group(1), f)
                self.assertIn("--previous", m.group(1), f)
        self.assertGreaterEqual(n, 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
