#!/usr/bin/env python3
"""Breaking-change diff between two OpenAPI 3.x documents in JSON (stdlib only).

Usage: openapi_diff.py BASE.json HEAD.json
YAML: convert first (the profile tool), or install PyYAML: .yaml/.yml are loaded if PyYAML exists.
Detects (BREAKING): removed path, operation, 2xx response, response header or media type; new required
parameter; parameter, body or body field made required; removed or retyped response property; removed
property of a request body that refuses unknown fields; changed type, format or default; request values
narrowed (enum, const, pattern, lengths, bounds, null, additionalProperties); response values widened
(enum value added or enum dropped unless the base has x-extensible-enum true, null, additionalProperties); changed
security. allOf is merged. Webhooks (x-webhooks in 3.0) and callbacks are compared with the directions swapped (the
provider sends the request). Additive changes, and a default added where there was none, are INFO.
Resolves local $ref (#/components/...) and $ref to a file in the folder of the document or below
(`./payload.json`, `schemas/a.yaml#/Pet`). A $ref it cannot read (missing file or pointer, URL,
absolute path, a path that leaves the folder), a loop of $ref with no schema, any changed keyword not
listed above (oneOf and anyOf with a real choice, not, uniqueItems, servers and so on; prose and x- keys are ignored), a base
with no operation, and a file that base and head both read (each revision needs its own folder) are
printed `not covered` and never count as clean. A Path Item may be a $ref.
Exit 1 on any BREAKING or not covered, 0 otherwise, 2 on bad input.
"""
if __name__ == "__main__" and __import__("sys").argv[1:2] in (["-h"], ["--help"]):
    print(__doc__)
    raise SystemExit(0)
import json
import pathlib
import sys

UPPER = ("maximum", "exclusiveMaximum", "maxLength", "maxItems", "maxProperties")
LOWER = ("minimum", "exclusiveMinimum", "minLength", "minItems", "minProperties")
PROSE = {"title", "summary", "description", "example", "examples", "externalDocs", "deprecated", "tags",
         "operationId", "$comment", "$id", "$schema", "$anchor", "$defs", "definitions"}
SCHEMA = {"type", "nullable", "format", "default", "enum", "const", "pattern", "properties", "required", "items",
          "additionalProperties", "allOf", *UPPER, *LOWER}
METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")


def load(p):
    path = pathlib.Path(p)
    text = path.read_text(encoding="utf-8")
    if path.suffix in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore
        except ImportError:
            raise ValueError(f"{p}: YAML needs PyYAML; convert to JSON first")
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError as e:
            raise ValueError(f"{p}: not YAML ({e.__class__.__name__})")
        return json.loads(json.dumps(data, default=str))  # JSON types: response code 200 is "200"
    return json.loads(text)


MISSING = object()


def pointer(doc, ptr):
    """JSON pointer ('' or '/a/b') into doc; MISSING when a part is absent."""
    cur = doc
    for part in [p for p in ptr.split("/")[1:]] if ptr else []:
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return MISSING
    return cur


def beside_ref(keys):
    """OpenAPI 3.1: keywords next to a $ref apply too; prose and x- keys do not count."""
    return any(k not in PROSE and not k.startswith("x-") for k in keys)


