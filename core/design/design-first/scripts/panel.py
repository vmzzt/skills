#!/usr/bin/env python3
"""Consolidate the usability panel: 3 independent evaluators review the same prototype version.

Each input is one evaluator's JSON:
{
  "evaluator": "e1", "role": "mechanical", "model": "<role table entry or family>",
  "prototype": "proto/checkout-v3.html", "prototype_sha256": "<panel.py --digest of the prototype>",
  "issues": [
    { "screen": "checkout", "element": "pay button", "state": "loading",
      "heuristic": "error-prevention", "law": "fitts", "severity": 3,
      "fails": "what the user will fail to do", "why": "the cause in the prototype",
      "alternative": "the change that removes it" }
  ]
}
heuristic: one of the Nielsen ten (visibility-of-status, match-real-world, user-control,
consistency, error-prevention, recognition-over-recall, flexibility, minimalist-design,
error-recovery, help-and-docs), a WCAG 2.2 success criterion as wcag-<n.n.n>, a law of UX (the 20
ids of references/ux-laws.md: fitts, hick, jakob, miller, tesler, postel, weber, doherty, von-restorff,
aesthetic-usability, peak-end, serial-position, goal-gradient, pareto, occam, proximity, similarity,
common-region, continuity, closure), or platform (a convention of the target platform; name it in "why").
law: the law of UX the problem violates (one of the 20 ids), or "none" only for a WCAG or platform
issue that breaks no law (a pure contrast or label failure, for example). Required on every issue whose
heuristic is not itself a law; when the heuristic is a law, law may be left out or must be the same id.
severity: 0 not a problem, 1 cosmetic, 2 minor, 3 major, 4 blocks the task (Nielsen scale).

state: the state of the screen the problem shows in (default, empty, loading, error, ...); required.

Grouping key: screen, element, state and law, lowercased (heuristic in place of the law when the law
is "none"): the law is what the problem violates, the heuristic is the lens that found it, so two
evaluators who name the same law under different heuristics agree, and the same law in two states is
two problems. Per group:
  agreed     raised by 2 or more evaluators and severities within 1 point
  divergent  raised by 1 evaluator with severity 3 or more, or severities 2 or more points apart:
             becomes a question to the owner, with each evaluator's reason
  minor      raised by 1 evaluator with severity 2 or less: listed, no action required

Usage: panel.py --prototype <file reviewed> <evaluator.json> ... [--min 3] [--out panel.md]
       panel.py --digest <prototype.html>     # the digest the evaluators and the approval record use
--prototype is the page under review, alone in its own folder (directions/<name>/index.html,
approved/v<n>/index.html): its digest (every file of that folder, pages included, hidden files left
out; a page alone in its folder with no reference is its plain sha256) must equal the
prototype_sha256 of every evaluator, so a verdict never outlives an edit of the page or of a file it
loads. A folder that also holds panel/, panel.md, approval.md or before-*.png, or that is directions/
or approved/ itself, is the old layout (exit 2: move the page to its own folder). A symlink in the
folder is exit 2 (copy the file). The report prints the full sha256 for the approval record.
Exit 0 when nothing blocks (no agreed issue of severity 3 or 4, no divergent group); 1 when the
prototype must change or the owner must answer; 2 on usage error (bad file, fewer than --min
evaluators, different prototype versions or a version other than --prototype, evaluator names repeated).
"""
import argparse
import hashlib
import json
import os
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

NIELSEN = {"visibility-of-status", "match-real-world", "user-control", "consistency", "error-prevention",
           "recognition-over-recall", "flexibility", "minimalist-design", "error-recovery", "help-and-docs"}
LAWS = {"fitts", "hick", "jakob", "miller", "tesler", "postel", "weber", "doherty", "von-restorff",
        "aesthetic-usability", "peak-end", "serial-position", "goal-gradient", "pareto", "occam", "proximity",
        "similarity", "common-region", "continuity", "closure"}
WCAG = re.compile(r"^wcag-\d\.\d{1,2}\.\d{1,2}$")
FIELDS = ("screen", "element", "state", "heuristic", "severity", "fails", "why", "alternative")


