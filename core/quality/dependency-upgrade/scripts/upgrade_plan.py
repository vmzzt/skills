#!/usr/bin/env python3
"""Classify outdated dependencies by semver jump and print the upgrade batches.

Inputs (one of):
  --npm FILE    output of `npm outdated --json` (or `pnpm outdated --format json`)
  --pip FILE    output of `pip list --outdated --format=json`
  --list FILE   one package per line: `<name> <current> <target>` (# comments allowed)
Options:
  --to latest|wanted   npm target column (default latest)
  --first NAME         repeatable; put these majors first (runtime, framework, security fix)
  --json               machine output

Rules: patch = same major.minor; minor = same major; major = major changed. Below 1.0.0 a minor
change counts as major and a patch change as minor (semver allows breaking changes in 0.x). Order
follows semver 2.0 precedence (1.2.3-rc.1 is older than 1.2.3; build metadata does not order); a
move from or to a pre-release counts as major. --pip versions follow PEP 440 (2.0, 2024.1, 1.0rc1,
1.0.post1, 1.0.dev1; release padded to three numbers; a post release is a patch; a pre-release or dev
release involved, or an epoch change (2!1.0 to 3!1.0), counts as major; a local label (+local) goes
to "manual"). A version that does not parse in its ecosystem goes to the
"manual" list (decide by hand), never into a batch. npm lists one entry per workspace that uses a
package: each version in use is planned. An npm package with no current version is not installed: it goes
to "manual"; when none is installed, the list says nothing and the input is refused.
Batches: 1) every patch, 2) every minor, then one batch per major (names from --first go first).
Exit 0 with a plan, 1 when nothing is outdated, 2 on bad input.
"""
import argparse
import json
import re
import sys


class Once(argparse.Action):
    """An option given twice is a usage error, never a silent "the last one wins"."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, "_seen_" + self.dest, False):
            parser.error(f"{option_string} given more than once; pass one value")
        if isinstance(values, float) and (values != values or values in (float("inf"), float("-inf"))):
            parser.error(f"{option_string} must be a finite number, got {values}")
        setattr(namespace, "_seen_" + self.dest, True)
        setattr(namespace, self.dest, values)


class OnceParser(argparse.ArgumentParser):
    """ArgumentParser whose value options (action store) each accept one occurrence."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)

SEMVER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")


def parse(v):
    """(major, minor, patch, pre-release identifiers or None); build metadata never orders (semver 10)."""
    m = SEMVER.match(str(v).strip())
    if not m:
        return None
    pre = m.group(4)
    return tuple(int(x) for x in m.groups()[:3]) + (tuple(pre.split(".")) if pre else None,)


def precedence(v):
    """Sort key of semver 2.0 item 11: a pre-release is lower than its release; numeric identifiers
    compare as numbers and are lower than alphanumeric ones; a shorter list is lower when equal so far."""
    pre = v[3]
    ids = () if pre is None else tuple((0, int(x), "") if x.isdigit() else (1, 0, x) for x in pre)
    return v[:3] + ((1,) if pre is None else (0,) + ids)


PY_VERSION_RE = re.compile(r"^v?(?:(\d+)!)?(\d+(?:\.\d+)*)(?:[-_.]?(a|alpha|b|beta|c|rc|pre|preview)[-_.]?(\d*))?"
                    r"(?:(?:[-_.]?(?:post|rev|r)[-_.]?(\d*))|-(\d+))?(?:[-_.]?dev[-_.]?(\d*))?(?:\+([a-z0-9._]+))?$", re.I)
PRE = {"a": 0, "alpha": 0, "b": 1, "beta": 1, "c": 2, "rc": 2, "pre": 2, "preview": 2}


def parse_pep440(v):
    """(major, minor, micro, pre-or-dev marker or None, sort key) of a PEP 440 version, or None."""
    m = PY_VERSION_RE.match(str(v).strip())
    if not m:
        return None
    epoch, rel, pl, pn, post1, post2, dev, local = m.groups()
    release = [int(x) for x in rel.split(".")]
    trimmed = list(release)
    while len(trimmed) > 1 and trimmed[-1] == 0:
        trimmed.pop()
    post = post1 if post1 is not None else post2
    inf = float("inf")
    pre_key = (PRE[pl.lower()], int(pn or 0)) if pl else ((-inf, 0) if dev is not None and post is None else (inf, 0))
    key = (int(epoch or 0), tuple(trimmed), pre_key, int(post or 0) if post is not None else -inf,
           int(dev or 0) if dev is not None else inf)
    three = (release + [0, 0, 0])[:3]
    marker = ("pre",) if pl or dev is not None else None
    return (three[0], three[1], three[2], marker, key, local or "")


