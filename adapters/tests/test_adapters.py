#!/usr/bin/env python3
"""Tests of the adapter helpers that run in a gate (Python and TypeScript module rules).

Sources of the expected values:
- software-architecture references/module-rule.md: EX-1 every exception has a reason and a date;
  MR-0 every source file belongs to exactly one module kind; test code follows the same rules as the
  module it tests, and may use fakes from a test-support module; the rule must run and be read.
- adapters/python/importlinter.example.toml: one ignored_imports entry per line with its annotation.
- CONTRACT.md section 8 (a): input the tool did not read is "not covered", never clean.

Run: python3 -I adapters/tests/test_adapters.py
Node is needed for the TypeScript cases; without it they are reported as not run (exit 0, warn line).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ADAPTERS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY_CHECK = os.path.join(ADAPTERS, "python", "check_module_rules.py")
TS = os.path.join(ADAPTERS, "typescript")
NODE = shutil.which("node")


def py_check(toml):
    d = tempfile.mkdtemp(prefix="adapt-py-")
    pkg = os.path.join(d, "src", "exemplo")
    os.makedirs(pkg)
    p = os.path.join(d, "pyproject.toml")
    with open(p, "w", encoding="utf-8") as f:
        f.write(toml)
    r = subprocess.run([sys.executable, "-I", PY_CHECK, "--pyproject", p, "--package-dir", pkg,
                        "--today", "2026-12-15"], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


HEAD = ('[tool.importlinter]\nroot_package = "exemplo"\n[[tool.importlinter.contracts]]\nname = "c"\n'
        'type = "independence"\nmodules = ["exemplo.modules.a.impl", "exemplo.modules.b.impl"]\n')


class PythonExceptions(unittest.TestCase):
    def test_escaped_arrow_without_annotation_is_ex1(self):
        code, out = py_check(HEAD + 'ignore_imports = [\n    "exemplo.modules.a.impl -\\u003e exemplo.modules.b.impl",\n]\n')
        self.assertEqual(code, 1, out)
        self.assertIn("EX-1", out)

    def test_literal_string_and_multiline_array_forms_are_read(self):
        for body in ("ignore_imports = [\n    'exemplo.modules.a.impl -> exemplo.modules.b.impl',\n]\n",
                     "ignore_imports = [\n    \"\"\"exemplo.modules.a.impl -> exemplo.modules.b.impl\"\"\",\n]\n",
                     "ignore_imports = [\n    \"\"\"exemplo.modules.a.impl ->\\\n    exemplo.modules.b.impl\"\"\",  "
                     "# reason: split; until: 2027-03-31\n]\n"):
            with self.subTest(body=body):
                code, out = py_check(HEAD + body)
                self.assertEqual(code, 1, out)
                self.assertIn("EX-1", out)

    def test_annotated_entry_passes_and_expired_is_ex2(self):
        ok = ('ignore_imports = [\n    "exemplo.modules.a.impl -> exemplo.modules.b.impl",  '
              '# reason: port not extracted; until: 2027-03-31\n]\n')
        code, out = py_check(HEAD + ok)
        self.assertEqual(code, 0, out)
        code, out = py_check(HEAD + ok.replace("2027-03-31", "2026-01-01"))
        self.assertEqual(code, 1, out)
        self.assertIn("EX-2", out)

    def test_annotated_escaped_entry_passes(self):
        code, out = py_check(HEAD + 'ignore_imports = [\n    "exemplo.modules.a.impl -\\u003e exemplo.modules.b.impl",  '
                             '# reason: port not extracted; until: 2027-03-31\n]\n')
        self.assertEqual(code, 0, out)

    def test_invalid_toml_is_bad_input(self):
        code, out = py_check(HEAD + "ignore_imports = [\n")
        self.assertEqual(code, 2, out)
        self.assertNotIn("Traceback", out)


class PythonExceptionPosition(unittest.TestCase):
    """EX-1 binds the annotation to the entry import-linter reads: same contract, same line."""

    def test_equivalent_header_spellings_name_the_same_contract(self):
        ok = ('ignore_imports = [\n    "exemplo.modules.a.impl -> exemplo.modules.b.impl",  '
              '# reason: port not extracted; until: 2027-03-31\n]\n')
        for header in ('[["tool".importlinter.contracts]]', "[[ tool . 'importlinter' . contracts ]]",
                       '[["tool"."importlinter"."contracts"]]'):
            with self.subTest(header=header):
                code, out = py_check(HEAD.replace("[[tool.importlinter.contracts]]", header) + ok)
                self.assertEqual(code, 0, out)

    def test_annotated_copy_in_another_table_does_not_cover_the_contract_entry(self):
        toml = (HEAD + 'ignore_imports = ["exemplo.modules.a.impl -> exemplo.modules.b.impl"]\n'
                '[tool.other]\nignore_imports = [\n    "exemplo.modules.a.impl -> exemplo.modules.b.impl",  '
                '# reason: other tool; until: 2027-03-31\n]\n')
        code, out = py_check(toml)
        self.assertEqual(code, 1, out)
        self.assertIn("EX-1", out)

    def test_annotation_in_another_contract_does_not_cover_this_one(self):
        second = ('[[tool.importlinter.contracts]]\nname = "d"\ntype = "independence"\n'
                  'modules = ["exemplo.modules.a.impl", "exemplo.modules.c.impl"]\n')
        toml = (HEAD + 'ignore_imports = ["exemplo.modules.a.impl -> exemplo.modules.b.impl"]\n' + second +
                'ignore_imports = [\n    "exemplo.modules.a.impl -> exemplo.modules.b.impl",  '
                '# reason: port not extracted; until: 2027-03-31\n]\n')
        code, out = py_check(toml)
        self.assertEqual(code, 1, out)
        self.assertIn("EX-1", out)


class PythonRuntimeFloor(unittest.TestCase):
    """README: the helper needs Python 3.11 (tomllib) or the tomli package on an older Python."""

    def run_without_tomllib(self, with_tomli):
        d = tempfile.mkdtemp(prefix="adapt-floor-")
        pkg = os.path.join(d, "src", "exemplo")
        os.makedirs(pkg)
        p = os.path.join(d, "pyproject.toml")
        with open(p, "w", encoding="utf-8") as f:
            f.write(HEAD)
        prelude = ("import sys, runpy, tomllib as real\n"
                   f"sys.modules['tomli'] = real if {with_tomli!r} else None\n"
                   "sys.modules['tomllib'] = None\n"
                   f"sys.argv = [{PY_CHECK!r}, '--pyproject', {p!r}, '--package-dir', {pkg!r}, '--today', '2026-12-15']\n"
                   f"runpy.run_path({PY_CHECK!r}, run_name='__main__')\n")
        r = subprocess.run([sys.executable, "-I", "-c", prelude], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def test_older_python_with_tomli_runs_the_gate(self):
        code, out = self.run_without_tomllib(True)
        self.assertEqual(code, 0, out)

    def test_older_python_without_tomli_names_the_migration(self):
        code, out = self.run_without_tomllib(False)
        self.assertEqual(code, 2, out)
        self.assertIn("tomli", out)
        self.assertNotIn("Traceback", out)

    def test_readme_declares_the_floor(self):
        text = open(os.path.join(ADAPTERS, "python", "README.md"), encoding="utf-8").read()
        self.assertIn("Python 3.11", text)
        self.assertIn("tomli", text)


class CSharpInventory(unittest.TestCase):
    """No .NET here: the C# example is checked by its text. README: the gate reads the product projects
    of THE solution its command builds, and loads them from the current build (deps.json), so an old
    DLL with a product name or a second solution in the same folder changes nothing."""

    SRC = open(os.path.join(ADAPTERS, "csharp", "ModuleRulesTests.example.cs"), encoding="utf-8").read()

    def test_reads_one_named_solution(self):
        self.assertIn("SolutionFile", self.SRC)
        self.assertNotIn('GetFiles("*.sln")', self.SRC)
        self.assertNotIn('GetFiles("*.slnx")', self.SRC)

    def test_loads_product_assemblies_from_the_current_build(self):
        self.assertIn(".deps.json", self.SRC)
        self.assertNotIn('ProductPrefix + "*.dll"', self.SRC)

    def test_the_architecture_gate_always_builds(self):
        # deps.json binds the rule to the build only when the gate builds: --no-build reads an old output
        text = open(os.path.join(ADAPTERS, "csharp", "README.md"), encoding="utf-8").read()
        gate = [l for l in text.splitlines() if l.startswith("- Gate:")]
        self.assertTrue(gate and "--no-build" not in gate[0], gate)
        self.assertIn("never `--no-build`", text)

    def test_readme_names_the_solution_setting(self):
        text = open(os.path.join(ADAPTERS, "csharp", "README.md"), encoding="utf-8").read()
        self.assertIn("SolutionFile", text)
        self.assertIn("deps.json", text)


def node(script, stdin=None, cwd=None):
    r = subprocess.run([NODE, *script], input=stdin, capture_output=True, text=True, cwd=cwd or TS)
    return r.returncode, r.stdout + r.stderr


@unittest.skipUnless(NODE, "node not installed")
class TypeScriptStaleExceptions(unittest.TestCase):
    def run_stale(self, payload):
        d = tempfile.mkdtemp(prefix="adapt-ts-")
        return node([os.path.join(TS, "stale-exceptions.mjs")], stdin=payload, cwd=d)

    def test_empty_object_is_not_a_graph(self):
        for payload in ("{}", '{"modules": []}', '{"modules": {}, "summary": {}}', "[]"):
            with self.subTest(payload=payload):
                code, out = self.run_stale(payload)
                self.assertEqual(code, 2, out)
                self.assertIn("not covered", out)

    def test_incomplete_entries_or_summary_are_not_covered(self):
        """CONTRACT 8 (a): input the tool did not read is not covered; a missing counter is not zero."""
        dep = [{"resolved": "src/modules/b/api/y.ts"}]
        for graph in ({"modules": [{"source": "", "dependencies": dep}], "summary": {"error": 0}},
                      {"modules": [{"source": "src/modules/a/impl/x.ts", "dependencies": dep}], "summary": {}},
                      {"modules": [{"source": "src/modules/a/impl/x.ts", "dependencies": dep}],
                       "summary": {"error": "0"}},
                      {"modules": [{"source": "src/modules/a/impl/x.ts", "dependencies": [{}]}],
                       "summary": {"error": 0}},
                      {"modules": [{"source": "lib/other.ts", "dependencies": []}], "summary": {"error": 0}},
                      {"modules": [{"source": "src/modules/orders/impl/x.ts"}], "summary": {"error": 0}}):
            with self.subTest(graph=graph):
                code, out = self.run_stale(json.dumps(graph))
                self.assertEqual(code, 2, out)
                self.assertIn("not covered", out)

    def test_producer_errors_are_kept(self):
        graph = {"modules": [{"source": "src/modules/a/impl/x.ts", "dependencies": []}],
                 "summary": {"error": 2, "violations": [{"rule": {"name": "MR-3-impl-no-other-impl"}}]}}
        code, out = self.run_stale(json.dumps(graph))
        self.assertEqual(code, 1, out)
        self.assertIn("2 error", out)

    def test_real_graph_without_exceptions_passes(self):
        graph = {"modules": [{"source": "src/modules/a/impl/x.ts",
                              "dependencies": [{"resolved": "src/modules/b/api/y.ts"}]}],
                 "summary": {"error": 0, "violations": []}}
        code, out = self.run_stale(json.dumps(graph))
        self.assertEqual(code, 0, out)
        self.assertIn("module edges: 1", out)


@unittest.skipUnless(NODE, "node not installed")
class TypeScriptClassification(unittest.TestCase):
    JS = """
