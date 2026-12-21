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
                self.assertIn("not covered: ", out)

    def test_missing_local_pointer_is_not_covered(self):
        d = tempfile.mkdtemp(prefix="oad-")
        s = spec(schema={"$ref": "#/components/schemas/Nope"})
        code, out = run(write(d, "b.json", s), write(d, "h.json", s))
        self.assertNotEqual(code, 0, out)
        self.assertIn("not covered: ", out)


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
        b = spec(schema={"oneOf": [{"type": "string"}, {"type": "boolean"}]})
        h = spec(schema={"oneOf": [{"type": "integer"}, {"type": "boolean"}]})
        code, out = run(write(d, "b.json", b), write(d, "h.json", h))
        self.assertEqual(code, 1, out)
        self.assertIn("not covered: ", out)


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


def body(schema):
    return spec(schema=schema)


def reply(schema, **extra):
    s = spec()
    s["paths"]["/notes"]["post"]["responses"]["200"] = dict(
        {"description": "OK", "content": {"application/json": {"schema": schema}}}, **extra)
    return s


def obj(**props):
    return {"type": "object", "properties": props}


def diff(base, head):
    d = tempfile.mkdtemp(prefix="oad-d-")
    return run(write(d, "b.json", base), write(d, "h.json", head))


class StepThreeRules(unittest.TestCase):
    """SKILL.md step 3: "change a type or format; narrow accepted values; change default behavior;
    remove a field" are breaking. Each row is one of them."""

    def check(self, rows, code, text):
        for name, base, head in rows:
            with self.subTest(name=name):
                got, out = diff(base, head)
                self.assertEqual(got, code, out)
                self.assertIn(text, out)

    def test_narrowed_request_values_are_breaking(self):
        s = {"type": "string"}
        self.check([
            ("maxLength", body(obj(v=dict(s, maxLength=100))), body(obj(v=dict(s, maxLength=10)))),
            ("new maxLength", body(obj(v=s)), body(obj(v=dict(s, maxLength=10)))),
            ("new minimum", body(obj(v={"type": "integer"})), body(obj(v={"type": "integer", "minimum": 1}))),
            ("new pattern", body(obj(v=s)), body(obj(v=dict(s, pattern="^a")))),
            ("new enum", body(obj(v=s)), body(obj(v=dict(s, enum=["a"])))),
            ("exclusiveMaximum 3.0", body(obj(v={"type": "integer", "maximum": 9, "exclusiveMaximum": False})),
             body(obj(v={"type": "integer", "maximum": 9, "exclusiveMaximum": True}))),
            ("null refused", body(obj(v=dict(s, nullable=True))), body(obj(v=s))),
            ("format", body(obj(v=s)), body(obj(v=dict(s, format="date")))),
            ("default", body(obj(v=dict(s, default="a"))), body(obj(v=dict(s, default="b")))),
            ("extra fields refused", body(obj(v=s)), body(dict(obj(v=s), additionalProperties=False))),
            ("field removed from a strict body", body(dict(obj(v=s, w=s), additionalProperties=False)),
             body(dict(obj(v=s), additionalProperties=False))),
            ("through allOf", body(obj(v={"allOf": [dict(s, maxLength=100)]})),
             body(obj(v={"allOf": [dict(s, maxLength=10)]}))),
            ("type through allOf", body(obj(v={"allOf": [s]})), body(obj(v={"allOf": [{"type": "integer"}]}))),
        ], 1, "BREAKING")

    def test_new_enum_in_a_parameter_is_breaking(self):
        docs = []
        for schema in ({"type": "string"}, {"type": "string", "enum": ["a"]}):
            s = spec()
            s["paths"]["/notes"]["post"]["parameters"] = [{"in": "query", "name": "q", "schema": schema}]
            docs.append(s)
        code, out = diff(*docs)
        self.assertEqual(code, 1, out)
        self.assertIn("BREAKING", out)

    def test_response_that_guarantees_less_is_breaking(self):
        s = {"type": "string"}
        self.check([
            ("format", reply(obj(v=dict(s, format="date-time"))), reply(obj(v=dict(s, format="date")))),
            ("null returned", reply(obj(v=s)), reply(obj(v=dict(s, nullable=True)))),
            ("enum dropped", reply(obj(v=dict(s, enum=["a"]))), reply(obj(v=s))),
            ("map value retyped", reply({"type": "object", "additionalProperties": s}),
             reply({"type": "object", "additionalProperties": {"type": "integer"}})),
            ("header removed", reply(obj(v=s), headers={"X-Next": {"schema": s}}), reply(obj(v=s))),
        ], 1, "BREAKING")

    def test_compatible_changes_stay_green(self):
        s = {"type": "string"}
        self.check([
            ("request limit raised", body(obj(v=dict(s, maxLength=10))), body(obj(v=dict(s, maxLength=100)))),
            ("request limit dropped", body(obj(v=dict(s, maxLength=10))), body(obj(v=s))),
            ("response field added", reply(obj(v=s)), reply(obj(v=s, w=s))),
            ("open enum grows", reply(obj(v=dict(s, enum=["a"], **{"x-extensible-enum": True}))),
             reply(obj(v=dict(s, enum=["a", "b"], **{"x-extensible-enum": True})))),
            ("prose", body(dict(obj(v=s), description="old")), body(dict(obj(v=dict(s, example="z")), description="new"))),
            ("response header added", reply(obj(v=s)), reply(obj(v=s), headers={"X-Next": {"schema": s}})),
            ("object type made explicit", body({"properties": {"v": s}}), body(obj(v=s))),
        ], 0, "0 breaking")

    def test_open_enum_marker_is_written_in_the_rules(self):
        rules = os.path.join(os.path.dirname(os.path.dirname(SCRIPT)), "references", "rules.md")
        with open(rules, encoding="utf-8") as f:
            self.assertIn("x-extensible-enum: true", f.read())


