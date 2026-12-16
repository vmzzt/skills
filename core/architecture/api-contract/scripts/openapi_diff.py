#!/usr/bin/env python3
"""Breaking-change diff between two OpenAPI 3.x documents in JSON (stdlib only).

Usage: openapi_diff.py BASE.json HEAD.json
YAML: convert first (the profile tool), or install PyYAML: .yaml/.yml are loaded if PyYAML exists.
Detects (BREAKING): removed path or operation; removed response status (2xx); new required parameter;
parameter made required; removed or retyped response property; property newly required in request
body; removed enum value in request; added enum value in response (unless x-extensible-enum true);
changed security requirements; request body made required; a media type of a body or response removed
(each media type is compared on its own schema). Reports additive changes as INFO.
Resolves local $ref (#/components/...) and $ref to a file in the folder of the document or below
(`./payload.json`, `schemas/a.yaml#/Pet`). A $ref it cannot read (missing file or pointer, URL,
absolute path, a path that leaves the folder), a loop of $ref with no schema, a changed oneOf, anyOf
or not, and a file that base and head both read (each revision needs its own folder) are printed
`not covered` and never count as clean. A Path Item may be a $ref.
Exit 1 on any BREAKING or not covered, 0 otherwise, 2 on bad input.
"""
if __name__ == "__main__" and __import__("sys").argv[1:2] in (["-h"], ["--help"]):
    print(__doc__)
    raise SystemExit(0)
import json
import pathlib
import sys

METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")


def load(p):
    path = pathlib.Path(p)
    text = path.read_text(encoding="utf-8")
    if path.suffix in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore
        except ImportError:
            raise ValueError(f"{p}: YAML needs PyYAML; convert to JSON first")
        return yaml.safe_load(text)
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
    target, _, ptr = ref.partition("#")
    if not target and here == main:
        return node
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
        return node or {}


def schema_props(doc, s):
    s = doc.deref(s)
    props, req = {}, set(s.get("required", []))
    for sub in s.get("allOf", []):
        p2, r2 = schema_props(doc, sub)
        props.update(p2)
        req |= r2
    for k, v in s.get("properties", {}).items():
        props[k] = v
    return props, req


def stype(doc, s):
    s = doc.deref(s)
    t = s.get("type")
    return tuple(sorted(t)) if isinstance(t, list) else t


def cmp_schema(base, head, bd, hd, where, out, direction, depth=0, pairs=()):
    pair = (base.get("$ref") if isinstance(base, dict) else None, head.get("$ref") if isinstance(head, dict) else None)
    if pair != (None, None):
        if pair in pairs:
            return  # a recursive schema: this pair is already being compared above
        pairs = pairs + (pair,)
    if depth > 12:
        bd.nc.append(f"{where}: nested deeper than 12 levels, not compared")
        return
    b, h = bd.deref(base), hd.deref(head)
    for key in ("oneOf", "anyOf", "not"):
        if json.dumps(b.get(key), sort_keys=True) != json.dumps(h.get(key), sort_keys=True):
            bd.nc.append(f"{where}: {key} changed, not compared (use the profile contract tool)")
    if stype(bd, b) != stype(hd, h) and stype(bd, b) is not None:
        out.append(("BREAKING", f"{where}: type {stype(bd, b)} -> {stype(hd, h)}"))
        return
    be, he = set(map(str, b.get("enum", []))), set(map(str, h.get("enum", [])))
    if be or he:
        if direction == "request" and be - he:
            out.append(("BREAKING", f"{where}: enum values removed {sorted(be - he)}"))
        if direction == "response" and he - be and not h.get("x-extensible-enum"):
            out.append(("BREAKING", f"{where}: enum values added in response {sorted(he - be)} (clients may reject unknown values)"))
    bp, br = schema_props(bd, b)
    hp, hr = schema_props(hd, h)
    for k in bp:
        if k not in hp:
            sev = "BREAKING" if direction == "response" else "INFO"
            out.append((sev, f"{where}.{k}: property removed"))
        else:
            cmp_schema(bp[k], hp[k], bd, hd, f"{where}.{k}", out, direction, depth + 1, pairs)
    for k in hp:
        if k not in bp:
            sev = "BREAKING" if (direction == "request" and k in hr) else "INFO"
            out.append((sev, f"{where}.{k}: property added{' (required)' if k in hr else ''}"))
    if direction == "request":
        for k in hr - br:
            if k in bp:
                out.append(("BREAKING", f"{where}.{k}: became required"))
    if direction == "response":
        for k in br - hr:
            if k in hp:
                out.append(("BREAKING", f"{where}.{k}: no longer guaranteed (removed from required)"))
    if "items" in b or "items" in h:
        cmp_schema(b.get("items", {}), h.get("items", {}), bd, hd, f"{where}[]", out, direction, depth + 1, pairs)


