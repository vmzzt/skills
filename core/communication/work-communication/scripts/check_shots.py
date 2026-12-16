#!/usr/bin/env python3
"""Check that before and after screenshots are real captures of the same screen in the same state.

Reads the manifest that scripts/shot.mjs writes (<dir>/shots.json) and, for each --pair BEFORE:AFTER
(capture names), proves:
  untracked   every PNG in the folder is in the manifest (an image made elsewhere is refused)
  edited      the file sha256 equals the sha256 recorded at capture (no edit after the shot)
  size        the PNG size matches the viewport times the scale (full page: the width only)
  viewport    both sides have the same width, height, scale and full-page flag
  state       both sides ran the same steps file (same sha256) on the same path and query
  theme       both sides have every theme of --themes (default light,dark)
  build       each side names the build it came from (shot.mjs --build) and the two builds differ:
              the same capture, one file under two entries, identical bytes, or two captures of one
              build never prove a before and an after
Then prints the Markdown table for the PR body: one row per theme, before and after side by side.

Usage:
  check_shots.py <dir> --pair before:after [--pair ...] [--themes light,dark] [--base-url URL] [--json]
--base-url turns file names into links (the place where the images are attached).
Exit: 0 every check passed; 1 a check failed; 2 usage error.
"""
import argparse
import hashlib
import json
import os
import struct
import sys
from urllib.parse import urlsplit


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


def fail(msg):
    print(f"check_shots: {msg}", file=sys.stderr)
    sys.exit(2)


def png_size(path):
    with open(path, "rb") as fh:
        head = fh.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", head[16:24])


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def state_key(e):
    u = urlsplit(str(e.get("url", "")))
    return (u.path or "/", u.query, e.get("stepsSha256"))


def check(folder, pairs, themes):
    path = os.path.join(folder, "shots.json")
    try:
        manifest = json.load(open(path, encoding="utf-8"))
    except OSError as e:
        fail(f"cannot read {path}: {e.strerror}")
    except ValueError:
        fail(f"{path} is not valid JSON")
    if not isinstance(manifest, list) or not all(isinstance(m, dict) and "file" in m for m in manifest):
        fail(f"{path} must be a list of capture entries with 'file'")
    by = {(m.get("name"), m.get("theme")): m for m in manifest}
    problems = []
    known = {m["file"] for m in manifest}
    for f in sorted(os.listdir(folder)):
        if f.lower().endswith(".png") and f not in known and not f.startswith("board-"):
            problems.append(("untracked", f"{f} is not in shots.json; capture it with shot.mjs"))
    for m in manifest:
        p = os.path.join(folder, m["file"])
        if not os.path.isfile(p):
            problems.append(("edited", f"{m['file']} is in shots.json but missing"))
            continue
        if sha256(p) != m.get("sha256"):
            problems.append(("edited", f"{m['file']} changed after capture (sha256 differs)"))
        size = png_size(p)
        scale = m.get("scale", 1) or 1
        want_w, want_h = round(m.get("width", 0) * scale), round(m.get("height", 0) * scale)
        if size is None:
            problems.append(("size", f"{m['file']} is not a PNG"))
        elif size[0] != want_w or (not m.get("fullPage") and size[1] != want_h):
            problems.append(("size", f"{m['file']} is {size[0]}x{size[1]}, viewport says {want_w}x{want_h}: "
                                     "a crop or a resized image"))
    rows = []
    for before, after in pairs:
        for theme in themes:
            a, b = by.get((before, theme)), by.get((after, theme))
            if not a or not b:
                missing = [n for n, e in ((before, a), (after, b)) if not e]
                problems.append(("theme", f"no {theme} capture for {', '.join(missing)}"))
                continue
            for k in ("width", "height", "scale", "fullPage"):
                if a.get(k) != b.get(k):
                    problems.append(("viewport", f"{before}/{after} {theme}: {k} {a.get(k)} vs {b.get(k)}"))
            ba, bb = (str(e.get("build") or "").strip() for e in (a, b))
            if before == after or a is b:
                problems.append(("build", f"{before}/{after} {theme}: the same capture on both sides"))
            elif a.get("file") == b.get("file") or a.get("sha256") == b.get("sha256"):
                problems.append(("build", f"{before}/{after} {theme}: the same image on both sides "
                                          "(one file or identical bytes); capture each build"))
            elif not ba or not bb:
                problems.append(("build", f"{before}/{after} {theme}: a capture without build; "
                                          "capture again with shot.mjs --build <commit>"))
            elif ba == bb:
                problems.append(("build", f"{before}/{after} {theme}: both sides come from build {ba}"))
            if state_key(a) != state_key(b):
                problems.append(("state", f"{before}/{after} {theme}: different path, query or steps file"))
            rows.append((f"{before} / {after}", theme, a["file"], b["file"]))
    return problems, rows


def main(argv=None):
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="folder with shots.json and the PNG files")
    ap.add_argument("--pair", action="append", required=True, help="BEFORE:AFTER capture names")
    ap.add_argument("--themes", default="light,dark")
    ap.add_argument("--base-url", default="", help="prefix that turns a file name into a link")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.folder):
        fail(f"{a.folder} is not a folder")
    pairs = []
    for p in a.pair:
        if p.count(":") != 1 or not all(p.split(":")):
            fail(f"--pair takes BEFORE:AFTER (got {p})")
        pairs.append(tuple(p.split(":")))
    themes = [t.strip() for t in a.themes.split(",") if t.strip()]
    if not themes or any(t not in ("light", "dark") for t in themes):
        fail("--themes takes light, dark or light,dark")
    problems, rows = check(a.folder, pairs, themes)
    if a.json:
        print(json.dumps({"problems": [{"rule": r, "message": m} for r, m in problems],
                          "rows": [dict(zip(("pair", "theme", "before", "after"), r)) for r in rows]}, indent=2))
    else:
        for rule, msg in problems:
            print(f"error {rule}: {msg}")
        if not problems:
            link = (lambda f: f"![{f}]({a.base_url.rstrip('/')}/{f})") if a.base_url else (lambda f: f"`{f}`")
            print("| Screen and theme | Before | After |\n|---|---|---|")
            for pair, theme, fb, fa in rows:
                print(f"| {pair}, {theme} | {link(fb)} | {link(fa)} |")
        print(f"check_shots: {len(rows)} pairs, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