def inline_external(node, here, root, main, nc, cache, stack=(), chain=()):
    """Replace every $ref to another file by its content (recursively, relative to the file that holds
    the ref). A local '#/' ref of the main document stays for Doc.deref. What cannot be read goes to nc.
    stack: refs being expanded (a ref met again inside its own content is a recursive schema, already
    compared at its first level); chain: refs met since the last schema with content (a loop of refs
    with no schema in between is unreadable: not covered)."""
    if isinstance(node, list):
        return [inline_external(v, here, root, main, nc, cache, stack) for v in node]
    if not isinstance(node, dict):
        return node
    ref = node.get("$ref")
    if not isinstance(ref, str):
        return {k: inline_external(v, here, root, main, nc, cache, stack) for k, v in node.items()}
    rest = {k: v for k, v in node.items() if k != "$ref"}
    target, _, ptr = ref.partition("#")
    if not target and here == main:
        return node
    if beside_ref(set(rest) - {*METHODS, "parameters", "servers"}):  # not a Path Item, which has no allOf
        return inline_external({"allOf": [{"$ref": ref}, rest]}, here, root, main, nc, cache, stack, chain)
    if "://" in target or target.startswith("/") or (target[1:2] == ":"):
        nc.append(f"{ref}: only files in the folder of the spec are read")
        return {}
    path = (here.parent / target).resolve() if target else here
    if path != root and root not in path.parents:
        nc.append(f"{ref}: leaves the folder of the spec")
        return {}
    if path not in cache:
        try:
            cache[path] = load(path)
        except (OSError, ValueError) as e:
            nc.append(f"{ref}: cannot read ({e.__class__.__name__})")
            return {}
    key = (path, ptr)
    if key in chain:
        nc.append(f"{ref}: circular $ref with no schema in between, not compared")
        return {}
    if key in stack:
        return {}
    found = pointer(cache[path], ptr)
    if found is MISSING:
        nc.append(f"{ref}: pointer not found")
        return {}
    if path == main and ptr.startswith("/"):
        return {"$ref": "#" + ptr}
    return inline_external(found, path, root, main, nc, cache, stack + (key,), chain + (key,))


class Doc:
    def __init__(self, d, nc=None):
        self.d = d
        self.nc = nc if nc is not None else []

    def deref(self, node, seen=()):
        while isinstance(node, dict) and "$ref" in node:
            ref = node["$ref"]
            if ref in seen:
                self.nc.append(f"{ref}: circular $ref with no schema in between, not compared")
                return {}
            if not isinstance(ref, str) or not ref.startswith("#/"):
                self.nc.append(f"{ref}: not resolved")
                return {}
            seen = seen + (ref,)
            cur = pointer(self.d, ref[1:])
            if cur is MISSING:
                self.nc.append(f"{ref}: pointer not found")
                return {}
            node = cur
        if node is None or node is True:
            return {}
        if node is False:
            return {"not": {}}
        if not isinstance(node, dict):
            raise TypeError(f"an object was expected, found {type(node).__name__}")
        return node


def flat(doc, s, seen=()):
    """The schema with its allOf merged: a rule holds the same wherever it is written. Properties and
    required add up, bounds take the tighter one, enums intersect; any other keyword that two parts
    write differently is kept apart under `allOf.<keyword>`, so a change there is not covered."""
    if isinstance(s, dict) and isinstance(s.get("$ref"), str):
        if s["$ref"] in seen:
            doc.nc.append(f"{s['$ref']}: circular allOf, not compared")
            return {}
        seen = seen + (s["$ref"],)
        rest = {k: v for k, v in s.items() if k != "$ref"}
        if beside_ref(rest):
            return flat(doc, {"allOf": [{"$ref": s["$ref"]}, rest]}, seen[:-1])
    s = doc.deref(s)
    for k in ("anyOf", "oneOf"):  # one branch, or one branch plus null, is that branch: no real choice
        opts = s.get(k)
        if isinstance(opts, list) and opts and "allOf" not in s:
            real = [o for o in opts if bare(o) != {"type": "null"}]
            if len(real) == 1:
                s = {x: v for x, v in s.items() if x != k}
                s["allOf"] = [real[0]] if len(real) == len(opts) else [real[0], {"nullable": True}]
                break
    out = {k: v for k, v in s.items() if k != "allOf"}
    for sub in s.get("allOf", []):
        for k, v in flat(doc, sub, seen).items():
            if k not in out or k in PROSE:
                out.setdefault(k, v)
            elif k == "properties":
                out[k] = {**v, **{n: {"allOf": [p, v[n]]} if n in v and v[n] != p else p for n, p in out[k].items()}}
            elif k == "required":
                out[k] = sorted({*out[k], *v})
            elif k == "enum":
                out[k] = [x for x in out[k] if x in v]
            elif out[k] == v:
                pass
            elif k in UPPER + LOWER and number(out[k]) and number(v):
                out[k] = (min if k in UPPER else max)(out[k], v)
            else:
                out.setdefault(f"allOf.{k}", []).append(v)
    return out


def bare(n):
    """A node without prose, to compare; a property may be named "description", so only text is prose."""
    if isinstance(n, list):
        return [bare(x) for x in n]
    if isinstance(n, dict):
        return {k: bare(v) for k, v in n.items() if not (k in PROSE and isinstance(v, str))}
    return n