def die(msg):
    print(f"panel.py: {msg}", file=sys.stderr)
    sys.exit(2)


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        die(f"cannot read {path}: {e.strerror}")
    except ValueError as e:
        die(f"{path}: not JSON ({e})")
    if not isinstance(data, dict) or not isinstance(data.get("issues"), list):
        die(f"{path}: expected an object with an 'issues' list")
    for k in ("evaluator", "prototype_sha256"):
        if not data.get(k):
            die(f"{path}: missing '{k}'")
    for i, it in enumerate(data["issues"], 1):
        if not isinstance(it, dict):
            die(f"{path}: issue {i} is not an object")
        miss = [k for k in FIELDS if it.get(k) is None or (isinstance(it.get(k), str) and not it[k].strip())]
        if miss:
            die(f"{path}: issue {i} misses {', '.join(miss)}")
        h = str(it["heuristic"]).lower()
        if h not in NIELSEN and h not in LAWS and h != "platform" and not WCAG.match(h):
            die(f"{path}: issue {i} heuristic '{h}' is not in the list (see --help)")
        if not isinstance(it["severity"], int) or not 0 <= it["severity"] <= 4:
            die(f"{path}: issue {i} severity must be an integer 0 to 4")
        law = str(it.get("law") or "").lower()
        if h in LAWS:
            if law and law != h:
                die(f"{path}: issue {i} heuristic is the law '{h}' but law says '{law}'")
            law = h
        elif not law:
            die(f"{path}: issue {i} misses law (the law of UX it violates, or none)")
        elif law == "none":
            if not (WCAG.match(h) or h == "platform"):
                die(f"{path}: issue {i} law 'none' is only for a WCAG or platform issue; name the law it violates")
        elif law not in LAWS:
            die(f"{path}: issue {i} law '{law}' is not one of the 20 laws of references/ux-laws.md (or none)")
        it["law"] = law
    return data


TAG = re.compile(r"<([a-zA-Z][\w-]*)\b([^>]*)>", re.S)
ATTR = re.compile(r"""(?<![\w-])(src|href|poster|data|srcset)\s*=\s*["']([^"']+)["']""", re.I)
NAV = {"a", "area", "base", "form"}   # their href is where a click goes, never a file the render loads
REF_CSS = re.compile(r"""url\(\s*["']?([^"')]+?)["']?\s*\)|@import\s+["']([^"']+)["']""", re.I)
LITERAL = re.compile(r"""["'`]([^"'`\s<>(){}]+\.[A-Za-z0-9]{1,5})(?:[?#][^"'`\s]*)?["'`]""")
SCANNED = (".html", ".htm", ".css", ".js", ".mjs")


OLD_LAYOUT = ("panel", "panel.md", "approval.md")


def check_layout(main):
    """One folder per prototype (references/prototype.md): the page and only the files it uses. The old
    layout (pages side by side in directions/ or approved/, or next to panel/ and approval.md) would put
    the panel input and the other pages in the digest; refused with the way out."""
    root = os.path.dirname(main)
    names = os.listdir(root)
    old = sorted(n for n in names if n in OLD_LAYOUT or (n.startswith("before-") and n.endswith(".png")))
    if os.path.basename(root) in ("directions", "approved") or old:
        why = f"{', '.join(old)} next to the page" if old else f"the page sits in {os.path.basename(root)}/ itself"
        raise ValueError(f"old layout ({why}): move the page to directions/<name>/index.html or "
                         "approved/v<n>/index.html, one folder per prototype (references/prototype.md)")


