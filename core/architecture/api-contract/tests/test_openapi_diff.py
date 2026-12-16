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


class ResolvedPerRevision(unittest.TestCase):
    """Each document is read with the files of its own revision; what the diff did not compare is
    never clean (CONTRACT 8 (a))."""

    def test_base_and_head_in_one_folder_reading_one_dependency_is_not_covered(self):
        d = tempfile.mkdtemp(prefix="oad-same-")
        write(d, "payload.json", {"type": "object", "properties": {"value": {"type": "integer"}}})
        s = spec(schema={"$ref": "./payload.json"})
        code, out = run(write(d, "base.json", s), write(d, "head.json", s))
        self.assertEqual(code, 1, out)
        self.assertIn("same file", out)

    def test_external_cycle_is_not_covered(self):
        d = tempfile.mkdtemp(prefix="oad-cycle-")
        for side in ("b", "h"):
            write(os.path.join(d, side), "a.json", {"$ref": "./b.json"})
            write(os.path.join(d, side), "b.json", {"$ref": "./a.json"})
        paths = [write(os.path.join(d, side), "api.json", spec(schema={"$ref": "./a.json"})) for side in ("b", "h")]
        code, out = run(*paths)
        self.assertEqual(code, 1, out)
        self.assertIn("circular", out)

    def test_local_cycle_is_not_covered(self):
        d = tempfile.mkdtemp(prefix="oad-lcycle-")
        s = spec(schema={"$ref": "#/components/schemas/A"})
        s["components"] = {"schemas": {"A": {"$ref": "#/components/schemas/B"}, "B": {"$ref": "#/components/schemas/A"}}}
        code, out = run(write(d, "b.json", s), write(d, "h.json", s))
        self.assertEqual(code, 1, out)
        self.assertIn("circular", out)

    def test_body_made_required_through_a_shared_path_item_is_breaking(self):
        d = tempfile.mkdtemp(prefix="oad-pi-")
        docs = []
        for name, req in (("b.json", False), ("h.json", True)):
            s = spec(required=req)
            s["components"] = {"pathItems": {"Notes": s["paths"]["/notes"]}}
            s["paths"]["/notes"] = {"$ref": "#/components/pathItems/Notes"}
            docs.append(write(d, name, s))
        code, out = run(*docs)
        self.assertEqual(code, 1, out)
        self.assertIn("request body became required", out)

    def test_recursive_schema_is_compared_and_clean(self):
        # a tree node that holds its children is a schema, not a broken reference
        d = tempfile.mkdtemp(prefix="oad-rec-")
        for side in ("b", "h"):
            write(os.path.join(d, side), "node.json", {"type": "object", "properties": {
                "name": {"type": "string"}, "children": {"type": "array", "items": {"$ref": "./node.json"}}}})
        paths = [write(os.path.join(d, side), "api.json", spec(schema={"$ref": "./node.json"})) for side in ("b", "h")]
        code, out = run(*paths)
        self.assertEqual(code, 0, out)
        s = spec(schema={"$ref": "#/components/schemas/Node"})
        s["components"] = {"schemas": {"Node": {"type": "object", "properties": {
            "children": {"type": "array", "items": {"$ref": "#/components/schemas/Node"}}}}}}
        code, out = run(write(d, "lb.json", s), write(d, "lh.json", s))
        self.assertEqual(code, 0, out)

    def test_changed_one_of_is_not_covered(self):
        d = tempfile.mkdtemp(prefix="oad-oneof-")
        b = spec(schema={"oneOf": [{"type": "string"}]})
        h = spec(schema={"oneOf": [{"type": "integer"}]})
        code, out = run(write(d, "b.json", b), write(d, "h.json", h))
        self.assertEqual(code, 1, out)
        self.assertIn("not covered", out)


class EveryMediaType(unittest.TestCase):
    """Every media type of a body or response is a contract: a change in text/plain is breaking even
    when application/json stays the same."""

    def doc(self, plain_type, json_type="string", drop=None):
        content = {"application/json": {"schema": {"type": "object", "properties": {"v": {"type": json_type}}}},
                   "text/plain": {"schema": {"type": "object", "properties": {"v": {"type": plain_type}}}}}
        if drop:
            content.pop(drop)
        return {"openapi": "3.0.3", "info": {"title": "t", "version": "1"}, "paths": {"/notes": {"get": {
            "responses": {"200": {"description": "OK", "content": content}}}}}}

    def test_retyped_field_in_a_second_media_type_is_breaking(self):
        d = tempfile.mkdtemp(prefix="oad-mt-")
        code, out = run(write(d, "b.json", self.doc("string")), write(d, "h.json", self.doc("integer")))
        self.assertEqual(code, 1, out)
        self.assertIn("text/plain", out)

    def test_removed_response_media_type_is_breaking(self):
        d = tempfile.mkdtemp(prefix="oad-mt2-")
        code, out = run(write(d, "b.json", self.doc("string")), write(d, "h.json", self.doc("string", drop="text/plain")))
        self.assertEqual(code, 1, out)
        self.assertIn("text/plain", out)

    def test_same_media_types_are_clean(self):
        d = tempfile.mkdtemp(prefix="oad-mt3-")
        code, out = run(write(d, "b.json", self.doc("string")), write(d, "h.json", self.doc("string")))
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