class NothingReadIsNeverClean(unittest.TestCase):
    """CONTRACT.md section 8 (a) and AGENTS.md (bad input: short message, exit 2, no traceback)."""

    def test_documents_without_operations_are_not_covered(self):
        code, out = diff({}, {})
        self.assertEqual(code, 1, out)
        self.assertIn("not covered: ", out)

    def test_changed_keyword_the_script_does_not_compare_is_not_covered(self):
        a = {"type": "array", "items": {"type": "string"}}
        code, out = diff(body(obj(v=a)), body(obj(v=dict(a, uniqueItems=True))))
        self.assertEqual(code, 1, out)
        self.assertIn("not covered: ", out)

    def test_change_behind_a_ref_inside_one_of_is_not_covered(self):
        docs = []
        for t in ("string", "integer"):
            s = body({"oneOf": [{"$ref": "#/components/schemas/A"}, {"type": "boolean"}]})
            s["components"] = {"schemas": {"A": obj(v={"type": t})}}
            docs.append(s)
        code, out = diff(*docs)
        self.assertEqual(code, 1, out)
        self.assertIn("not covered: ", out)

    def test_unchanged_alias_inside_one_of_is_clean(self):
        s = body({"oneOf": [{"$ref": "#/components/schemas/Alias"}, {"type": "boolean"}]})
        s["components"] = {"schemas": {"Alias": {"$ref": "#/components/schemas/A"}, "A": obj(v={"type": "string"})}}
        code, out = diff(s, s)
        self.assertEqual(code, 0, out)

    def hook(self, schema, **more):
        s = spec()
        s["webhooks"] = dict({"paid": {"post": {
            "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/E"}}}},
            "responses": {"200": {"description": "OK"}}}}}, **more)
        s["components"] = {"schemas": {"E": schema}}
        return s

    def test_webhook_field_removed_is_breaking_and_a_new_webhook_is_not(self):
        s = {"type": "string"}
        code, out = diff(self.hook(obj(v=s, w=s)), self.hook(obj(v=s)))
        self.assertEqual(code, 1, out)
        self.assertIn("BREAKING", out)
        # OpenAPI 3.0 has no webhooks key; large public specs write x-webhooks with the same shape
        old, new = self.hook(obj(v=s, w=s)), self.hook(obj(v=s))
        for d in (old, new):
            d["x-webhooks"] = d.pop("webhooks")
        code, out = diff(old, new)
        self.assertEqual(code, 1, out)
        code, out = diff(self.hook(obj(v=s)), self.hook(obj(v=s, w=s), voided={"post": {"responses": {}}}))
        self.assertEqual(code, 0, out)

    def test_bad_documents_exit_2_without_traceback(self):
        good = spec()
        for name, bad in (("paths list", {"paths": []}), ("path item list", {"paths": {"/notes": []}}),
                          ("operation text", {"paths": {"/notes": {"post": "x"}}})):
            with self.subTest(name=name):
                for pair in ((bad, good), (bad, bad)):
                    code, out = diff(*pair)
                    self.assertEqual(code, 2, out)
                    self.assertNotIn("Traceback", out)

    def test_malformed_yaml_exits_2_without_traceback(self):
        d = tempfile.mkdtemp(prefix="oad-y-")
        p = os.path.join(d, "b.yaml")
        with open(p, "w", encoding="utf-8") as f:
            f.write("a: [1\nb: }")
        code, out = run(p, p)
        self.assertEqual(code, 2, out)
        self.assertNotIn("Traceback", out)