def refs_in(node):
    found, todo = set(), [node]
    while todo:
        cur = todo.pop()
        if isinstance(cur, list):
            todo += cur
        elif isinstance(cur, dict):
            if isinstance(cur.get("$ref"), str):
                found.add(cur["$ref"])
            todo += cur.values()
    return found


def loops(doc, ref):
    """A chain of refs that never reaches a schema."""
    seen = set()
    while isinstance(ref, str) and ref not in seen:
        seen.add(ref)
        node = pointer(doc.d, ref[1:])
        ref = node.get("$ref") if isinstance(node, dict) else None
    return ref is not None


def dirty_refs(bd, hd):
    """The local refs whose content differs between the documents or cannot be read, and every ref that
    reaches one of them. A node equal in both that holds none of these did not change."""
    dirty, users = set(), {}
    for ref in refs_in(bd.d) | refs_in(hd.d):
        ends = [pointer(doc.d, ref[1:]) if ref.startswith("#/") else MISSING for doc in (bd, hd)]
        if MISSING in ends or bare(ends[0]) != bare(ends[1]) or loops(bd, ref) or loops(hd, ref):
            dirty.add(ref)
        for end in ends:
            for inner in refs_in(end) if end is not MISSING else ():
                users.setdefault(inner, set()).add(ref)
    todo = list(dirty)
    while todo:
        new = users.get(todo.pop(), set()) - dirty
        dirty |= new
        todo += new
    return dirty


def changed(bd, b, h):
    return bare(b) != bare(h) or not bd.dirty.isdisjoint(refs_in(b))


def leftovers(bd, b, h, known, where):
    """Whatever changed and no rule here compares is not covered, never clean."""
    for k in sorted(set(b) | set(h)):
        if k in known or k in PROSE or k.startswith("x-"):
            continue
        if changed(bd, b.get(k), h.get(k)):
            bd.nc.append(f"{where}: {k} changed, not compared (read it against step 3)")


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def types(s):
    """(type without null, accepts null); the type is None when the schema does not state one."""
    t = s.get("type")
    names = sorted(t) if isinstance(t, list) else [t]
    null = "null" in names or s.get("nullable") is True
    names = [n for n in names if n != "null"]
    return (names[0] if len(names) == 1 else tuple(names)), null


def values(s):
    return {str(v) for v in s["enum"]} if "enum" in s else {str(s["const"])} if "const" in s else None


def cmp_values(b, h, where, out, direction):
    """Format, default and accepted values. A request may not accept less, a response may not return more."""
    request = direction == "request"

    def hit(breaks, what):
        out.append(("BREAKING" if breaks else "INFO", f"{where}: {what}"))
    bf, hf = b.get("format"), h.get("format")
    if bf != hf:
        hit((bf and hf) or (hf if request else bf), f"format {bf} -> {hf}")
    if b.get("default") != h.get("default"):
        hit("default" in b, f"default {b.get('default')!r} -> {h.get('default')!r}" if "default" in b
            else f"default {h['default']!r} added (does the behavior without the field change?)")
    for k in UPPER + LOWER:
        old, new = (None if v is False or (v == 0 and k in LOWER[2:]) else v for v in (b.get(k), h.get(k)))
        if old != new:
            worse = number(old) and number(new) and (new < old if k in UPPER else new > old)
            narrowed = new is not None and (old is None or worse or not (number(old) and number(new)))
            hit(request and narrowed, f"{k} {old} -> {new}" + (" (accepted values narrowed)" if request and narrowed else ""))
    if b.get("pattern") != h.get("pattern"):
        hit(request and "pattern" in h, f"pattern {b.get('pattern')!r} -> {h.get('pattern')!r}")
    be, he = values(b), values(h)
    if request and he is not None and be is None:
        hit(True, f"enum introduced {sorted(he)} (accepted values narrowed)")
    elif request and he is not None and be - he:
        hit(True, f"enum values removed {sorted(be - he)}")
    elif not request and be is not None and not b.get("x-extensible-enum"):  # what clients were told
        if he is None:
            hit(True, "enum dropped in response (clients may reject unknown values)")
        elif he - be:
            hit(True, f"enum values added in response {sorted(he - be)} (clients may reject unknown values)")