def params(doc, path_item, op):
    res = {}
    for p in path_item.get("parameters", []) + op.get("parameters", []):
        p = doc.deref(p)
        res[(p.get("in"), p.get("name"))] = p
    return res


def media_schemas(doc, content_holder):
    """{media type: schema} of a body or response: every media type is a contract of its own."""
    c = doc.deref(content_holder).get("content", {}) or {}
    return {mt: (doc.deref(v) if isinstance(v, dict) else {}).get("schema", {}) for mt, v in c.items()}


def cmp_media(bd, hd, bholder, hholder, where, out, direction):
    """Compare the schema of each media type; a media type the base had and the head dropped breaks
    the clients that send (request) or accept (response) it."""
    bm, hm = media_schemas(bd, bholder), media_schemas(hd, hholder)
    for mt, bs in bm.items():
        if mt not in hm:
            out.append(("BREAKING", f"{where}: media type {mt} removed"))
            continue
        label = where if len(bm) == 1 and len(hm) == 1 else f"{where} {mt}"
        cmp_schema(bs, hm[mt], bd, hd, label, out, direction)
    for mt in hm:
        if mt not in bm:
            out.append(("INFO", f"{where}: media type {mt} added"))


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    try:
        b, h = load(sys.argv[1]), load(sys.argv[2])
    except (OSError, ValueError) as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2
    if not isinstance(b, dict) or not isinstance(h, dict):
        print("bad input: both documents must be JSON objects", file=sys.stderr)
        return 2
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
    bd, hd = Doc(b, nc), Doc(h, nc)
    out = []
    if b.get("security") != h.get("security"):
        out.append(("BREAKING", f"global security changed {b.get('security')} -> {h.get('security')}"))
    bpaths, hpaths = b.get("paths", {}), h.get("paths", {})
    for path, bitem in bpaths.items():
        hitem = hpaths.get(path)
        if hitem is None:
            out.append(("BREAKING", f"{path}: path removed"))
            continue
        bitem, hitem = bd.deref(bitem), hd.deref(hitem)  # a Path Item may be a $ref
        for m in METHODS:
            if m not in bitem:
                continue
            w = f"{m.upper()} {path}"
            if m not in hitem:
                out.append(("BREAKING", f"{w}: operation removed"))
                continue
            bop, hop = bitem[m], hitem[m]
            if bop.get("security") != hop.get("security"):
                out.append(("BREAKING", f"{w}: security changed"))
            bpar, hpar = params(bd, bitem, bop), params(hd, hitem, hop)
            for key, hp in hpar.items():
                bp = bpar.get(key)
                if bp is None and hp.get("required"):
                    out.append(("BREAKING", f"{w}: new required parameter {key[1]} in {key[0]}"))
                elif bp is None:
                    out.append(("INFO", f"{w}: new optional parameter {key[1]}"))
                elif hp.get("required") and not bp.get("required"):
                    out.append(("BREAKING", f"{w}: parameter {key[1]} became required"))
                if bp is not None:
                    cmp_schema(bp.get("schema", {}), hp.get("schema", {}), bd, hd, f"{w} param {key[1]}", out, "request")
            for key in bpar:
                if key not in hpar:
                    out.append(("INFO", f"{w}: parameter {key[1]} removed (server must ignore it if sent)"))
            if "requestBody" in bop or "requestBody" in hop:
                hrb = hd.deref(hop.get("requestBody", {}))
                brb = bd.deref(bop.get("requestBody", {}))
                if hrb.get("required") is True and brb.get("required") is not True:
                    out.append(("BREAKING", f"{w}: request body became required"))
                cmp_media(bd, hd, bop.get("requestBody", {}), hop.get("requestBody", {}), f"{w} body", out, "request")
            bres, hres = bop.get("responses", {}), hop.get("responses", {})
            for code, br in bres.items():
                if code not in hres:
                    sev = "BREAKING" if str(code).startswith("2") else "INFO"
                    out.append((sev, f"{w}: response {code} removed"))
                    continue
                cmp_media(bd, hd, br, hres[code], f"{w} {code}", out, "response")
    for path in hpaths:
        if path not in bpaths:
            out.append(("INFO", f"{path}: path added"))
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
