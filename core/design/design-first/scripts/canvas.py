#!/usr/bin/env python3
"""Annotated design canvas (design-first): check, digest and render a canvas folder.

A canvas folder holds (format and example: references/canvas.md, templates/canvas/):
  canvas.json   the board: {"pages": [{"id", "name", "kind"}],
                            "artboards": [{"file", "x", "y", "w", "h", "title", "page"}],
                            "annotations": [{"id", "x", "y", "w", "text", "kind", "page", "for"}]}
  spec.json     what the board promises the code: screens (state table), components, tokens and
                contrast pairs, copy deck, data fields and their source, flow, handoff
  *.html        one file per artboard; shared CSS and scripts they load (tokens.css, canvas.js)

Page kinds: screens, flow, tokens, components, handoff (all required); presentation and changes
(optional). The kind is the page's "kind", else its id when the id is a kind.

check  every artboard has a page that exists and a title; every screen of spec.json has an artboard per
       mandatory state (or "n/a: <reason>"), the default state at every viewport, and a "before"
       artboard showing a before-*.png when it changes an existing screen; every component has an
       artboard with a data-state marker per state it shows, and redlines when it is key; every
       artboard has a note beside it, and each note kind has its required fields filled; components,
       tokens, data fields and copy keys named in notes exist in spec.json; every visible string of a
       screen artboard comes from the copy deck (data-copy) or is data (data-field); every var(--x)
       is a token of the sheet and every declared value equals the sheet; no literal color outside a
       token declaration; contrast pairs pass per theme; flow edges join artboards of the flow page;
       handoff names the route and file of each screen. Prints the coverage matrices.
       --final (at approval) also fails on an open question note and on an index.html that is missing or
       is not the render of the current files (a warning without --final).
digest the sha256 of the canvas folder: the same as `panel.py --digest <dir>/canvas.json`.
tokens writes <dir>/tokens.css from spec.json tokens (the first theme in :root, every other theme in
       [data-theme="<name>"]); never edit tokens.css by hand.
render writes <dir>/index.html, a self-contained viewer (pages, artboards, notes, flow arrows, theme and
       redline toggles, copy deck, coverage), served from 127.0.0.1 or as a private artifact.

Usage:
  canvas.py check <dir> [--final] [--matrix OUT.md] [--first-page-default]
  canvas.py digest <dir>
  canvas.py tokens <dir>
  canvas.py render <dir>
--first-page-default: a platform export that leaves "page" out on the first page; the missing page is
read as the first page. Without it a missing page is an error.
Exit 0 ok, 1 a gap, 2 usage error (folder, JSON). Standard library only. No network.
"""
from __future__ import annotations

import argparse
import html
import importlib.util
import json
import os
import re
import sys
from html.parser import HTMLParser

PAGE_KINDS = ("screens", "flow", "tokens", "components", "handoff", "presentation", "changes")
REQUIRED_PAGES = ("screens", "flow", "tokens", "components", "handoff")
SCREEN_STATES = ("default", "empty", "loading", "partial", "error", "success", "permission-denied",
                 "long-text", "offline", "destructive-confirm")