def cmp_schema(base, head, bd, hd, where, out, direction, depth=0, pairs=()):
    if not changed(bd, base, head):
        return
    pair = (json.dumps(base, sort_keys=True), json.dumps(head, sort_keys=True))
    if pair in pairs:
        return  # a recursive schema: this pair is already being compared above
    pairs = pairs + (pair,)
    if depth > 12:
        bd.nc.append(f"{where}: nested deeper than 12 levels, not compared")
        return
    b, h = flat(bd, base), flat(hd, head)
    request = direction == "request"
    leftovers(bd, b, h, SCHEMA, where)
    (bt, bnull), (ht, hnull) = types(b), types(h)
    if bt != ht and bt is not None:
        out.append(("BREAKING", f"{where}: type {bt} -> {ht}"))
        return
    if bt is None and ht is not None and request and not (ht == "object" and "properties" in b):
        out.append(("BREAKING", f"{where}: type introduced {ht} (accepted values narrowed)"))
    if bt is None and bnull != hnull:
        bd.nc.append(f"{where}: null accepted by a schema with no type, not compared (read it against step 3)")
    if bt is not None and bnull != hnull:
        out.append(("BREAKING" if request == bnull else "INFO", f"{where}: null {'accepted' if bnull else 'refused'} -> "
                    f"{'accepted' if hnull else 'refused'}"))
    cmp_values(b, h, where, out, direction)
    bp, br = b.get("properties", {}), set(b.get("required", []))
    hp, hr = h.get("properties", {}), set(h.get("required", []))
    bmore, hmore = (True if s.get("additionalProperties") in (None, {}) else s["additionalProperties"] for s in (b, h))
    for k in bp:
        if k not in hp:
            sev = "BREAKING" if not request or hmore is False else "INFO"
            out.append((sev, f"{where}.{k}: property removed"))
        else:
            cmp_schema(bp[k], hp[k], bd, hd, f"{where}.{k}", out, direction, depth + 1, pairs)
    for k in hp:
        if k not in bp:
            sev = "BREAKING" if (request and k in hr) else "INFO"
            out.append((sev, f"{where}.{k}: property added{' (required)' if k in hr else ''}"))
    if request:
        for k in hr - br:
            if k in bp:
                out.append(("BREAKING", f"{where}.{k}: became required"))
    else:
        for k in br - hr:
            if k in hp:
                out.append(("BREAKING", f"{where}.{k}: no longer guaranteed (removed from required)"))
    if isinstance(bmore, dict) and isinstance(hmore, dict):
        cmp_schema(bmore, hmore, bd, hd, f"{where}{{}}", out, direction, depth + 1, pairs)
    elif bmore != hmore:
        breaks = (hmore is False or bmore is True) if request else (isinstance(bmore, dict) and hmore is True)
        out.append(("BREAKING" if breaks else "INFO", f"{where}: additionalProperties {bmore} -> {hmore}"))
    if "items" in b or "items" in h:
        cmp_schema(b.get("items", {}), h.get("items", {}), bd, hd, f"{where}[]", out, direction, depth + 1, pairs)


def params(doc, path_item, op):
    res = {}
    for p in path_item.get("parameters", []) + op.get("parameters", []):
        p = doc.deref(p)
        res[(p.get("in"), p.get("name"))] = p
    return res


def cmp_media(bd, hd, bholder, hholder, where, out, direction):
    """Every media type is a contract of its own; one the base had and the head dropped breaks the
    clients that send (request) or accept (response) it."""
    bm, hm = (doc.deref(x).get("content") or {} for doc, x in ((bd, bholder), (hd, hholder)))
    for mt in bm:
        if mt not in hm:
            out.append(("BREAKING", f"{where}: media type {mt} removed"))
            continue
        label = where if len(bm) == 1 and len(hm) == 1 else f"{where} {mt}"
        bv, hv = bd.deref(bm[mt]), hd.deref(hm[mt])
        leftovers(bd, bv, hv, {"schema"}, label)
        cmp_schema(bv.get("schema", {}), hv.get("schema", {}), bd, hd, label, out, direction)
    for mt in hm:
        if mt not in bm:
            out.append(("INFO", f"{where}: media type {mt} added"))