def kind(cur, tgt, eco="semver"):
    if eco == "pip":
        a, b = parse_pep440(cur), parse_pep440(tgt)
        if a is None or b is None:
            return "manual", "version is not PEP 440: decide by hand, never batched"
        if a[5] or b[5]:
            if a[5] != b[5] or a[4] != b[4]:
                return "manual", "local version label (+...): a build of its own publisher, decide by hand"
            return None, "not newer"
        if b[4] <= a[4]:
            return None, "not newer"
        if a[4][0] != b[4][0]:
            return "major", "epoch change: the version scheme restarts, read the changelog"
        if a[3] is not None or b[3] is not None:
            return "major", "pre-release or dev involved: no compatibility promise, read the changelog"
        if a[:3] == b[:3]:
            if a[4][1] == b[4][1] and a[4][3] != b[4][3]:
                return "patch", "post release"
            return "patch", "release segment after the micro number"
        a, b = a[:3] + (None,), b[:3] + (None,)
        return kind_of_release(a, b)
    a, b = parse(cur), parse(tgt)
    if a is None or b is None:
        return "manual", "version is not X.Y.Z: decide by hand, never batched"
    if precedence(b) <= precedence(a):
        return None, "not newer"
    if a[3] is not None or b[3] is not None:
        return "major", "pre-release involved: no compatibility promise (semver 9), read the changelog"
    return kind_of_release(a, b)


def kind_of_release(a, b):
    if a[0] == 0 and b[0] == 0:
        if a[1] != b[1]:
            return "major", "0.x minor change (breaking allowed by semver)"
        return "minor", "0.x patch change"
    if a[0] != b[0]:
        return "major", ""
    if a[1] != b[1]:
        return "minor", ""
    return "patch", ""


def load(a):
    items = []
    if a.npm:
        data = json.load(open(a.npm, encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("npm outdated JSON must be an object")
        for name, info in data.items():
            entries = info if isinstance(info, list) else [info]   # a list: one entry per workspace
            if not entries or not all(isinstance(e, dict) for e in entries):
                raise ValueError(f"{name}: expected an object or a list of objects")
            users = {}                                   # (current, target) -> the workspaces that use it
            for e in entries:
                users.setdefault((e.get("current"), e.get(a.to)), set()).add(str(e.get("dependent") or ""))
            for (cur, tgt), by in sorted(users.items(), key=lambda u: str(u[0])):
                items.append((name, cur, tgt, "used by " + ", ".join(sorted(by - {""})) if len(entries) > 1 and by - {""} else ""))
        if items and all(tgt and not cur for _, cur, tgt, _ in items):
            raise ValueError("no package has a current version: run the install, then list again")
    elif a.pip:
        data = json.load(open(a.pip, encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError("pip outdated JSON must be a list")
        for info in data:
            items.append((info["name"], info["version"], info["latest_version"]))
    else:
        for n, line in enumerate(open(a.list, encoding="utf-8"), 1):
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) != 3:
                raise ValueError(f"line {n}: expected '<name> <current> <target>'")
            items.append(tuple(parts))
    for name, cur, tgt, *_ in items:
        if not tgt or not (cur or a.npm):
            raise ValueError(f"{name}: missing current or target version")
    return items


def plan(items, first, eco="semver"):
    rows, skipped, manual = [], [], []
    for name, cur, tgt, *by in items:
        k, note = kind(cur, tgt, eco) if cur else ("manual", "not installed here: run the install and list again; "
                                                   "an optional package of another platform stays out")
        note = "; ".join(filter(None, [note, *by]))
        if k is None:
            skipped.append({"name": name, "current": cur, "target": tgt, "note": note})
            continue
        if k == "manual":
            manual.append({"name": name, "current": cur, "target": tgt, "note": note})
            continue
        rows.append({"name": name, "current": cur, "target": tgt, "kind": k, "note": note})
    batches = []
    for k in ("patch", "minor"):
        group = sorted((r for r in rows if r["kind"] == k), key=lambda r: r["name"])
        if group:
            batches.append({"batch": len(batches) + 1, "kind": k, "packages": group})
    majors = [r for r in rows if r["kind"] == "major"]
    majors.sort(key=lambda r: (r["name"] not in first, first.index(r["name"]) if r["name"] in first else 0, r["name"]))
    for r in majors:
        batches.append({"batch": len(batches) + 1, "kind": "major", "packages": [r]})
    return batches, skipped, manual


def main(argv=None):
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--npm")
    src.add_argument("--pip")
    src.add_argument("--list")
    ap.add_argument("--to", choices=["latest", "wanted"], default="latest")
    ap.add_argument("--first", action="append", default=[])
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        items = load(a)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2
    batches, skipped, manual = plan(items, a.first, "pip" if a.pip else "semver")
    if a.json:
        json.dump({"batches": batches, "skipped": skipped, "manual": manual}, sys.stdout, indent=2)
        print()
        return 0 if batches else 1
    for m in manual:
        print(f"manual {m['name']}: {m['current'] or 'none'} -> {m['target']} ({m['note']})")
    if not batches:
        print("nothing to upgrade" + (" in batches" if manual else ""))
        return 1
    for b in batches:
        print(f"batch {b['batch']}: {b['kind']} ({len(b['packages'])})")
        for r in b["packages"]:
            note = f"  [{r['note']}]" if r["note"] else ""
            print(f"  {r['name']:30s} {r['current']} -> {r['target']}{note}")
    for s in skipped:
        print(f"skipped {s['name']}: {s['current']} -> {s['target']} ({s['note']})")
    majors = sum(b["kind"] == "major" for b in batches)
    print(f"{len(batches)} batches; {majors} major upgrade(s): read release notes and map usages before each")
    return 0


if __name__ == "__main__":
    sys.exit(main())