COMPONENT_STATES = ("default", "hover", "focus", "active", "disabled", "loading", "error")
TOKEN_GROUPS = ("color", "type", "space", "radius", "elevation", "motion")
TITLE_KINDS = ("title", "title1", "title2")
NOTE_FIELDS = {
    "screen": ("purpose", "goal", "entry"),
    "change": ("before", "after", "why"),
    "implementation": ("component", "props", "tokens", "data", "validation", "format", "i18n"),
    "state": ("trigger", "copy", "recovery"),
    "interaction": ("hover", "focus", "keyboard", "target", "transition"),
    "accessibility": ("contrast", "labels", "focus order"),
    "acceptance": ("given", "when", "then", "test"),
    "question": ("question", "owner", "due"),
    "note": (),
}
PLACEHOLDER = {"", "tbd", "todo", "?", "n/a", "na", "-", "...", "none", "x"}
GAP = 200  # px between an artboard and a note beside it
TEXT_ATTRS = ("aria-label", "placeholder", "alt", "title")
SKIP_TEXT = {"head", "script", "style", "title", "template", "noscript"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
LETTER = re.compile(r"[^\W\d_]")
VAR_USE = re.compile(r"var\(\s*(--[\w-]+)")
DECL = re.compile(r"(?<![\w-])(--[\w-]+|[a-zA-Z-]+)\s*:\s*([^;{}]+)")
LITERAL_COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?|oklch|oklab|lab|lch|hwb|color)\(")
# CSS named colors (CSS Color 4): a literal like any hex. Keywords (transparent, currentColor, inherit)
# and system colors (Canvas, CanvasText) are not in the list.
NAMED_COLORS = frozenset("""aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue
blueviolet brown burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue
darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid
darkred darksalmon darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink
deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold
goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki lavender lavenderblush
lawngreen lemonchiffon lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey
lightpink lightsalmon lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow lime
limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen
mediumslateblue mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin
navajowhite navy oldlace olive olivedrab orange orangered orchid palegoldenrod palegreen paleturquoise
palevioletred papayawhip peachpuff peru pink plum powderblue purple rebeccapurple red rosybrown royalblue
saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue slateblue slategray slategrey snow
springgreen steelblue tan teal thistle tomato turquoise violet wheat white whitesmoke yellow yellowgreen""".split())
NO_COLOR_PROPS = {"font-family", "font", "content", "animation-name", "animation", "transition-property",
                  "grid-template-areas", "grid-area", "counter-reset", "counter-increment", "list-style-type"}
# contrast floors of WCAG 2.2: text 4.5 (1.4.3); large text and non-text (focus ring, control border) 3 (1.4.11)
MIN_LABELS = {"aa": 4.5, "aaa": 7.0, "aa-large": 3.0, "aaa-large": 4.5}
HEX = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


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


def die(msg):
    print(f"canvas.py: {msg}", file=sys.stderr)
    sys.exit(2)


def literal_color(prop, value):
    """True when a declaration value holds a color literal: hex, a color function or a named color."""
    if LITERAL_COLOR.search(value):
        return True
    if prop.lower() in NO_COLOR_PROPS:
        return False
    bare = re.sub(r"\"[^\"]*\"|'[^']*'|url\([^)]*\)|var\([^)]*\)", " ", value)
    return any(w in NAMED_COLORS for w in re.findall(r"(?<![\w-])[a-z]+(?![\w-])", bare.lower()))


def field_text(node):
    """Visible text of a data-field element, a <br> read as a space."""
    out = []
    for c in node.children:
        if isinstance(c, str):
            out.append(c)
        elif c.tag == "br":
            out.append(" ")
        elif c.tag not in SKIP_TEXT:
            out.append(field_text(c))
    return "".join(out)


def norm(s):
    return " ".join(str(s).split())


# ---- HTML ---------------------------------------------------------------------------------------

class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.children, self.parent = tag, attrs, [], parent


class Tree(HTMLParser):
    """A small DOM: enough to know which element a text belongs to."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None)
        self.cur = self.root
        self.styles, self.links, self.imgs, self.scripts = [], [], [], []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        n = Node(tag, a, self.cur)
        self.cur.children.append(n)
        if tag == "link" and "stylesheet" in a.get("rel", "").lower():
            self.links.append(a.get("href", ""))
        if tag == "img":
            self.imgs.append(a.get("src", ""))
        if tag == "script" and a.get("src"):
            self.scripts.append(a["src"])
        if "style" in a:
            self.styles.append(("{" + a["style"] + "}", True))
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.cur = self.cur.parent

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data):
        if self.cur.tag == "style":
            self.styles.append((data, False))
        self.cur.children.append(data)


def parse_html(text):
    t = Tree()
    t.feed(text)
    t.close()
    return t


def walk(node):
    yield node
    for c in node.children:
        if isinstance(c, Node):
            yield from walk(c)


def in_skipped(node):
    while node is not None:
        if node.tag in SKIP_TEXT:
            return True
        node = node.parent
    return False


def in_field(node):
    """Inside a data-field element: its text and attributes (a full name in title) are data."""
    while node is not None:
        if "data-field" in node.attrs:
            return True
        node = node.parent
    return False


def copy_text(node):
    """Text of a data-copy element; a data-field child stands for {slot} (data-slot or the field's last part)."""
    out = []
    for c in node.children:
        if isinstance(c, str):
            out.append(c)
        elif "data-field" in c.attrs or "data-slot" in c.attrs:
            slot = c.attrs.get("data-slot") or c.attrs.get("data-field", "").split(".")[-1]
            out.append("{" + slot + "}")
        elif c.tag not in SKIP_TEXT:
            out.append(copy_text(c))
    return "".join(out)


# ---- notes ----------------------------------------------------------------------------------------

def note_kind(a):
    k = str(a.get("kind") or "").lower()
    if k in TITLE_KINDS or k in NOTE_FIELDS:
        return k
    m = re.match(r"\s*\[([a-z ]+)\]", str(a.get("text", "")))
    return m.group(1).strip() if m else (k or "")


def note_fields(kind, text):
    labels = NOTE_FIELDS.get(kind, ())
    out, last = {}, None
    lines = str(text).splitlines()
    if lines and re.match(r"\s*\[[a-z ]+\]\s*$", lines[0]):
        lines = lines[1:]
    for line in lines:
        m = re.match(r"^\s*([A-Za-z][A-Za-z0-9 ]*?)\s*:\s*(.*)$", line)
        if m and m.group(1).lower() in labels:
            last = m.group(1).lower()
            out[last] = m.group(2).strip()
        elif last:
            out[last] = (out[last] + " " + line.strip()).strip()
    return out


def filled(v):
    v = norm(v)
    if v.lower() in PLACEHOLDER:
        return False
    m = re.match(r"^(n/a|none)\s*:\s*(.*)$", v, re.I)
    return bool(m.group(2).strip()) if m else True


def listed(v):
    return [x.strip() for x in re.split(r"[,;]", v) if x.strip()]


# ---- contrast ------------------------------------------------------------------------------------

def luminance(hexv):
    h = hexv.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    ch = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    ch = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in ch]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def ratio(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# ---- the check -----------------------------------------------------------------------------------

class Canvas:
    def __init__(self, root, first_page_default=False):
        self.root = os.path.abspath(root)
        self.errors, self.warnings, self.questions = [], [], []
        self.board = self.load("canvas.json")
        self.spec = self.load("spec.json")
        self.first_page_default = first_page_default
        self.html_cache = {}
        # i18n deck whose keys are the literal source text: the element shows the key, the value is its translation
        self.literal = bool(self.spec.get("literal_keys") or self.board.get("literal_keys"))

    def load(self, name):
        p = os.path.join(self.root, name)
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
        except OSError as e:
            die(f"cannot read {p}: {e.strerror}")
        except ValueError as e:
            die(f"{p}: not JSON ({e})")
        if not isinstance(data, dict):
            die(f"{p}: expected an object")
        return data

    def err(self, where, msg):
        self.errors.append(f"{where}: {msg}")

    def path(self, rel):
        q = os.path.normpath(os.path.join(self.root, rel))
        return q if q.startswith(self.root + os.sep) else None

    def doc(self, rel):
        if rel not in self.html_cache:
            q = self.path(rel)
            if not q or not os.path.isfile(q):
                self.html_cache[rel] = None
            else:
                with open(q, encoding="utf-8", errors="replace") as f:
                    self.html_cache[rel] = parse_html(f.read())
        return self.html_cache[rel]

    # pages and artboards
    def pages(self):
        pages, kinds = {}, {}
        for i, p in enumerate(self.board.get("pages") or []):
            pid = p.get("id") if isinstance(p, dict) else None
            if not pid:
                self.err(f"pages[{i}]", "page without id")
                continue
            if pid in pages:
                self.err(f"pages[{i}]", f"page id '{pid}' twice")
            kind = p.get("kind") or (pid if pid in PAGE_KINDS else "")
            if kind not in PAGE_KINDS:
                self.err(f"page {pid}", f"kind '{kind or '(none)'}' is not one of {', '.join(PAGE_KINDS)}")
            if not norm(p.get("name", "")):
                self.err(f"page {pid}", "page without name")
            pages[pid] = p
            kinds.setdefault(kind, []).append(pid)
        for k in REQUIRED_PAGES:
            if k not in kinds:
                self.err("pages", f"no page of kind '{k}'")
        self.page_list, self.kind_of = pages, {pid: (p.get("kind") or pid) for pid, p in pages.items()}
        return pages

    def page_of(self, item):
        pid = item.get("page")
        if not pid and self.first_page_default and self.page_list:
            pid = next(iter(self.page_list))
        return pid

    def artboards(self):
        out, seen = [], set()
        for i, a in enumerate(self.board.get("artboards") or []):
            where = f"artboard {a.get('file') or i}"
            pid = self.page_of(a)
            if not pid:
                self.err(where, "no page")
                continue
            if pid not in self.page_list:
                self.err(where, f"page '{pid}' does not exist")
                continue
            if not norm(a.get("title", "")):
                self.err(where, "no title")
                continue
            if not a.get("file"):
                self.err(where, "no file")
                continue
            if (a["file"], pid) in seen:
                self.err(where, f"twice on page {pid}")
            seen.add((a["file"], pid))
            for k in ("x", "y", "w", "h"):
                if not isinstance(a.get(k), (int, float)):
                    self.err(where, f"'{k}' is not a number")
                    break
            else:
                if not self.path(a["file"]) or not os.path.isfile(self.path(a["file"])):
                    self.err(where, "file does not exist in the canvas folder")
                a = dict(a, page=pid, kind=self.kind_of.get(pid, ""))
                out.append(a)
        return out

    def attach_notes(self, boards):
        """Each note goes to the artboard named by "for" on its page, else to the nearest artboard beside it."""
        notes = {id(b): [] for b in boards}
        self.titles = []
        for i, n in enumerate(self.board.get("annotations") or []):
            where = f"annotation {n.get('id') or i}"
            kind = note_kind(n)
            pid = self.page_of(n)
            if not pid or pid not in self.page_list:
                self.err(where, f"page '{pid or '(none)'}' does not exist")
                continue
            if kind in TITLE_KINDS:
                if not norm(n.get("text", "")):
                    self.err(where, "section title without text")
                self.titles.append(n)
                continue
            if kind not in NOTE_FIELDS:
                self.err(where, f"note kind '{kind or '(none)'}' unknown; one of {', '.join(NOTE_FIELDS)} "
                                "(the 'kind' key or a first line [kind])")
                continue
            same = [b for b in boards if b["page"] == pid]
            target = None
            if n.get("for"):
                target = next((b for b in same if b["file"] == n["for"]), None)
                if target is None:
                    self.err(where, f"'for' names {n['for']}, not an artboard of page {pid}")
                    continue
            else:
                target = self.beside(n, same)
                if target is None:
                    self.err(where, "not beside any artboard (set 'for' or place it within "
                                    f"{GAP} px of one)")
                    continue
            f = note_fields(kind, n.get("text", ""))
            for label in NOTE_FIELDS[kind]:
                if not filled(f.get(label, "")):
                    self.err(f"{where} ({kind}, {target['title']})", f"field '{label}' missing or empty")
            notes[id(target)].append((kind, f, where))
            if kind == "question":
                self.questions.append(f"{target['title']}: {norm(f.get('question', ''))} "
                                      f"(owner {f.get('owner', '?')}, due {f.get('due', '?')})")
                if f.get("due") and not re.match(r"^\d{4}-\d{2}-\d{2}$", f["due"].strip()):
                    self.err(where, "due is not a date YYYY-MM-DD")
        return notes

    @staticmethod
    def beside(n, boards):
        try:
            nx, ny, nw = float(n["x"]), float(n["y"]), float(n.get("w", 0))
        except (KeyError, TypeError, ValueError):
            return None
        best, gap_best = None, None
        for b in boards:
            bx, by, bw, bh = b["x"], b["y"], b["w"], b["h"]
            if by - GAP <= ny <= by + bh:              # left or right of it
                if nx + nw <= bx:
                    gap = bx - (nx + nw)
                elif nx >= bx + bw:
                    gap = nx - (bx + bw)
                else:
                    gap = 0 if bx <= nx <= bx + bw and ny >= by else None
            elif ny > by + bh and nx < bx + bw and nx + nw > bx:   # below it
                gap = ny - (by + bh)
            else:
                gap = None
            if gap is not None and gap <= GAP and (gap_best is None or gap < gap_best):
                best, gap_best = b, gap
        return best

    # spec
    def tokens(self):
        groups = self.spec.get("tokens") or {}
        themes = self.spec.get("themes") or ["light"]
        flat = {}
        for g in TOKEN_GROUPS:
            if not groups.get(g):
                self.err("tokens", f"group '{g}' missing or empty")
        for g, items in groups.items():
            if not isinstance(items, dict):
                self.err("tokens", f"group '{g}' is not an object")
                continue
            for name, t in items.items():
                if not name.startswith("--"):
                    self.err(f"token {name}", "name must start with --")
                if not isinstance(t, dict) or not norm(t.get("role", "")):
                    self.err(f"token {name}", "no role")
                    t = t if isinstance(t, dict) else {}
                vals = {th: t[th] for th in themes if th in t}
                if "value" in t:
                    vals = {th: t["value"] for th in themes}
                if set(vals) != set(themes):
                    self.err(f"token {name}", f"no value for theme(s) {sorted(set(themes) - set(vals))}")
                flat[name] = {k: norm(v).lower() for k, v in vals.items()}
        self.flat_tokens = flat
        return flat

    def check_contrast(self):
        rows = []
        pairs = self.spec.get("contrast") or []
        if not pairs:
            self.err("contrast", "no contrast pair (text and control colors over their backgrounds)")
        for p in pairs:
            fg, bg = p.get("fg"), p.get("bg")
            where = f"contrast {fg} on {bg}"
            floor = 3.0 if (p.get("large") or p.get("ui")) else 4.5
            raw = p.get("min", floor)
            if isinstance(raw, str) and raw.strip().lower() in MIN_LABELS:
                need = MIN_LABELS[raw.strip().lower()]
            elif isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw == raw:
                need = float(raw)
            else:
                self.err(where, f"min '{raw}' is not a number or AA, AAA, AA-large, AAA-large")
                continue
            if need + 1e-9 < floor:
                self.err(where, f"min {raw} is below the floor {floor:g} (4.5 for text; 3 only with "
                                "\"large\": true or \"ui\": true)")
                continue
            for th in self.spec.get("themes") or ["light"]:
                a = self.flat_tokens.get(fg, {}).get(th)
                b = self.flat_tokens.get(bg, {}).get(th)
                if not (a and b and HEX.match(a) and HEX.match(b)):
                    self.err(f"contrast {fg} on {bg}", f"theme {th}: both tokens need a hex value")
                    continue
                r = ratio(a, b)
                rows.append((fg, bg, th, r, need))
                if r + 1e-9 < need:
                    self.err(f"contrast {fg} on {bg}", f"theme {th}: {r:.2f}:1 below {need}:1")
        return rows

    def css_of(self, rel, tree):
        """(text, is_inline_style, where) of the style blocks, style attributes and linked stylesheets; a
        stylesheet shared by many artboards is read once and its findings name the stylesheet."""
        out = [(t, inline, rel) for t, inline in tree.styles]
        seen = self.__dict__.setdefault("sheets_seen", set())
        for href in tree.links:
            if re.match(r"^[a-z]+:|^//", href, re.I):
                self.err(rel, f"loads {href} from the network; keep the canvas offline")
                continue
            q = self.path(os.path.join(os.path.dirname(rel), href))
            if not q or not os.path.isfile(q):
                self.err(rel, f"stylesheet {href} does not exist")
                continue
            if q in seen:
                continue
            seen.add(q)
            with open(q, encoding="utf-8", errors="replace") as f:
                out.append((f.read(), False, os.path.relpath(q, self.root)))
        return out

    def theme_of(self, selector):
        """Theme a token block belongs to: :root is the first theme, [data-theme="x"] is x; else None."""
        themes = self.spec.get("themes") or ["light"]
        sel = norm(selector)
        if sel in (":root", "html"):
            return themes[0]
        m = re.fullmatch(r"(?::root|html)?\[data-theme=[\"']?([\w-]+)[\"']?\]", sel)
        return m.group(1) if m and m.group(1) in themes else None

    def check_css(self, rel, tree, declared):
        for text, inline, rel in self.css_of(rel, tree):
            text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
            for name in VAR_USE.findall(text):
                if name not in self.flat_tokens:
                    self.err(rel, f"var({name}) is not a token of the sheet")
            for selector, body in re.findall(r"([^{}]*)\{([^{}]*)\}", text):
                selector = selector.split(";")[-1].strip() if not inline else ""
                for prop, value in DECL.findall(body):
                    value = norm(value).lower()
                    if prop.startswith("--"):
                        declared.add(prop)
                        theme = self.theme_of(selector)
                        if prop not in self.flat_tokens:
                            self.err(rel, f"declares {prop}, not a token of the sheet")
                        elif theme is None:
                            self.err(rel, f"declares {prop} in '{selector or 'a style attribute'}'; tokens live "
                                          "only in :root and [data-theme=\"<theme>\"] (tokens.css)")
                        elif value != self.flat_tokens[prop].get(theme):
                            self.err(rel, f"{prop}: {value} in theme {theme} differs from the sheet "
                                          f"({self.flat_tokens[prop].get(theme)})")
                    elif literal_color(prop, value):
                        self.err(rel, f"literal color in '{prop}: {value}'; use var(--token)")

    def check_fields(self, rel, tree, data):
        """A data-field holds only a value of its field: the text and any text attribute inside it equal an
        example of spec.json data (fixture copied from a real record), so no interface text hides there."""
        for node in walk(tree.root):
            if node.tag == "#root" or "data-field" not in node.attrs or in_skipped(node):
                continue
            key = node.attrs["data-field"]
            if key not in data:
                self.err(rel, f"data-field=\"{key}\" is not a field of spec.json data")
                continue
            examples = {norm(x) for x in (data[key].get("examples") or []) if isinstance(data[key], dict)}
            text = norm(field_text(node))
            if text and text not in examples:
                self.err(rel, f"data-field=\"{key}\" holds \"{text[:50]}\", not an example of the field "
                              "(spec.json data examples)")
            for d in walk(node):
                for attr in TEXT_ATTRS:
                    v = d.attrs.get(attr)
                    if v and LETTER.search(v) and norm(v) not in examples:
                        self.err(rel, f"{attr}=\"{norm(v)[:40]}\" of data-field=\"{key}\" is not an example "
                                      "of the field")

    def shown(self, key, copy):
        """The text an artboard must show for a copy key: the deck value, or the key itself in a literal deck."""
        return key if self.literal else copy[key]

    def copy_keys(self, field, copy):
        """Keys listed in a note. A literal key may hold a comma: join parts while the joined text is a key."""
        parts = [x.strip() for x in re.split(r"[,;]", field) if x.strip()]
        if not self.literal:
            return parts
        out, i = [], 0
        while i < len(parts):
            for j in range(len(parts), i, -1):
                joined = ", ".join(parts[i:j])
                if joined in copy:
                    out.append(joined)
                    i = j
                    break
            else:
                out.append(parts[i])
                i += 1
        return out

    def check_screen_html(self, rel, tree):
        copy, data = self.spec.get("copy") or {}, self.spec.get("data") or {}
        self.check_fields(rel, tree, data)
        for node in walk(tree.root):
            if node.tag == "#root" or in_skipped(node):
                continue
            if in_field(node):
                continue
            for attr in TEXT_ATTRS:
                v = node.attrs.get(attr)
                if v and LETTER.search(v):
                    key = node.attrs.get("data-copy-" + attr)
                    self.used_copy.add(key)
                    if not key:
                        self.err(rel, f"{attr}=\"{norm(v)[:40]}\" has no data-copy-{attr} key of the copy deck")
                    elif key not in copy:
                        self.err(rel, f"data-copy-{attr}=\"{key}\" is not in the copy deck")
                    elif norm(self.shown(key, copy)) != norm(v):
                        self.err(rel, f"{attr} differs from copy[{key}]: \"{norm(v)}\" vs \"{norm(self.shown(key, copy))}\"")
        self.walk_text(rel, tree.root, copy, data)

    def walk_text(self, rel, node, copy, data):
        for c in node.children:
            if isinstance(c, str):
                if LETTER.search(c) and not in_skipped(node):
                    self.err(rel, f"string not in the copy deck: \"{norm(c)[:50]}\" (data-copy key or data-field)")
                continue
            if c.tag in SKIP_TEXT:
                continue
            if "data-field" in c.attrs:
                continue                      # checked by check_fields
            if "data-copy" in c.attrs:
                key = c.attrs["data-copy"]
                if key not in copy:
                    self.err(rel, f"data-copy=\"{key}\" is not in the copy deck")
                elif norm(copy_text(c)) != norm(self.shown(key, copy)):
                    self.err(rel, f"text of data-copy=\"{key}\" is \"{norm(copy_text(c))}\", the "
                                  f"{'key' if self.literal else 'deck'} says \"{norm(self.shown(key, copy))}\"")
                self.used_copy.add(key)
                continue
            self.walk_text(rel, c, copy, data)

    def run(self):
        self.pages()
        boards = self.artboards()
        notes = self.attach_notes(boards)
        self.tokens()
        contrast = self.check_contrast()
        self.used_copy, declared = set(), set()
        spec = self.spec
        comps = {c.get("name"): c for c in spec.get("components") or [] if isinstance(c, dict)}
        screens = {s.get("id"): s for s in spec.get("screens") or [] if isinstance(s, dict)}
        if not screens:
            self.err("spec", "no screens")
        copy, data = spec.get("copy") or {}, spec.get("data") or {}
        if not copy:
            self.err("spec", "no copy deck")
        if self.literal:
            for k, v in copy.items():
                if not isinstance(v, str) or not norm(v) or norm(v).strip(" .:!?-").lower() in PLACEHOLDERS:
                    self.err("spec", f"copy[{k}]: a literal-key deck needs the translation as a real text "
                                     "(not empty, TODO, TBD or FIXME)")
        for k, d in data.items():
            if not isinstance(d, dict) or not norm(d.get("source", "")) or not norm(d.get("type", "")):
                self.err(f"data {k}", "needs source (API or store path) and type")
            elif not isinstance(d.get("examples"), list) or not d["examples"]:
                self.err(f"data {k}", "needs examples: the values the artboards show, copied from real records")
        viewports = spec.get("viewports") or []
        if not viewports:
            self.err("spec", "no viewports")

        # every artboard: a note beside it, HTML rules
        for b in boards:
            kinds = [k for k, _, _ in notes[id(b)]]
            if not kinds:
                self.err(f"artboard {b['file']} ({b['page']})", "no note beside it")
            if b["kind"] == "changes" and "change" not in kinds:
                self.err(f"artboard {b['file']} ({b['page']})", "a change round artboard needs a change note")
            tree = self.doc(b["file"]) if b["file"].endswith((".html", ".htm")) else None
            if tree is not None:
                self.check_css(b["file"], tree, declared)
                if b["kind"] == "screens":
                    self.check_screen_html(b["file"], tree)
            for kind, f, where in notes[id(b)]:
                self.check_note_refs(kind, f, where, comps, data, copy)
        for name in self.flat_tokens:
            if name not in declared:
                self.err(f"token {name}", "declared in no stylesheet the artboards load (tokens.css)")

        # screens x states
        by_screen = {}
        for b in boards:
            if b["kind"] != "screens":
                continue
            parts = [p.strip() for p in b["title"].split(" / ")]
            if len(parts) < 2 or parts[0] not in screens:
                self.err(f"artboard {b['file']}", f"title '{b['title']}' is not '<screen id> / <state>[ / <width>]' "
                                                  "of a screen in spec.json")
                continue
            width = int(b["w"])
            if len(parts) > 2 and parts[2].isdigit() and int(parts[2]) != width:
                self.err(f"artboard {b['file']}", f"title says width {parts[2]}, the artboard is {width} wide")
            by_screen.setdefault(parts[0], {}).setdefault(parts[1], []).append((b, width))
        matrix = []
        extra_states = []
        for sid, s in screens.items():
            for st in (s.get("states") or {}):
                if st not in SCREEN_STATES and st not in extra_states:
                    extra_states.append(st)
        for sid, s in screens.items():
            where = f"screen {sid}"
            for k in ("route", "file", "title"):
                if not norm(s.get(k, "")):
                    self.err(where, f"no {k} (handoff: artboard to route and file)")
            states = s.get("states") or {}
            got = by_screen.get(sid, {})
            row = {}
            for st in list(SCREEN_STATES) + extra_states:
                v = norm(states.get(st, "")) if st in states else None
                if v is None:
                    row[st] = "MISSING" if st in SCREEN_STATES else ""
                    if st in SCREEN_STATES:
                        self.err(where, f"state '{st}' is not in the state table (shown, or n/a: <reason>)")
                    continue
                if v.lower().startswith("n/a"):
                    if not filled(v):
                        self.err(where, f"state '{st}': n/a needs a reason")
                    row[st] = "n/a"
                    if st in got:
                        self.err(where, f"state '{st}' is n/a but has an artboard")
                    continue
                if v.lower() != "shown":
                    self.err(where, f"state '{st}': '{v}' is neither 'shown' nor 'n/a: <reason>'")
                row[st] = "ok" if st in got else "MISSING"
                if st not in got:
                    self.err(where, f"state '{st}' has no artboard '{sid} / {st}' on the screens page")
            for st in got:
                if st not in states and st != "before":
                    self.err(where, f"artboard state '{st}' is not in the state table")
            widths = {w for _, w in got.get("default", [])}
            for w in viewports:
                if got.get("default") and w not in widths:
                    self.err(where, f"default state has no artboard at viewport {w}")
            kinds_all = {}
            for st, lst in got.items():
                for b, _ in lst:
                    ks = [k for k, _, _ in notes[id(b)]]
                    for k in ks:
                        kinds_all.setdefault(k, 0)
                        kinds_all[k] += 1
                    if st == "before":
                        continue
                    for need in ("implementation", "acceptance") + (() if st == "default" else ("state",)):
                        if need not in ks:
                            self.err(f"artboard {b['file']}", f"no {need} note beside it")
            for need in ("screen", "interaction", "accessibility"):
                if got.get("default") and not any(
                        need in [k for k, _, _ in notes[id(b)]] for b, _ in got["default"]):
                    self.err(where, f"no {need} note beside a default artboard")
            if s.get("existing"):
                before = got.get("before", [])
                if not before:
                    self.err(where, "changes an existing screen: no '<screen> / before' artboard")
                for b, _ in before:
                    tree = self.doc(b["file"])
                    imgs = [i for i in (tree.imgs if tree else []) if re.search(r"(^|/)before-[\w.-]+\.png$", i)]
                    if not imgs or not all(self.path(i) and os.path.isfile(self.path(i)) for i in imgs):
                        self.err(f"artboard {b['file']}", "the before artboard must show the real "
                                                          "before-<state>-<width>.png of the live page")
                if not kinds_all.get("change"):
                    self.err(where, "changes an existing screen: no change note (before, after, why)")
            matrix.append((sid, row))
        unused = sorted(set(copy) - self.used_copy)
        if unused:
            self.warnings.append(f"copy keys shown on no screen artboard: {', '.join(unused)}")

        # components
        cboards = {}
        for b in boards:
            if b["kind"] == "components":
                cboards.setdefault(b["title"].split(" / ")[0].strip(), []).append(b)
        cmatrix = []
        for name, c in comps.items():
            where = f"component {name}"
            if not norm(c.get("file", "")):
                self.err(where, "no file (where the code lives)")
            if not c.get("props"):
                self.err(where, "no props")
            if not c.get("variants"):
                self.err(where, "no variants")
            arts = cboards.get(name, [])
            if not arts:
                self.err(where, "no artboard on the components page")
            marks, redline = set(), False
            for b in arts:
                tree = self.doc(b["file"]) if b["file"].endswith((".html", ".htm")) else None
                for node in walk(tree.root) if tree else []:
                    if "data-state" in node.attrs:
                        marks.add(node.attrs["data-state"])
                    redline = redline or "data-redline" in node.attrs
            if c.get("key") and not redline:
                self.err(where, "key component: no data-redline measurement in its artboard")
            states = c.get("states") or {}
            row = {}
            for st in COMPONENT_STATES:
                v = norm(states.get(st, "")) if st in states else None
                if v is None:
                    self.err(where, f"state '{st}' missing (shown, or n/a: <reason>)")
                    row[st] = "MISSING"
                elif v.lower().startswith("n/a"):
                    if not filled(v):
                        self.err(where, f"state '{st}': n/a needs a reason")
                    row[st] = "n/a"
                else:
                    row[st] = "ok" if st in marks else "MISSING"
                    if st not in marks:
                        self.err(where, f"state '{st}' shown but no data-state=\"{st}\" in its artboard")
            cmatrix.append((name, row))
        for t, arts in cboards.items():
            if t not in comps:
                self.err(f"artboard {arts[0]['file']}", f"component '{t}' is not in spec.json components")

        # flow and handoff
        flow_titles = {norm(b["title"]) for b in boards if b["kind"] == "flow"}
        flow = spec.get("flow") or []
        if not flow:
            self.err("flow", "no edge")
        on_flow = set()
        for i, e in enumerate(flow):
            for end in ("from", "to"):
                t = norm(e.get(end, ""))
                if t not in flow_titles:
                    self.err(f"flow[{i}]", f"{end} '{t}' is not an artboard title on the flow page")
                on_flow.add(t.split(" / ")[0])
            if not norm(e.get("label", "")):
                self.err(f"flow[{i}]", "no label (the user action)")
        if len(screens) > 1:
            for sid in screens:
                if sid not in on_flow:
                    self.err(f"screen {sid}", "not on the flow")
        h = spec.get("handoff") or {}
        if not h.get("read_first"):
            self.err("handoff", "no read_first list")
        fid = h.get("fidelity") or {}
        if not fid.get("viewports") or not set(fid["viewports"]) <= set(viewports):
            self.err("handoff", "fidelity.viewports missing or not in spec viewports")
        if not fid.get("themes"):
            self.err("handoff", "fidelity.themes missing")
        return matrix, cmatrix, contrast, extra_states

    def check_note_refs(self, kind, f, where, comps, data, copy):
        if kind == "implementation":
            for name in listed(f.get("component", "")):
                base = re.split(r"[\s(<]", name)[0]
                if base not in comps:
                    self.err(where, f"component '{base}' is not in spec.json components")
            toks = re.findall(r"--[\w-]+", f.get("tokens", ""))
            if f.get("tokens") and not toks:
                self.err(where, "tokens: name them (--token)")
            for t in toks:
                if t not in self.flat_tokens:
                    self.err(where, f"token {t} is not in the token sheet")
            d = f.get("data", "")
            if d and not re.match(r"^none\s*:", d, re.I):
                for k in listed(d):
                    k = k.split()[0]
                    if k not in data:
                        self.err(where, f"data field '{k}' is not in spec.json data")
        elif kind == "state":
            c = f.get("copy", "")
            if c and not re.match(r"^none\s*:", c, re.I):
                for k in self.copy_keys(c, copy):
                    if k not in copy:
                        self.err(where, f"copy key '{k}' is not in the copy deck")
        elif kind == "interaction":
            t = f.get("transition", "")
            toks = re.findall(r"--[\w-]+", t)
            if t and not (re.search(r"\d+\s*ms\b", t) or re.match(r"^none\s*:", t, re.I)
                          or any(x in self.spec.get("tokens", {}).get("motion", {}) for x in toks)):
                self.err(where, "transition: give the duration in ms, a motion token, or none: <reason>")
        elif kind == "accessibility":
            if f.get("contrast") and not re.search(r"\d+(\.\d+)?\s*:\s*1\b", f["contrast"]):
                self.err(where, "contrast: give the measured ratio (4.6:1)")
        elif kind == "acceptance":
            if f.get("test") and not re.fullmatch(r"[\w.:/#-]+", f["test"].strip()):
                self.err(where, "test: one test id, no spaces")


def matrix_md(title, cols, rows):
    out = [f"### {title}", "", "| | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for name, row in rows:
        out.append(f"| {name} | " + " | ".join(row.get(c, "") or "-" for c in cols) + " |")
    return "\n".join(out) + "\n"


def load_panel():
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("panel", os.path.join(here, "panel.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def digest(root):
    main = os.path.join(os.path.abspath(root), "canvas.json")
    if not os.path.isfile(main):
        die(f"{root}: no canvas.json")
    try:
        return load_panel().bundle_digest(main)
    except ValueError as e:
        die(f"cannot digest the canvas: {e}")


def viewer_gap(root):
    """What is wrong with the viewer the approver opens, or None: it must be the render of these files."""
    todo = "run canvas.py render before the panel (the viewer is part of the digest)"
    try:
        with open(os.path.join(root, "index.html"), encoding="utf-8") as f:
            now = f.read()
    except (OSError, UnicodeDecodeError):
        return f"no viewer; {todo}"
    return None if now == viewer(Canvas(root)) else f"not the render of the current files; {todo}"


def cmd_check(a):
    c = Canvas(a.dir, a.first_page_default)
    matrix, cmatrix, contrast, extra = c.run()
    if a.final:
        for q in c.questions:
            c.err("open question", q)
    if not c.errors:
        gap = viewer_gap(a.dir)
        if gap and a.final:
            c.err("index.html", gap)
        elif gap:
            c.warnings.append(f"index.html: {gap}")
    text = matrix_md("Screens x states", list(SCREEN_STATES) + extra, matrix)
    text += "\n" + matrix_md("Components x states", list(COMPONENT_STATES), cmatrix)
    text += "\n### Contrast\n\n| fg | bg | theme | ratio | min |\n|---|---|---|---|---|\n"
    text += "".join(f"| {f} | {b} | {t} | {r:.2f}:1 | {m}:1 |\n" for f, b, t, r, m in contrast)
    print(text)
    if a.matrix:
        with open(a.matrix, "w", encoding="utf-8") as f:
            f.write(text)
    for q in ([] if a.final else c.questions):
        print(f"open question: {q}")
    for w in c.warnings:
        print(f"warn: {w}")
    for e in c.errors:
        print(f"FAIL {e}")
    if c.errors:
        print(f"canvas: {len(c.errors)} problem(s)")
        return 1
    print(f"canvas: ok, sha256 {digest(a.dir)}")
    return 0


def cmd_tokens(a):
    c = Canvas(a.dir)
    themes = c.spec.get("themes") or ["light"]
    groups = c.spec.get("tokens") or {}
    if not isinstance(groups, dict) or not groups:
        die("spec.json has no tokens")
    blocks = {th: [] for th in themes}
    for g, items in groups.items():
        blocks[themes[0]].append(f"  /* {g} */")
        for name, t in (items or {}).items():
            if not isinstance(t, dict):
                die(f"token {name}: not an object")
            if "value" in t:
                blocks[themes[0]].append(f"  {name}: {t['value']};")
                continue
            for th in themes:
                if th not in t:
                    die(f"token {name}: no value for theme {th}")
                blocks[th].append(f"  {name}: {t[th]};")
    out = ["/* Generated from spec.json tokens. Edit the sheet, never this file by hand. */", ":root {"]
    out += blocks[themes[0]] + ["}"]
    for th in themes[1:]:
        out += [f'[data-theme="{th}"] {{'] + blocks[th] + ["}"]
    p = os.path.join(c.root, "tokens.css")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print(p)
    return 0


NOTE_COLORS = {"screen": "#e7f0ff", "change": "#fff1d6", "implementation": "#e6f6ec", "state": "#f3e9ff",
               "interaction": "#e6f4f6", "accessibility": "#fde8ec", "acceptance": "#eef0f3",
               "question": "#ffe0cc", "note": "#f4f4f2"}


# Labels of the viewer, by the language the canvas declares (canvas.json "lang", default "en").
LABELS = {
    "en": {"zoom_out": "Zoom out", "zoom_in": "Zoom in", "theme": "Theme", "redlines": "Redlines",
           "copy": "Copy deck", "key": "key", "text": "text", "translation": "translation",
           "kinds": {}},
    "pt-BR": {"zoom_out": "Reduzir zoom", "zoom_in": "Ampliar zoom", "theme": "Tema", "redlines": "Medidas",
              "copy": "Textos", "key": "chave", "text": "texto", "translation": "tradução",
              "kinds": {"screen": "tela", "change": "mudança", "implementation": "implementação",
                        "state": "estado", "interaction": "interação", "accessibility": "acessibilidade",
                        "acceptance": "aceite", "question": "pergunta", "note": "nota"}},
    "es": {"zoom_out": "Reducir zoom", "zoom_in": "Ampliar zoom", "theme": "Tema", "redlines": "Medidas",
           "copy": "Textos", "key": "clave", "text": "texto", "translation": "traducción",
           "kinds": {"screen": "pantalla", "change": "cambio", "implementation": "implementación",
                     "state": "estado", "interaction": "interacción", "accessibility": "accesibilidad",
                     "acceptance": "aceptación", "question": "pregunta", "note": "nota"}},
}
PLACEHOLDERS = {"todo", "tbd", "fixme", "xxx", "tk", "n/a", "na", "null", "none"}
LANG_ALIASES = {"pt": "pt-BR", "pt-br": "pt-BR", "es": "es", "en": "en"}


def viewer_lang(declared):
    """(tag, labels) for the canvas language; a language the viewer has no labels for is refused, never
    shown in English by silence."""
    raw = str(declared or "en").strip()
    tag = LANG_ALIASES.get(raw.lower()) or LANG_ALIASES.get(raw.lower().split("-")[0])
    if tag is None:
        die(f"canvas.json lang '{raw}' has no viewer labels (supported: {', '.join(sorted(LABELS))}); "
            "add them to LABELS in canvas.py or use one of those")
    return tag, LABELS[tag]


def viewer(c):
    """The index.html the current files give (render writes it, check compares it)."""
    lang, labels = viewer_lang(c.board.get("lang"))
    c.pages()
    boards = c.artboards()
    pages = []
    for pid, p in c.page_list.items():
        items = []
        for b in boards:
            if b["page"] == pid:
                items.append({"t": "a", "file": b["file"], "title": b["title"], "x": b["x"], "y": b["y"],
                              "w": b["w"], "h": b["h"]})
        for n in c.board.get("annotations") or []:
            if c.page_of(n) == pid:
                k = note_kind(n)
                items.append({"t": "n", "kind": k, "text": n.get("text", ""), "x": n.get("x", 0),
                              "y": n.get("y", 0), "w": n.get("w", 320), "for": n.get("for", "")})
        pages.append({"id": pid, "name": p.get("name", pid), "kind": c.kind_of.get(pid, ""), "items": items})
    flow = [{"from": norm(e.get("from", "")), "to": norm(e.get("to", "")), "label": e.get("label", "")}
            for e in c.spec.get("flow") or []]
    data = {"title": c.spec.get("title", "canvas"), "pages": pages, "flow": flow,
            "copy": c.spec.get("copy") or {}, "themes": c.spec.get("themes") or ["light"],
            "colors": NOTE_COLORS, "labels": labels, "literal": c.literal}
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    out = VIEWER.replace("__DATA__", payload).replace("__TITLE__", html.escape(data["title"]))
    out = out.replace('<html lang="en">', f'<html lang="{html.escape(lang)}">', 1)
    for k in ("zoom_out", "zoom_in", "theme", "redlines"):
        out = out.replace("__L_" + k + "__", html.escape(labels[k]))
    return out


def cmd_render(a):
    c = Canvas(a.dir)
    out = viewer(c)
    p = os.path.join(c.root, "index.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(out)
    print(p)
    return 0


VIEWER = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ / canvas</title>
<style>
  body { margin: 0; font: 14px/1.45 system-ui, sans-serif; color: #1d2128; background: #e9ebee; }
  header { position: sticky; top: 0; z-index: 5; display: flex; flex-wrap: wrap; gap: 6px; align-items: center;
           padding: 8px 12px; background: #fff; border-bottom: 1px solid #d5d9df; }
  header button { font: inherit; padding: 4px 10px; border: 1px solid #c4c9d1; border-radius: 6px; background: #fff; cursor: pointer; }
  header button[aria-pressed="true"] { background: #1d2128; color: #fff; border-color: #1d2128; }
  header .sep { flex: 1; }
  #stage { position: relative; overflow: auto; height: calc(100vh - 50px); }
  #board { position: relative; transform-origin: 0 0; }
  .ab { position: absolute; }
  .ab h3 { margin: 0 0 6px; font-size: 13px; font-weight: 600; }
  .ab iframe { display: block; border: 0; background: #fff; box-shadow: 0 1px 4px rgba(0,0,0,.18); }
  .note { position: absolute; padding: 10px 12px; border-radius: 8px; white-space: pre-wrap; font-size: 13px;
          border: 1px solid rgba(0,0,0,.1); }
  .note b { display: block; font-size: 11px; text-transform: uppercase; letter-spacing: .04em; margin-bottom: 4px; }
  .col { position: absolute; display: flex; flex-direction: column; gap: 8px; }
  .title { position: absolute; font-size: 28px; font-weight: 700; }
  svg.flow { position: absolute; left: 0; top: 0; overflow: visible; pointer-events: none; }
  svg.flow text { font-size: 14px; fill: #1d2128; }
  table { border-collapse: collapse; margin: 16px; background: #fff; }
  td, th { border: 1px solid #d5d9df; padding: 6px 10px; text-align: left; vertical-align: top; }
</style>
</head>
<body>
<header><span id="tabs"></span><span class="sep"></span>
  <button id="zoom-out" aria-label="__L_zoom_out__">-</button><button id="zoom-in" aria-label="__L_zoom_in__">+</button>
  <button id="theme">__L_theme__</button><button id="redlines" aria-pressed="false">__L_redlines__</button>
</header>
<div id="stage"><div id="board"></div></div>
<script>
const D = __DATA__;
let page = (location.hash.match(/page=([\\w-]+)/) || [])[1] || (D.pages[0] ? D.pages[0].id : 'copy'), zoom = 0.5, theme = 0, red = false;
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
function src(f) { return f + '?theme=' + D.themes[theme] + (red ? '&redlines=1' : ''); }
function tabs() {
  const all = D.pages.map((p) => [p.id, p.name]).concat([['copy', D.labels.copy]]);
  document.getElementById('tabs').innerHTML = all.map(([id, n]) =>
    '<button data-p="' + esc(id) + '" aria-pressed="' + (id === page) + '">' + esc(n) + '</button>').join(' ');
  document.querySelectorAll('#tabs button').forEach((b) => b.onclick = () => { page = b.dataset.p; location.hash = 'page=' + page; draw(); });
}
function draw() {
  tabs();
  const board = document.getElementById('board');
  board.style.transform = 'scale(' + zoom + ')';
  if (page === 'copy') {
    board.style.transform = 'none';
    board.innerHTML = '<table><tr><th>' + esc(D.labels.key) + '</th><th>' + esc(D.literal ? D.labels.translation : D.labels.text) +
      '</th></tr>' + Object.keys(D.copy).sort().map((k) =>
      '<tr><td><code>' + esc(k) + '</code></td><td>' + esc(D.copy[k]) + '</td></tr>').join('') + '</table>';
    return;
  }
  const p = D.pages.find((x) => x.id === page);
  const xs = p.items.map((i) => i.x), ys = p.items.map((i) => i.y);
  const ox = -Math.min(0, ...xs) + 40, oy = -Math.min(0, ...ys) + 60;
  let html = '', boxes = {}, cols = {};
  for (const i of p.items) {
    if (i.t === 'n' && i.for && !i.kind.startsWith('title')) {   // notes of one artboard flow in one column
      const c = cols[i.for] || (cols[i.for] = {x: i.x + ox, y: i.y + oy, w: i.w, html: ''});
      c.html += '<div class="note" style="position:static;background:' + (D.colors[i.kind] || '#fff') + '"><b>' +
        esc(D.labels.kinds[i.kind] || i.kind) + '</b>' + esc(i.text.replace(/^\\s*\\[[a-z ]+\\]\\s*\\n/, '')) + '</div>';
      continue;
    }
    const l = i.x + ox, t = i.y + oy;
    if (i.t === 'a') {
      boxes[i.title] = {x: l, y: t, w: i.w, h: i.h};
      html += '<div class="ab" style="left:' + l + 'px;top:' + (t - 26) + 'px"><h3>' + esc(i.title) +
        '</h3><iframe loading="lazy" title="' + esc(i.title) + '" src="' + esc(src(i.file)) +
        '" width="' + i.w + '" height="' + i.h + '"></iframe></div>';
    } else if (i.kind.startsWith('title')) {
      html += '<div class="title" style="left:' + l + 'px;top:' + t + 'px">' + esc(i.text) + '</div>';
    } else {
      html += '<div class="note" style="left:' + l + 'px;top:' + t + 'px;width:' + i.w + 'px;background:' +
        (D.colors[i.kind] || '#fff') + '"><b>' + esc(D.labels.kinds[i.kind] || i.kind) + '</b>' + esc(i.text.replace(/^\\s*\\[[a-z ]+\\]\\s*\\n/, '')) + '</div>';
    }
  }
  for (const c of Object.values(cols)) {
    html += '<div class="col" style="left:' + c.x + 'px;top:' + c.y + 'px;width:' + c.w + 'px">' + c.html + '</div>';
  }
  if (p.kind === 'flow') {
    let s = '<svg class="flow" width="1" height="1"><defs><marker id="arr" viewBox="0 0 10 10" refX="10" refY="5" ' +
      'markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z"/></marker></defs>';
    for (const e of D.flow) {
      const a = boxes[e.from], b = boxes[e.to];
      if (!a || !b) continue;
      // anchor on the facing sides: right to left, left to right, bottom to top or top to bottom
      const dx = (b.x + b.w / 2) - (a.x + a.w / 2), dy = (b.y + b.h / 2) - (a.y + a.h / 2);
      let x1, y1, x2, y2, c1x, c1y, c2x, c2y;
      if (Math.abs(dx) >= Math.abs(dy)) {
        const k = dx > 0 ? 1 : -1;
        x1 = k > 0 ? a.x + a.w : a.x; y1 = a.y + a.h / 2 + (k > 0 ? -20 : 20);
        x2 = k > 0 ? b.x : b.x + b.w; y2 = b.y + b.h / 2 + (k > 0 ? -20 : 20);
        c1x = x1 + 80 * k; c1y = y1; c2x = x2 - 80 * k; c2y = y2;
      } else {
        const k = dy > 0 ? 1 : -1;
        x1 = a.x + a.w / 2 + (k > 0 ? -20 : 20); y1 = k > 0 ? a.y + a.h : a.y;
        x2 = b.x + b.w / 2 + (k > 0 ? -20 : 20); y2 = k > 0 ? b.y : b.y + b.h;
        c1x = x1; c1y = y1 + 80 * k; c2x = x2; c2y = y2 - 80 * k;
      }
      s += '<path d="M' + x1 + ' ' + y1 + ' C' + c1x + ' ' + c1y + ',' + c2x + ' ' + c2y + ',' + x2 + ' ' + y2 +
        '" fill="none" stroke="#1d2128" stroke-width="2" marker-end="url(#arr)"/>' +
        '<text x="' + ((x1 + x2) / 2) + '" y="' + ((y1 + y2) / 2 - 10) + '" text-anchor="middle">' + esc(e.label) + '</text>';
    }
    html += s + '</svg>';
  }
  board.innerHTML = html;
}
document.getElementById('zoom-in').onclick = () => { zoom = Math.min(2, zoom * 1.25); draw(); };
document.getElementById('zoom-out').onclick = () => { zoom = Math.max(0.1, zoom / 1.25); draw(); };
document.getElementById('theme').onclick = () => { theme = (theme + 1) % D.themes.length; draw(); };
document.getElementById('redlines').onclick = (ev) => { red = !red; ev.target.setAttribute('aria-pressed', red); draw(); };
draw();
</script>
</body>
</html>
"""


def main():
    ap = OnceParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("dir")
    c.add_argument("--final", action="store_true", help="also fail on an open question or an old viewer (approval)")
    c.add_argument("--matrix", help="write the coverage matrices to this Markdown file")
    c.add_argument("--first-page-default", action="store_true")
    d = sub.add_parser("digest")
    d.add_argument("dir")
    r = sub.add_parser("render")
    r.add_argument("dir")
    t = sub.add_parser("tokens")
    t.add_argument("dir")
    a = ap.parse_args()
    if not os.path.isdir(a.dir):
        die(f"{a.dir}: not a folder")
    if a.cmd == "check":
        return cmd_check(a)
    if a.cmd == "digest":
        print(digest(a.dir))
        return 0
    if a.cmd == "tokens":
        return cmd_tokens(a)
    return cmd_render(a)


if __name__ == "__main__":
    sys.exit(main())