def cmp_params(bd, hd, bpar, hpar, w, out, sent):
    """sent: who sends the parameters. "request" is the client; "response" the provider (a webhook),
    where losing a parameter breaks and gaining one does not."""
    client = sent == "request"
    for key in [*hpar, *(k for k in bpar if k not in hpar)]:
        bp, hp = bpar.get(key), hpar.get(key)
        if bp is None:
            need = client and hp.get("required")
            out.append(("BREAKING" if need else "INFO",
                        f"{w}: new {'required' if hp.get('required') else 'optional'} parameter {key[1]} in {key[0]}"))
        elif hp is None:
            out.append(("INFO" if client else "BREAKING", f"{w}: parameter {key[1]} removed"
                        + (" (server must ignore it if sent)" if client else "")))
        else:
            if client and hp.get("required") and not bp.get("required"):
                out.append(("BREAKING", f"{w}: parameter {key[1]} became required"))
            if not client and bp.get("required") and not hp.get("required"):
                out.append(("BREAKING", f"{w}: parameter {key[1]} no longer guaranteed"))
            leftovers(bd, bp, hp, {"in", "name", "required", "schema"}, f"{w} param {key[1]}")
            cmp_schema(bp.get("schema", {}), hp.get("schema", {}), bd, hd, f"{w} param {key[1]}", out, sent)


def cmp_responses(bd, hd, bres, hres, w, out, got):
    for code, br in bres.items():
        if code not in hres:
            out.append(("BREAKING" if str(code).startswith("2") else "INFO", f"{w}: response {code} removed"))
            continue
        br, hr = bd.deref(br), hd.deref(hres[code])
        leftovers(bd, br, hr, {"content", "headers"}, f"{w} {code}")
        cmp_media(bd, hd, br, hr, f"{w} {code}", out, got)
        bheads, hheads = br.get("headers", {}), hr.get("headers", {})
        for name in bheads:
            if name not in hheads:
                out.append(("BREAKING" if got == "response" else "INFO", f"{w} {code}: header {name} removed"))
                continue
            old, new = bd.deref(bheads[name]), hd.deref(hheads[name])
            leftovers(bd, old, new, {"schema", "required"}, f"{w} {code} header {name}")
            was, now = old.get("required") is True, new.get("required") is True
            if was != now and was == (got == "response"):
                out.append(("BREAKING", f"{w} {code}: header {name} "
                            + ("no longer guaranteed" if was else "became required")))
            cmp_schema(old.get("schema", {}), new.get("schema", {}), bd, hd, f"{w} {code} header {name}", out, got)
        for name in hheads:
            if name not in bheads:
                out.append(("INFO", f"{w} {code}: header {name} added"))


def cmp_operation(bd, hd, bitem, hitem, m, w, out, sent, got):
    bop, hop = bitem[m], hitem[m]
    leftovers(bd, bop, hop, {"parameters", "requestBody", "responses", "security", "callbacks"}, w)
    if bop.get("security") != hop.get("security"):
        out.append(("BREAKING", f"{w}: security changed"))
    cmp_params(bd, hd, params(bd, bitem, bop), params(hd, hitem, hop), w, out, sent)
    brb, hrb = bd.deref(bop.get("requestBody")), hd.deref(hop.get("requestBody"))
    if sent == "request" and hrb.get("required") is True and brb.get("required") is not True:
        out.append(("BREAKING", f"{w}: request body became required"))
    if sent == "response" and brb.get("required") is True and hrb.get("required") is not True:
        out.append(("BREAKING", f"{w}: request body no longer guaranteed"))
    leftovers(bd, brb, hrb, {"required", "content"}, f"{w} body")
    cmp_media(bd, hd, brb, hrb, f"{w} body", out, sent)
    cmp_responses(bd, hd, bop.get("responses", {}), hop.get("responses", {}), w, out, got)
    bcall, hcall = bop.get("callbacks", {}), hop.get("callbacks", {})
    for name in bcall:
        if name not in hcall:
            out.append(("BREAKING", f"{w}: callback {name} removed"))
        else:
            cmp_paths(bd, hd, bd.deref(bcall[name]), hd.deref(hcall[name]), f"{w} callback {name} ", out, got, sent)
    out += [("INFO", f"{w}: callback {name} added") for name in hcall if name not in bcall]