class ReviewFindings(unittest.TestCase):
    """A nullable wrapper is no real choice; a header that stops being guaranteed breaks its readers."""

    def docs(self, customer):
        d = reply({"$ref": "#/components/schemas/Order"})
        d["components"] = {"schemas": {
            "Order": obj(id={"type": "string"}, customer={"anyOf": [{"$ref": "#/components/schemas/Customer"},
                                                                    {"type": "null"}]}),
            "Customer": customer}}
        return d

    def test_optional_field_added_behind_a_nullable_any_of_is_clean(self):
        code, out = diff(self.docs(obj(id={"type": "string"})),
                         self.docs(obj(id={"type": "string"}, nickname={"type": "string"})))
        self.assertEqual(code, 0, out)
        self.assertIn("customer.nickname: property added", out)

    def test_field_removed_behind_a_nullable_any_of_is_breaking(self):
        code, out = diff(self.docs(obj(id={"type": "string"}, nickname={"type": "string"})),
                         self.docs(obj(id={"type": "string"})))
        self.assertEqual(code, 1, out)
        self.assertIn("BREAKING", out)
        self.assertIn("customer.nickname: property removed", out)

    def test_a_real_choice_stays_not_covered(self):
        two = lambda t: reply(obj(v={"anyOf": [{"type": "string"}, {"type": t}]}))
        code, out = diff(two("integer"), two("boolean"))
        self.assertEqual(code, 1, out)
        self.assertIn("not covered: ", out)

    def test_response_header_no_longer_required_is_breaking(self):
        head = lambda req: reply(obj(), headers={"ETag": {"required": req, "schema": {"type": "string"}}})
        code, out = diff(head(True), head(False))
        self.assertEqual(code, 1, out)
        self.assertIn("header ETag no longer guaranteed", out)
        code, out = diff(head(False), head(True))
        self.assertEqual(code, 0, out)

    def test_null_added_to_an_untyped_model_is_never_clean(self):
        model = {"properties": {"id": {"type": "string"}}}
        code, out = diff(reply(obj(c=model)), reply(obj(c={"anyOf": [model, {"type": "null", "title": "None"}]})))
        self.assertEqual(code, 1, out)

    def test_enum_marked_open_in_the_same_change_still_breaks_todays_clients(self):
        s = {"type": "string"}
        code, out = diff(reply(obj(v=dict(s, enum=["a"]))),
                         reply(obj(v=dict(s, enum=["a", "b"], **{"x-extensible-enum": True}))))
        self.assertEqual(code, 1, out)
        self.assertIn("BREAKING", out)

    def test_keyword_next_to_an_external_ref_is_not_dropped(self):
        d = tempfile.mkdtemp(prefix="oad-sib-")
        paths = []
        for side, more in (("b", {}), ("h", {"multipleOf": 5})):
            write(os.path.join(d, side), "n.json", {"type": "integer"})
            paths.append(write(os.path.join(d, side), "api.json", body(obj(n=dict({"$ref": "./n.json"}, **more)))))
        code, out = run(*paths)
        self.assertEqual(code, 1, out)
        self.assertIn("not covered: ", out)

    def test_keyword_next_to_a_ref_is_not_dropped(self):
        d = lambda **more: dict(body(obj(n=dict({"$ref": "#/components/schemas/N"}, **more))),
                                components={"schemas": {"N": {"type": "integer"}}})
        code, out = diff(d(), d(multipleOf=5))
        self.assertEqual(code, 1, out)
        self.assertIn("not covered: ", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