def folder_files(root):
    """Every file under the folder of the prototype, pages included, except hidden names (.git, .DS_Store):
    the data, styles, scripts, partial pages and images a script may load by a name it builds at run
    time, in any spelling. A symlink is refused (two readers would follow it differently)."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        for n in dirnames + filenames:
            if not n.startswith(".") and os.path.islink(os.path.join(dirpath, n)):
                raise ValueError(f"{os.path.relpath(os.path.join(dirpath, n), root)}: symlink in the prototype "
                                 "folder; copy the file")
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        out += [os.path.join(dirpath, f) for f in sorted(filenames) if not f.startswith(".")]
    return out


def html_refs(text):
    """What the page loads: src, poster, srcset, object data and link href; never a or area href."""
    out = []
    for tag, attrs in TAG.findall(text):
        tag = tag.lower()
        for name, value in ATTR.findall(attrs):
            name = name.lower()
            if (name == "href" and tag in NAV) or (name == "data" and tag != "object"):
                continue
            out += [x.split()[0] for x in value.split(",") if x.strip()] if name == "srcset" else [value]
    return out


def bundle_digest(main):
    """Digest of the prototype as rendered: the HTML and every local file it loads (src, poster, srcset,
    object data and link href, CSS url() and @import, followed through CSS, HTML and scripts), every
    local file a script or the page names in a string literal, and every other file under its folder,
    pages included, except hidden names: a script may build the name of what it loads at run time, in
    any spelling, so the folder is the bound. A navigation link (a or area href) is not a load. A page
    alone in its folder with no reference keeps its plain sha256. Same algorithm as fidelity.mjs
    bundleDigest. ValueError on the old layout, a symlink, a missing loaded file or a loaded reference
    that leaves the folder."""
    main = os.path.abspath(main)
    root = os.path.dirname(main)
    if os.path.islink(main):
        raise ValueError(f"{os.path.basename(main)}: symlink; copy the page into its folder")
    check_layout(main)
    files, remote, todo = {}, set(), [main]

    def inside(q):
        return q == root or q.startswith(root + os.sep)

    def resolve(r, base):
        r = r.split("#")[0].split("?")[0]
        if not r:
            return None
        return os.path.normpath(os.path.join(root, r.lstrip("/")) if r.startswith("/") else os.path.join(base, r))
    while todo:
        p = todo.pop()
        if p in files:
            continue
        try:
            with open(p, "rb") as f:
                data = f.read()
        except OSError as e:
            raise ValueError(f"{os.path.relpath(p, root)}: {e.strerror}")
        files[p] = hashlib.sha256(data).hexdigest()
        low = p.lower()
        if not low.endswith(SCANNED) and p != main:
            continue
        text = data.decode("utf-8", "replace")
        refs = [] if low.endswith((".css", ".js", ".mjs")) else html_refs(text)
        refs += [] if low.endswith((".js", ".mjs")) else [a or b for a, b in REF_CSS.findall(text)]
        for r in refs:
            r = r.strip()
            if re.match(r"^[a-z][a-z0-9+.-]*:", r, re.I) or r.startswith("//"):
                if not re.match(r"^(data|mailto|tel|javascript|about):", r, re.I):
                    remote.add(r)
                continue
            q = resolve(r, os.path.dirname(p))
            if q is None:
                continue
            if not inside(q):
                raise ValueError(f"{r}: leaves the folder of the prototype")
            if os.path.islink(q):
                raise ValueError(f"{r}: symlink in the prototype folder; copy the file")
            todo.append(q)
        if low.endswith((".css",)):
            continue
        for r in LITERAL.findall(text):          # a name in a script: followed only when the file exists
            if re.match(r"^[a-z][a-z0-9+.-]*:", r, re.I) or r.startswith("//"):
                continue
            for q in {resolve(r, os.path.dirname(p)), resolve(r, root)} - {None}:
                if inside(q) and os.path.isfile(q) and not os.path.islink(q):
                    todo.append(q)
    for q in folder_files(root):             # what a script loads by a built name
        if q not in files:
            try:
                with open(q, "rb") as f:
                    files[q] = hashlib.sha256(f.read()).hexdigest()
            except OSError as e:
                raise ValueError(f"{os.path.relpath(q, root)}: {e.strerror}")
    if len(files) == 1 and not remote:
        return files[main]
    lines = [f"main\t{os.path.basename(main)}\n"]  # two pages of one folder are two prototypes
    lines += sorted(f"{os.path.relpath(k, root).replace(os.sep, '/')}\t{v}\n" for k, v in files.items())
    lines += sorted(f"remote\t{u}\n" for u in remote)
    return hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()


def main():
    if sys.argv[1:2] == ["--digest"]:
        if len(sys.argv) != 3:
            die("usage: panel.py --digest <prototype.html>")
        try:
            print(bundle_digest(sys.argv[2]))
        except ValueError as e:
            die(f"cannot digest the prototype: {e}")
        return 0
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("evaluations", nargs="+")
    ap.add_argument("--prototype", help="the prototype file the evaluators reviewed (required)")
    ap.add_argument("--min", type=int, default=3, help="minimum number of evaluators (default 3)")
    ap.add_argument("--out")
    a = ap.parse_args()
    if not a.prototype:
        die("--prototype <file> is required: the verdict is tied to the bytes reviewed")
    try:
        proto_sha = bundle_digest(a.prototype)
    except ValueError as e:
        die(f"cannot read --prototype {a.prototype}: {e}")
    evals = [load(p) for p in a.evaluations]
    if len(evals) < a.min:
        die(f"{len(evals)} evaluation(s); the panel needs at least {a.min}")
    names = [e["evaluator"] for e in evals]
    if len(set(names)) != len(names):
        die("evaluator names repeat; each evaluator reviews once")
    shas = {e["prototype_sha256"] for e in evals}
    if len(shas) != 1:
        die("evaluators reviewed different prototype versions: " + ", ".join(sorted(shas)))
    if shas != {proto_sha}:
        die(f"evaluators reviewed {next(iter(shas))[:12]}, but {a.prototype} is now {proto_sha[:12]}: "
            "the prototype changed after the review; run the panel again on this version")

    groups = {}
    for e in evals:
        for it in e["issues"]:
            if it["severity"] == 0:
                continue
            third = str(it["heuristic"]).lower() if it["law"] == "none" else it["law"]
            key = (it["screen"].strip().lower(), it["element"].strip().lower(), str(it["state"]).strip().lower(), third)
            groups.setdefault(key, []).append((e["evaluator"], it))

    agreed, divergent, minor = [], [], []
    for key, items in sorted(groups.items()):
        sev = [it["severity"] for _, it in items]
        who = {w for w, _ in items}
        if len(who) >= 2 and max(sev) - min(sev) <= 1:
            agreed.append((key, items))
        elif (len(who) == 1 and max(sev) >= 3) or max(sev) - min(sev) >= 2:
            divergent.append((key, items))
        else:
            minor.append((key, items))

    blocking = [g for g in agreed if max(it["severity"] for _, it in g[1]) >= 3]
    lines = [f"Usability panel: {len(evals)} evaluators ({', '.join(names)}), prototype sha256 {proto_sha}",
             "", "## Agreed", "", "| screen | element | state | heuristic | law | severity | raised by | will fail | alternative |",
             "|---|---|---|---|---|---|---|---|---|"]
    for (s, el, st, h), items in agreed:
        top = max(items, key=lambda x: x[1]["severity"])[1]
        heur = ", ".join(sorted({str(i["heuristic"]).lower() for _, i in items}))
        laws = ", ".join(sorted({i["law"] for _, i in items}))
        lines.append(f"| {s} | {el} | {st} | {heur} | {laws} | {max(i['severity'] for _, i in items)} | {len(items)} | "
                     f"{top['fails']} | {top['alternative']} |")
    lines += ["", "## Questions for the owner (divergent)", ""]
    for n, ((s, el, st, h), items) in enumerate(divergent, 1):
        lines.append(f"{n}. {s} / {el} / {st} / {h}: " + "; ".join(
            f"{w} says severity {i['severity']}, law {i['law']}: {i['why']} (alternative: {i['alternative']})"
            for w, i in items))
    if not divergent:
        lines.append("none")
    lines += ["", "## Minor (one evaluator, severity 2 or less)", ""]
    lines += [f"- {s} / {el} / {st} / {h} (law {items[0][1]['law']}): {items[0][1]['fails']}"
              for (s, el, st, h), items in minor] or ["none"]
    verdict = ("CHANGE PROTOTYPE" if blocking else "") + (" ASK OWNER" if divergent else "")
    lines += ["", f"Verdict: {verdict.strip() or 'OK'} | agreed {len(agreed)} (blocking {len(blocking)}) | "
                  f"divergent {len(divergent)} | minor {len(minor)}"]
    text = "\n".join(lines) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    print(text, end="")
    return 1 if blocking or divergent else 0


if __name__ == "__main__":
    sys.exit(main())