def cmp_paths(bd, hd, bpaths, hpaths, prefix, out, sent="request", got="response"):
    """A map of path (or webhook name, or callback URL) to Path Item."""
    for path, bitem in bpaths.items():
        if path.startswith("x-"):
            continue
        if path not in hpaths:
            out.append(("BREAKING", f"{prefix}{path}: path removed"))
            continue
        bitem, hitem = bd.deref(bitem), hd.deref(hpaths[path])  # a Path Item may be a $ref
        leftovers(bd, bitem, hitem, {*METHODS, "parameters"}, prefix + path)
        for m in METHODS:
            w = f"{prefix}{m.upper()} {path}"
            if m in bitem and m not in hitem:
                out.append(("BREAKING", f"{w}: operation removed"))
            elif m in bitem:
                cmp_operation(bd, hd, bitem, hitem, m, w, out, sent, got)
            elif m in hitem:
                out.append(("INFO", f"{w}: operation added"))
    out += [("INFO", f"{prefix}{path}: path added") for path in hpaths if path not in bpaths and not path.startswith("x-")]


def main():
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        b, h = load(sys.argv[1]), load(sys.argv[2])
    except (OSError, ValueError) as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2
    if not isinstance(b, dict) or not isinstance(h, dict):
        print("bad input: both documents must be JSON objects", file=sys.stderr)
        return 2
    try:
        return compare(b, h)
    except (AttributeError, KeyError, RecursionError, TypeError, ValueError) as e:
        print(f"bad input: not a readable OpenAPI 3 document ({e.__class__.__name__}: {e})", file=sys.stderr)
        return 2


def compare(b, h):
    if "swagger" in b or "swagger" in h:
        raise ValueError("Swagger 2.0; convert it to OpenAPI 3 first")
    nc = []
    docs, read = [], []
    for arg, d in ((sys.argv[1], b), (sys.argv[2], h)):
        main_path = pathlib.Path(arg).resolve()
        cache = {main_path: d}
        d = inline_external(d, main_path, main_path.parent, main_path, nc, cache)
        docs.append(d)
        read.append(set(cache) - {main_path})
    for shared in sorted(read[0] & read[1]):
        nc.append(f"base and head read the same file {shared.name}: export each revision to its own "
                  "folder (or diff bundled specs)")
    b, h = docs
    for d in docs:
        d["webhooks"] = {**(d.get("x-webhooks") or {}), **(d.get("webhooks") or {})}  # 3.0 writes x-webhooks
        for k in ("paths", "webhooks"):
            if not isinstance(d.get(k) or {}, dict) or d.get(k) == []:
                raise TypeError(f"{k} is not an object")
    bd, hd = Doc(b, nc), Doc(h, nc)
    bd.dirty = dirty_refs(bd, hd)
    out = []
    if b.get("security") != h.get("security"):
        out.append(("BREAKING", f"global security changed {b.get('security')} -> {h.get('security')}"))
    bpaths, hpaths, bhooks, hhooks = (d.get(k) or {} for k in ("paths", "webhooks") for d in (b, h))
    if not bpaths and not bhooks:
        nc.append("the base has no operation: nothing was compared")
    cmp_paths(bd, hd, bpaths, hpaths, "", out)
    cmp_paths(bd, hd, bhooks, hhooks, "webhook ", out, sent="response", got="request")
    leftovers(bd, b, h, {"openapi", "info", "security", "paths", "webhooks", "components"}, "document")
    bauth, hauth = ((d.get("components") or {}).get("securitySchemes") or {} for d in (b, h))
    leftovers(bd, bauth, {k: v for k, v in hauth.items() if k in bauth}, (), "security scheme")
    breaking = [x for x in out if x[0] == "BREAKING"]
    for sev, msg in sorted(out):
        print(f"{sev}: {msg}")
    gaps = sorted(set(nc))
    for g in gaps:
        print(f"not covered: {g}")
    print(f"openapi_diff: {len(breaking)} breaking, {len(out) - len(breaking)} info, {len(gaps)} not covered")
    return 1 if breaking or gaps else 0


if __name__ == "__main__":
    sys.exit(main())