const regras = require('./dependency-cruiser.example.cjs').forbidden;
const layout = require('./module-layout.cjs');
const r0 = regras.find(({name}) => name === 'MR-0-unclassified');
const hits = (rule, p) => new RegExp(rule.from.path).test(p) && !(rule.from.pathNot || []).some((x) => new RegExp(x).test(p));
const out = {};
for (const p of process.argv.slice(1)) out[p] = {mr0: hits(r0, p), module: layout.moduleOf(p)};
const ts = regras.filter(({name}) => name.startsWith('MR-0-test-support'));
out.rules = ts.map(({name, from, to}) => ({name, from, to}));
console.log(JSON.stringify(out));
"""

    def classify(self, *paths):
        code, out = node(["-e", self.JS, *paths])
        self.assertEqual(code, 0, out)
        return json.loads(out)

    def test_test_file_outside_any_module_breaks_mr0(self):
        r = self.classify("src/misc/format.spec.ts")
        self.assertTrue(r["src/misc/format.spec.ts"]["mr0"], r)

    def test_test_file_inside_a_module_belongs_to_it(self):
        r = self.classify("src/modules/orders/impl/charge.spec.ts")
        self.assertFalse(r["src/modules/orders/impl/charge.spec.ts"]["mr0"], r)
        self.assertEqual(r["src/modules/orders/impl/charge.spec.ts"]["module"], "orders-impl")

    def test_test_support_is_a_classified_module_only_tests_may_use(self):
        r = self.classify("src/test-support/fake-payments.ts")
        self.assertFalse(r["src/test-support/fake-payments.ts"]["mr0"], r)
        self.assertEqual(r["src/test-support/fake-payments.ts"]["module"], "test-support")
        self.assertTrue(r["rules"], "a rule keeps production code away from test-support")


class PythonRenamedOption(unittest.TestCase):
    """import-linter 2.18 renamed `ignore_imports` to `ignored_imports`; EX-1 and EX-2 bind both."""

    ENTRY = '    "exemplo.modules.a.impl -> exemplo.modules.b.impl",'

    def test_new_name_follows_the_same_rules(self):
        for note, want in (("", 1), ("  # reason: port not extracted; until: 2026-01-01", 1),
                           ("  # reason: port not extracted; until: 2027-03-31", 0)):
            with self.subTest(note=note):
                code, out = py_check(HEAD + "ignored_imports = [\n" + self.ENTRY + note + "\n]\n")
                self.assertEqual(code, want, out)

    def test_contract_that_silences_unused_exceptions_fails_ex3(self):
        for option in ("unmatched_ignored_imports_alerting", "unmatched_ignore_imports_alerting"):
            for level, want in (("none", 1), ("warn", 1), ("error", 0)):
                with self.subTest(option=option, level=level):
                    code, out = py_check(HEAD + f'{option} = "{level}"\n')
                    self.assertEqual(code, want, out)

    def test_file_without_contracts_is_not_covered(self):
        code, out = py_check('[project]\nname = "x"\n')
        self.assertEqual(code, 2, out)
        self.assertIn("not covered", out)


if __name__ == "__main__":
    if not NODE:
        print("warn node not installed; TypeScript adapter cases NOT run")
    unittest.main(verbosity=1)
