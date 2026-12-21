#!/usr/bin/env python3
"""Check the feature map of a product against a client-sim packet and its evidence.

Usage: check_feature_map.py --map <dir> --packet <dir> --evidence <dir> (--touched id,id | --all)

The map (references/feature-map.md) is a folder: README.md (index, one `- [id](id.md)` line per feature)
and one `<id>.md` per feature with the sections Sub-features, How to reach it, How to drive it (with a
`Proof:` line) and Gotchas. The packet journeys name the entries they cover in a top-level `features`
list; the packet `features.txt` lists each touched entry as `id: words of a user`. The evidence folder
holds `<id>/` with at least one screenshot or video per touched entry.
Exit 0 when clean, 1 with one line per problem, 2 on a usage error.
"""
import argparse
import json
import os
import re
import sys

SECTIONS = ["Sub-features", "How to reach it", "How to drive it", "Gotchas"]
PROOF_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".webm", ".mp4", ".mov"}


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


def usage(msg):
    print(f"check_feature_map: {msg}", file=sys.stderr)
    return 2


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def section_bodies(text):
    parts = re.split(r"^## +(.+?) *$", text, flags=re.M)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--map", required=True)
    p.add_argument("--packet", required=True)
    p.add_argument("--evidence", required=True)
    p.add_argument("--touched")
    p.add_argument("--all", action="store_true")
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if bool(a.touched) == a.all:
        return usage("give exactly one of --touched or --all")
    for d in (a.map, a.packet):
        if not os.path.isdir(d):
            return usage(f"not a folder: {d}")
    try:
        files = sorted(f for f in os.listdir(a.map) if f.endswith(".md") and f != "README.md")
        index = read(os.path.join(a.map, "README.md")) if os.path.exists(os.path.join(a.map, "README.md")) else None
    except OSError as e:
        return usage(f"cannot read {a.map}: {e.strerror or e}")
    problems = []
    ids = [f[:-3] for f in files]
    if not ids:
        return usage(f"{a.map} holds no feature file")
    if index is None:
        problems.append("map: README.md (the index) is missing")
    else:
        for i in ids:
            if f"({i}.md)" not in index:
                problems.append(f"map: {i} is not in README.md")
    for f in files:
        try:
            bodies = section_bodies(read(os.path.join(a.map, f)))
        except OSError as e:
            return usage(f"cannot read {f}: {e.strerror or e}")
        for s in SECTIONS:
            if s not in bodies or not bodies[s].strip():
                problems.append(f"map: {f} has no filled section '{s}'")
        if "How to drive it" in bodies and not re.search(r"^Proof:\s*\S", bodies["How to drive it"], re.M):
            problems.append(f"map: {f} has no 'Proof:' line (the end state that proves the feature)")
    touched = ids if a.all else [x.strip() for x in a.touched.split(",") if x.strip()]
    for t in touched:
        if t not in ids:
            return usage(f"touched entry {t!r} is not in the map")
    covered = set()
    jdir = os.path.join(a.packet, "journeys")
    try:
        jfiles = sorted(os.listdir(jdir))
    except OSError as e:
        return usage(f"cannot read {jdir}: {e.strerror or e}")
    for jf in jfiles:
        try:
            j = json.loads(read(os.path.join(jdir, jf)))
        except (OSError, ValueError) as e:
            return usage(f"cannot read journey {jf}: {e}")
        for ft in (j.get("features") or []) if isinstance(j, dict) else []:
            if ft not in ids:
                problems.append(f"journeys/{jf}: names '{ft}', which is not in the map")
            covered.add(ft)
    listed = set()
    ftxt = os.path.join(a.packet, "features.txt")
    if os.path.exists(ftxt):
        for line in read(ftxt).splitlines():
            if ":" in line:
                listed.add(line.split(":", 1)[0].strip())
    for t in touched:
        if t not in covered:
            problems.append(f"{t}: no journey covers it (add it to `features` of a journey)")
        if t not in listed:
            problems.append(f"{t}: missing from the packet features.txt")
        d = os.path.join(a.evidence, t)
        has = os.path.isdir(d) and any(os.path.splitext(f)[1].lower() in PROOF_EXT for f in os.listdir(d))
        if not has:
            problems.append(f"{t}: no screenshot or video in {d}")
    for line in problems:
        print(line)
    if problems:
        return 1
    print(f"feature map ok: {len(touched)} entry(ies) covered with proof")
    return 0


if __name__ == "__main__":
    sys.exit(main())
