"""openapi_diff.py: two misses of the breaking-change gate.

Sources of the expected values:
- api-contract SKILL.md step 3: "make an optional field required" is breaking; a request body that
  turns from optional to required is the same rule (old clients that send no body fail).
- CONTRACT.md section 8 (a): what the tool did not read is "not covered", never clean; a `$ref` to a
  file it cannot read is not a pass. A retyped field is breaking wherever the schema lives.

Run: python3 -I core/architecture/api-contract/tests/test_openapi_diff.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "openapi_diff.py")


def spec(required=False, schema=None):
    schema = schema or {"type": "object", "properties": {"value": {"type": "string"}}}
    return {"openapi": "3.0.3", "info": {"title": "t", "version": "1"}, "paths": {"/notes": {"post": {
        "requestBody": {"required": required, "content": {"application/json": {"schema": schema}}},
        "responses": {"200": {"description": "OK"}}}}}}


def write(folder, name, data):
    os.makedirs(folder, exist_ok=True)
    p = os.path.join(folder, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return p


def run(base, head):
    r = subprocess.run([sys.executable, "-I", SCRIPT, base, head], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class RequestBody(unittest.TestCase):
    def test_optional_body_made_required_is_breaking(self):
        d = tempfile.mkdtemp(prefix="oad-")
        code, out = run(write(d, "b.json", spec(False)), write(d, "h.json", spec(True)))
        self.assertEqual(code, 1, out)
        self.assertIn("request body became required", out)

    def test_required_body_made_optional_is_not_breaking(self):
        d = tempfile.mkdtemp(prefix="oad-")
        code, out = run(write(d, "b.json", spec(True)), write(d, "h.json", spec(False)))
        self.assertEqual(code, 0, out)


class ExternalRef(unittest.TestCase):
    def pair(self, base_type, head_type, ref="./payload.json"):
        d = tempfile.mkdtemp(prefix="oad-")
        paths = []
        for name, t in (("base", base_type), ("head", head_type)):
            write(os.path.join(d, name), "payload.json",
                  {"type": "object", "properties": {"value": {"type": t}}})
            paths.append(write(os.path.join(d, name), "api.json", spec(schema={"$ref": ref})))
        return run(*paths)

    def test_retyped_field_in_an_external_file_is_breaking(self):
        code, out = self.pair("string", "integer")
        self.assertEqual(code, 1, out)
        self.assertIn("type string -> integer", out)

    def test_same_external_schema_is_clean(self):
        code, out = self.pair("string", "string")
        self.assertEqual(code, 0, out)

    def test_unreadable_ref_is_not_covered_never_clean(self):
        for ref in ("./missing.json", "https://example.com/payload.json", "../../outside.json"):
            with self.subTest(ref=ref):
                code, out = self.pair("string", "string", ref=ref)
                self.assertNotEqual(code, 0, out)
                self.assertIn("not covered", out)

    def test_missing_local_pointer_is_not_covered(self):
        d = tempfile.mkdtemp(prefix="oad-")
        s = spec(schema={"$ref": "#/components/schemas/Nope"})
        code, out = run(write(d, "b.json", s), write(d, "h.json", s))
        self.assertNotEqual(code, 0, out)
        self.assertIn("not covered", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
