#!/usr/bin/env python3
"""Tests of the adapter helpers that run in a gate (Python and TypeScript module rules).

Sources of the expected values:
- software-architecture references/module-rule.md: EX-1 every exception has a reason and a date;
  MR-0 every source file belongs to exactly one module kind; test code follows the same rules as the
  module it tests, and may use fakes from a test-support module; the rule must run and be read.
- adapters/python/importlinter.example.toml: one ignore_imports entry per line with its annotation.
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


if __name__ == "__main__":
    if not NODE:
        print("warn node not installed; TypeScript adapter cases NOT run")
    unittest.main(verbosity=1)
